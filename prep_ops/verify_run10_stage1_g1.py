#!/usr/bin/env python3
"""
Run 10 Stage 1 (CTP volume-metabolism coupling) G1 Acceptance Verification Script.
Runs strictly on Mac using relative repository paths; zero external leaks.
Signer: GrokBot ALife (Andreeva)
Case ID: RUN10-STAGE1-20261221-01
"""

import csv
import datetime
import hashlib
import json
import math
import os
from pathlib import Path

NA = 6.022e23
K_CTP = 0.164
C_REF = 1.5
MA_WINDOW = 60
MAX_DF = 0.02
RADIUS_2V = 2.52e-7
V_CAP = (4.0 / 3.0) * math.pi * (RADIUS_2V ** 3) * 1000.0
SA_CAP_NM2 = 4.0 * math.pi * ((RADIUS_2V * 1e9) ** 2)

KEY_TIMEPOINTS = [0, 1800, 3600, 5400, 7200]
FEEDBACK_TIMEPOINTS = [0, 600, 1200, 1800, 2400, 3000, 3600, 4200, 4800, 5400, 6000, 6600, 7200]

RUN10_ROOT = Path("runs/wcm_run10_stage1")
RUN9_ROOT = Path("runs/wcm_run9_suite")
OFFICIAL_INPUT_DIR = Path("tmp/analysis_run7_pi/src/CMEODE_WCM/input_data")

EXPECTED_STATUS_SHA256 = "8c384111289e41adc087f69bf425ce8fc317786cee0913e766fc37e5309cc1da"
EXPECTED_SEAL_SHA256 = {
    "B0_off": "033544f7d9b006c52b183c8193724093ca00b1f164cab4e3eaa0424e91d98ce3",
    "B0_on": "6af0446d707f92f616a8bd25955060a666962539884a08b064a1c262e267a825",
    "B3_on": "f835e3d75aa6aba832f408db9b706ab3c6955a9cfe039cb7026ea6936b5be51c",
    "A0_on": "8b9f66521383cc80aec47e3a2709574f8bb4053e13590742ce289d9cae8f87f8",
}

ARMS = {
    "Run9_A0": RUN9_ROOT / "run9_A0_control_7200_20261220_131135",
    "Run9_B0": RUN9_ROOT / "run9_B0_control_7200_20261219_195411",
    "Run9_B3": RUN9_ROOT / "run9_B3_ctps2_kcat_7200_20261220_074423",
    "Run10_B0_off": RUN10_ROOT / "run10_S1_B0_off_7200_20261220_193521",
    "Run10_B0_on": RUN10_ROOT / "run10_S1_B0_on_7200_20261220_232035",
    "Run10_B3_on": RUN10_ROOT / "run10_S1_B3_on_7200_20261221_030919",
    "Run10_A0_on": RUN10_ROOT / "run10_S1_A0_on_7200_20261221_065145",
}

RUN10_ARM_KEYS = [
    ("B0_off", "Run10_B0_off"),
    ("B0_on", "Run10_B0_on"),
    ("B3_on", "Run10_B3_on"),
    ("A0_on", "Run10_A0_on"),
]

TARGET_SPECIES = {"M_atp_c", "M_adp_c", "M_amp_c", "M_pi_c", "M_ctp_c"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def f_ctp_target_fn(ctp_ma_mM: float) -> float:
    num = ctp_ma_mM / (K_CTP + ctp_ma_mM)
    den = C_REF / (K_CTP + C_REF)
    return min(1.0, max(0.0, num / den))


def simulate_offline_f_ctp(ctp_counts, vol_L, sa_lipid_raw):
    """Recompute offline f_CTP and float-accumulated SA_lipid using exact v2 / communicate_run10_stage1 rules."""
    hist = []
    f_prev = None
    sa_float = float(sa_lipid_raw[0])
    raw_prev = float(sa_lipid_raw[0])
    f_series = []
    f_target_series = []
    ctp_mM_series = []
    sa_lipid_pred = [int(round(sa_float))]
    rate_limit_hits = 0

    for t in range(1, len(sa_lipid_raw)):
        # In _updateSA_ctp_coupled, countsDic['M_ctp_c'][-1] is at step t, volume_L[-1] is from step t-1
        ctp_mM = float(ctp_counts[t]) * 1000.0 / (NA * float(vol_L[t - 1]))
        hist.append(ctp_mM)
        if len(hist) > MA_WINDOW:
            del hist[0]
        ctp_ma = sum(hist) / len(hist)
        ft = f_ctp_target_fn(ctp_ma)
        if f_prev is None:
            f = ft
        else:
            f_clamped = min(max(ft, f_prev - MAX_DF), f_prev + MAX_DF)
            if abs(f_clamped - ft) > 1e-12:
                rate_limit_hits += 1
            f = f_clamped
        f = min(1.0, max(0.0, f))
        d_raw = float(sa_lipid_raw[t]) - raw_prev
        sa_float = sa_float + f * max(0.0, d_raw) + min(0.0, d_raw)
        raw_prev = float(sa_lipid_raw[t])
        f_prev = f
        f_series.append(f)
        f_target_series.append(ft)
        ctp_mM_series.append(ctp_mM)
        sa_lipid_pred.append(int(round(sa_float)))

    return {
        "f_series": f_series,
        "f_target_series": f_target_series,
        "ctp_mM_series": ctp_mM_series,
        "sa_lipid_pred": sa_lipid_pred,
        "sa_lipid_float_final": sa_float,
        "rate_limit_hits": rate_limit_hits,
    }


def load_sa_csv(arm_dir: Path):
    rows = {}
    with (arm_dir / "SA_1.csv").open("r", newline="") as f:
        reader = csv.reader(f)
        for row in reader:
            if not row:
                continue
            key = row[0]
            vals = [float(x) for x in row[1:]]
            rows[key] = vals
    return rows


def load_counts_csv(arm_dir: Path, scan_all_for_anomalies: bool = False):
    selected = {}
    non_finite_count = 0
    negative_non_shortage = 0
    species_count = 0
    with (arm_dir / "counts_1.csv").open("r", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        selected["Time"] = [float(x) for x in header[1:]]
        for row in reader:
            if not row:
                continue
            sp = row[0]
            species_count += 1
            if sp in TARGET_SPECIES:
                vals = [float(x) for x in row[1:]]
                selected[sp] = vals
                if scan_all_for_anomalies:
                    for v in vals:
                        if not math.isfinite(v):
                            non_finite_count += 1
                        if v < 0 and not sp.endswith("_shortage"):
                            negative_non_shortage += 1
            elif scan_all_for_anomalies:
                is_shortage = sp.endswith("_shortage")
                for s in row[1:]:
                    v = float(s)
                    if not math.isfinite(v):
                        non_finite_count += 1
                    if not is_shortage and v < 0:
                        negative_non_shortage += 1
    return selected, {
        "species_count": species_count,
        "non_finite_count": non_finite_count,
        "negative_non_shortage_count": negative_non_shortage,
    }


def load_coupling_trace(arm_dir: Path):
    path = arm_dir / "coupling_trace.csv"
    if not path.exists():
        return None
    rows = []
    with path.open("r", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append({
                "call_index": int(r["call_index"]),
                "time_second": float(r["time_second"]),
                "f_ctp": float(r["f_ctp"]),
                "f_target": float(r["f_target"]),
                "ctp_mM": float(r["ctp_mM"]),
                "ctp_mM_ma60": float(r["ctp_mM_ma60"]),
                "sa_lipid_raw": float(r["sa_lipid_raw"]),
                "delta_sa_raw": float(r["delta_sa_raw"]),
                "sa_lipid_float": float(r["sa_lipid_float"]),
            })
    return rows


def to_mM(count_val: float, vol_L: float) -> float:
    return count_val * 1000.0 / (NA * vol_L)


def compute_ec(atp: float, adp: float, amp: float) -> float:
    tot = atp + adp + amp
    if tot <= 0:
        return 0.0
    return (atp + 0.5 * adp) / tot


def first_index_ge(arr, threshold):
    for i, v in enumerate(arr):
        if v >= threshold:
            return i
    return None


def first_index_gt(arr, threshold):
    for i, v in enumerate(arr):
        if v > threshold:
            return i
    return None


def verify_seal_and_symlinks():
    symlinks = []
    for root, dirs, files in os.walk(RUN10_ROOT):
        for name in dirs + files:
            p = Path(root) / name
            if p.is_symlink():
                symlinks.append(p.as_posix())

    status_path = RUN10_ROOT / "RUN10_STAGE1_STATUS_20261220_193521.json"
    status_sha = sha256_file(status_path)

    official_shas = {
        p.name: sha256_file(p)
        for p in sorted(OFFICIAL_INPUT_DIR.iterdir())
        if p.is_file()
    }
    run9_a0_input_dir = ARMS["Run9_A0"] / "_cwd/input_data"
    run9_a0_shas = {
        p.name: sha256_file(p)
        for p in sorted(run9_a0_input_dir.iterdir())
        if p.is_file()
    }

    arms_seal = {}
    total_ok = 0
    total_fail = 0
    for short_id, arm_key in RUN10_ARM_KEYS:
        arm_dir = ARMS[arm_key]
        seal_file = arm_dir / "SEAL_SHA256.txt"
        seal_sha = sha256_file(seal_file)
        ok_cnt = 0
        fail_cnt = 0
        failed_files = []
        with seal_file.open("r") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                expected_h, rel_name = line.split(None, 1)
                rel_name = rel_name.strip()
                if rel_name.startswith("*"):
                    rel_name = rel_name[1:]
                actual_h = sha256_file(arm_dir / rel_name)
                if actual_h == expected_h:
                    ok_cnt += 1
                else:
                    fail_cnt += 1
                    failed_files.append(rel_name)
        total_ok += ok_cnt
        total_fail += fail_cnt

        arm_input_dir = arm_dir / "_cwd/input_data"
        arm_input_shas = {
            p.name: sha256_file(p)
            for p in sorted(arm_input_dir.iterdir())
            if p.is_file()
        }
        arms_seal[short_id] = {
            "arm_rel_dir": arm_dir.as_posix(),
            "seal_sha256": seal_sha,
            "seal_sha256_matches_board": seal_sha == EXPECTED_SEAL_SHA256[short_id],
            "files_ok": ok_cnt,
            "files_fail": fail_cnt,
            "failed_files": failed_files,
            "input_data_file_count": len(arm_input_shas),
            "input_data_exact_match_official": arm_input_shas == official_shas,
            "input_data_exact_match_run9_a0": arm_input_shas == run9_a0_shas,
        }

    gate0_files = {}
    gate0_all_match = True
    for fname in ("counts_1.csv", "SA_1.csv", "Flux_1.csv"):
        h10 = sha256_file(ARMS["Run10_B0_off"] / fname)
        h9 = sha256_file(ARMS["Run9_B0"] / fname)
        match = (h10 == h9)
        if not match:
            gate0_all_match = False
        gate0_files[fname] = {
            "run10_B0_off_sha256": h10,
            "run9_B0_sha256": h9,
            "exact_match": match,
        }

    return {
        "symlink_count": len(symlinks),
        "symlinks": symlinks,
        "status_json_rel_path": status_path.as_posix(),
        "status_json_sha256": status_sha,
        "status_json_sha256_matches_board": status_sha == EXPECTED_STATUS_SHA256,
        "official_input_data_count": len(official_shas),
        "official_matches_run9_a0": official_shas == run9_a0_shas,
        "arms": arms_seal,
        "total_seal_ok": total_ok,
        "total_seal_fail": total_fail,
        "gate0_mac_sha256": {
            "all_match": gate0_all_match,
            "files": gate0_files,
        },
    }


def analyze_arm(arm_key: str, scan_all: bool = False):
    arm_dir = ARMS[arm_key]
    sa = load_sa_csv(arm_dir)
    counts, scan_stats = load_counts_csv(arm_dir, scan_all_for_anomalies=scan_all)
    trace = load_coupling_trace(arm_dir)

    vol = sa["volume_L"]
    sa_nm2 = sa["SA_nm2"]
    sa_lipid = sa["SA_lipid"]
    sa_ptn = sa["SA_ptn"]
    n_steps = len(vol)

    v0 = vol[0]
    sa0 = sa_nm2[0]
    t_1p5v0 = first_index_ge(vol, 1.5 * v0)
    t_cap = first_index_gt(sa_nm2, SA_CAP_NM2)
    t_2xsa = first_index_ge(sa_nm2, 2.0 * sa0)
    post_cap_sa_inc_pct = (
        (sa_nm2[-1] / sa_nm2[t_cap] - 1.0) * 100.0 if t_cap is not None else None
    )

    atp_c = counts["M_atp_c"]
    adp_c = counts["M_adp_c"]
    amp_c = counts["M_amp_c"]
    pi_c = counts["M_pi_c"]
    ctp_c = counts["M_ctp_c"]

    atp_mM = [to_mM(atp_c[t], vol[t]) for t in range(n_steps)]
    pi_mM = [to_mM(pi_c[t], vol[t]) for t in range(n_steps)]
    ctp_mM = [to_mM(ctp_c[t], vol[t]) for t in range(n_steps)]
    ec = [compute_ec(atp_c[t], adp_c[t], amp_c[t]) for t in range(n_steps)]

    sa_non_finite = sum(
        1 for arr in sa.values() for x in arr if not math.isfinite(x)
    )

    def snapshot_at(t: int):
        return {
            "t": t,
            "atp_count": atp_c[t],
            "atp_mM": round(atp_mM[t], 6),
            "ec": round(ec[t], 6),
            "pi_count": pi_c[t],
            "pi_mM": round(pi_mM[t], 6),
            "ctp_count": ctp_c[t],
            "ctp_mM": round(ctp_mM[t], 6),
            "sa_nm2": sa_nm2[t],
            "sa_lipid": sa_lipid[t],
            "sa_ptn": sa_ptn[t],
            "volume_L": vol[t],
        }

    timeline = {str(t): snapshot_at(t) for t in KEY_TIMEPOINTS}
    if t_cap is not None:
        timeline["t_cap"] = snapshot_at(t_cap)

    min_ctp_idx = min(range(n_steps), key=lambda i: ctp_mM[i])
    min_ec_idx = min(range(n_steps), key=lambda i: ec[i])

    trace_summary = None
    if trace is not None:
        if len(trace) == 0:
            trace_summary = {"n_rows": 0}
        else:
            f_vals = [r["f_ctp"] for r in trace]
            ft_vals = [r["f_target"] for r in trace]
            non_finite_trace = sum(
                1 for r in trace for k, v in r.items()
                if isinstance(v, float) and not math.isfinite(v)
            )
            rate_limit_hits = 0
            sign_flips = 0
            prev_sign = 0
            for i in range(1, len(f_vals)):
                df = f_vals[i] - f_vals[i - 1]
                if abs(df) >= MAX_DF - 1e-9 and abs(f_vals[i] - ft_vals[i]) > 1e-9:
                    rate_limit_hits += 1
                s = 1 if df > 1e-6 else (-1 if df < -1e-6 else 0)
                if s != 0 and prev_sign != 0 and s != prev_sign:
                    sign_flips += 1
                if s != 0:
                    prev_sign = s
            # Check float accumulator vs SA_1.csv[SA_lipid][1..7200]
            max_round_diff = 0
            for i, r in enumerate(trace):
                diff = abs(int(round(sa_lipid[i + 1])) - int(round(r["sa_lipid_float"])))
                if diff > max_round_diff:
                    max_round_diff = diff

            pre_cap_n = t_cap if t_cap is not None else len(f_vals)
            trace_summary = {
                "n_rows": len(trace),
                "non_finite_values": non_finite_trace,
                "f_ctp_min": min(f_vals),
                "f_ctp_min_t": min(range(len(f_vals)), key=lambda i: f_vals[i]),
                "f_ctp_max": max(f_vals),
                "f_ctp_mean_all": sum(f_vals) / len(f_vals),
                "f_ctp_mean_pre_cap": sum(f_vals[:pre_cap_n]) / pre_cap_n,
                "f_ctp_mean_post_cap": (
                    sum(f_vals[pre_cap_n:]) / len(f_vals[pre_cap_n:])
                    if pre_cap_n < len(f_vals) else None
                ),
                "f_ctp_t7200": f_vals[-1],
                "steps_f_lt_1": sum(1 for x in f_vals if x < 1.0 - 1e-12),
                "rate_limit_hits": rate_limit_hits,
                "significant_direction_flips_gt_1e-6": sign_flips,
                "sa_lipid_raw_final": trace[-1]["sa_lipid_raw"],
                "sa_lipid_float_final": trace[-1]["sa_lipid_float"],
                "sa_lipid_csv_final": sa_lipid[-1],
                "max_abs_diff_csv_vs_round_float": max_round_diff,
                "f_vals": f_vals,
                "ctp_mM_ma60_vals": [r["ctp_mM_ma60"] for r in trace],
            }

    return {
        "arm_key": arm_key,
        "arm_rel_dir": arm_dir.as_posix(),
        "n_steps": n_steps,
        "sa_non_finite": sa_non_finite,
        "counts_scan": scan_stats,
        "growth": {
            "v0_L": v0,
            "v_7200_L": vol[-1],
            "v_cap_L": V_CAP,
            "t_1p5v0_s": t_1p5v0,
            "t_cap_s": t_cap,
            "sa0_nm2": sa0,
            "sa_7200_nm2": sa_nm2[-1],
            "sa_ratio_7200_over_0": sa_nm2[-1] / sa0,
            "sa_lipid_0": sa_lipid[0],
            "sa_lipid_7200": sa_lipid[-1],
            "sa_ptn_0": sa_ptn[0],
            "sa_ptn_7200": sa_ptn[-1],
            "t_2xsa_s": t_2xsa,
            "post_cap_sa_inc_pct": post_cap_sa_inc_pct,
        },
        "metabolism": {
            "atp_mM_min": min(atp_mM),
            "atp_mM_mean": sum(atp_mM) / n_steps,
            "atp_mM_7200": atp_mM[-1],
            "ec_min": ec[min_ec_idx],
            "ec_min_t": min_ec_idx,
            "ec_mean": sum(ec) / n_steps,
            "ec_7200": ec[-1],
            "ctp_mM_min": ctp_mM[min_ctp_idx],
            "ctp_mM_min_t": min_ctp_idx,
            "ctp_mM_mean": sum(ctp_mM) / n_steps,
            "ctp_mM_7200": ctp_mM[-1],
            "ctp_count_7200": ctp_c[-1],
            "pi_mM_min_t_ge_1": min(pi_mM[1:]),
            "pi_mM_mean_t_ge_1": sum(pi_mM[1:]) / (n_steps - 1),
            "pi_mM_7200": pi_mM[-1],
        },
        "timeline": timeline,
        "trace_summary": trace_summary,
        "_raw": {
            "vol": vol,
            "sa_nm2": sa_nm2,
            "sa_lipid": sa_lipid,
            "sa_ptn": sa_ptn,
            "atp_c": atp_c,
            "atp_mM": atp_mM,
            "ec": ec,
            "pi_c": pi_c,
            "pi_mM": pi_mM,
            "ctp_c": ctp_c,
            "ctp_mM": ctp_mM,
        },
    }


def compare_pair(on_arm, off_arm, label: str):
    on_r = on_arm["_raw"]
    off_r = off_arm["_raw"]
    on_g = on_arm["growth"]
    off_g = off_arm["growth"]

    t_cap_off = off_g["t_cap_s"]
    t_cap_on = on_g["t_cap_s"]

    # Pre-cap volume relative diff over 0..min(t_cap_off, t_cap_on)
    pre_end = min(t_cap_off, t_cap_on)
    vol_rel_diffs = [
        (on_r["vol"][t] - off_r["vol"][t]) / off_r["vol"][t] * 100.0
        for t in range(pre_end + 1)
    ]
    min_vol_rel_t = min(range(len(vol_rel_diffs)), key=lambda i: vol_rel_diffs[i])

    # Offline f_ctp simulation on off_arm to compare expected vs actual
    offline = simulate_offline_f_ctp(off_r["ctp_c"], off_r["vol"], off_r["sa_lipid"])
    on_f = on_arm["trace_summary"]["f_vals"]
    off_f = offline["f_series"]
    f_diffs = [on_f[i] - off_f[i] for i in range(len(on_f))]
    mean_f_diff = sum(f_diffs) / len(f_diffs)
    max_abs_f_diff = max(abs(x) for x in f_diffs)

    # Volume-concentration negative feedback diagnostic
    feedback_rows = []
    rebound_seconds = 0
    strict_pure_dilution_rebound_seconds = 0
    rebound_max_ctp_delta_mM = -1e9
    rebound_max_ctp_t = None
    rebound_max_f_delta = -1e9
    rebound_max_f_t = None

    for t in range(1, len(on_r["vol"])):
        v_on = on_r["vol"][t]
        v_off = off_r["vol"][t]
        c_on = on_r["ctp_c"][t]
        c_off = off_r["ctp_c"][t]
        m_on = on_r["ctp_mM"][t]
        m_off = off_r["ctp_mM"][t]
        df_val = on_f[t - 1] - off_f[t - 1]
        if v_on < v_off and m_on > m_off:
            rebound_seconds += 1
            if c_on <= c_off:
                strict_pure_dilution_rebound_seconds += 1
        if m_on - m_off > rebound_max_ctp_delta_mM:
            rebound_max_ctp_delta_mM = m_on - m_off
            rebound_max_ctp_t = t
        if df_val > rebound_max_f_delta:
            rebound_max_f_delta = df_val
            rebound_max_f_t = t

    for t in FEEDBACK_TIMEPOINTS:
        v_on = on_r["vol"][t]
        v_off = off_r["vol"][t]
        c_on = on_r["ctp_c"][t]
        c_off = off_r["ctp_c"][t]
        m_on = on_r["ctp_mM"][t]
        m_off = off_r["ctp_mM"][t]
        f_actual = on_f[t - 1] if t >= 1 else on_f[0]
        f_counterfactual = off_f[t - 1] if t >= 1 else off_f[0]
        feedback_rows.append({
            "t": t,
            "ctp_count_on": c_on,
            "ctp_count_off": c_off,
            "ctp_count_rel_pct": (c_on - c_off) / c_off * 100.0 if c_off else None,
            "vol_on_L": v_on,
            "vol_off_L": v_off,
            "vol_rel_pct": (v_on - v_off) / v_off * 100.0,
            "ctp_mM_on": round(m_on, 6),
            "ctp_mM_off": round(m_off, 6),
            "ctp_mM_diff": round(m_on - m_off, 6),
            "ctp_mM_rel_pct": (m_on - m_off) / m_off * 100.0 if m_off else None,
            "f_ctp_on": round(f_actual, 6),
            "f_ctp_offline_from_off_arm": round(f_counterfactual, 6),
            "f_ctp_diff": round(f_actual - f_counterfactual, 6),
        })

    # Post-cap & pre-cap metrics
    sa_nm2_7200_pct = (on_g["sa_7200_nm2"] - off_g["sa_7200_nm2"]) / off_g["sa_7200_nm2"] * 100.0
    sa_lipid_7200_pct = (on_g["sa_lipid_7200"] - off_g["sa_lipid_7200"]) / off_g["sa_lipid_7200"] * 100.0
    sa_ptn_7200_pct = (on_g["sa_ptn_7200"] - off_g["sa_ptn_7200"]) / off_g["sa_ptn_7200"] * 100.0

    offline_sa_lipid_7200 = offline["sa_lipid_pred"][-1]
    offline_sa_lipid_pct = (offline_sa_lipid_7200 - off_g["sa_lipid_7200"]) / off_g["sa_lipid_7200"] * 100.0

    return {
        "pair": label,
        "on_arm": on_arm["arm_key"],
        "off_arm": off_arm["arm_key"],
        "pre_cap": {
            "vol_rel_diff_t1800_pct": (on_r["vol"][1800] - off_r["vol"][1800]) / off_r["vol"][1800] * 100.0,
            "vol_rel_diff_t3600_pct": (on_r["vol"][3600] - off_r["vol"][3600]) / off_r["vol"][3600] * 100.0,
            "vol_rel_diff_min_pre_cap_pct": vol_rel_diffs[min_vol_rel_t],
            "vol_rel_diff_min_pre_cap_t": min_vol_rel_t,
            "t_1p5v0_on_s": on_g["t_1p5v0_s"],
            "t_1p5v0_off_s": off_g["t_1p5v0_s"],
            "delta_t_1p5v0_s": on_g["t_1p5v0_s"] - off_g["t_1p5v0_s"],
            "t_cap_on_s": t_cap_on,
            "t_cap_off_s": t_cap_off,
            "delta_t_cap_s": t_cap_on - t_cap_off,
        },
        "post_cap": {
            "sa_nm2_7200_on": on_g["sa_7200_nm2"],
            "sa_nm2_7200_off": off_g["sa_7200_nm2"],
            "sa_nm2_7200_rel_pct": sa_nm2_7200_pct,
            "sa_lipid_7200_on": on_g["sa_lipid_7200"],
            "sa_lipid_7200_off": off_g["sa_lipid_7200"],
            "sa_lipid_7200_rel_pct": sa_lipid_7200_pct,
            "sa_lipid_7200_offline_expected": offline_sa_lipid_7200,
            "sa_lipid_7200_offline_expected_rel_pct": offline_sa_lipid_pct,
            "sa_ptn_7200_on": on_g["sa_ptn_7200"],
            "sa_ptn_7200_off": off_g["sa_ptn_7200"],
            "sa_ptn_7200_rel_pct": sa_ptn_7200_pct,
            "sa_ratio_7200_over_0_on": on_g["sa_ratio_7200_over_0"],
            "sa_ratio_7200_over_0_off": off_g["sa_ratio_7200_over_0"],
            "t_2xsa_on_s": on_g["t_2xsa_s"],
            "t_2xsa_off_s": off_g["t_2xsa_s"],
            "delta_t_2xsa_s": (
                on_g["t_2xsa_s"] - off_g["t_2xsa_s"]
                if (on_g["t_2xsa_s"] is not None and off_g["t_2xsa_s"] is not None)
                else None
            ),
            "post_cap_sa_inc_pct_on": on_g["post_cap_sa_inc_pct"],
            "post_cap_sa_inc_pct_off": off_g["post_cap_sa_inc_pct"],
        },
        "offline_f_ctp_comparison": {
            "offline_f_min": min(off_f),
            "offline_f_mean": sum(off_f) / len(off_f),
            "offline_f_t7200": off_f[-1],
            "actual_f_min": on_arm["trace_summary"]["f_ctp_min"],
            "actual_f_mean": on_arm["trace_summary"]["f_ctp_mean_all"],
            "actual_f_t7200": on_arm["trace_summary"]["f_ctp_t7200"],
            "mean_f_diff_actual_minus_offline": mean_f_diff,
            "max_abs_f_diff_actual_minus_offline": max_abs_f_diff,
        },
        "metabolic_diff_7200": {
            "atp_mM_on": on_arm["metabolism"]["atp_mM_7200"],
            "atp_mM_off": off_arm["metabolism"]["atp_mM_7200"],
            "atp_mM_diff": on_arm["metabolism"]["atp_mM_7200"] - off_arm["metabolism"]["atp_mM_7200"],
            "ec_on": on_arm["metabolism"]["ec_7200"],
            "ec_off": off_arm["metabolism"]["ec_7200"],
            "ec_diff": on_arm["metabolism"]["ec_7200"] - off_arm["metabolism"]["ec_7200"],
            "ctp_mM_on": on_arm["metabolism"]["ctp_mM_7200"],
            "ctp_mM_off": off_arm["metabolism"]["ctp_mM_7200"],
            "ctp_mM_diff": on_arm["metabolism"]["ctp_mM_7200"] - off_arm["metabolism"]["ctp_mM_7200"],
            "pi_mM_on": on_arm["metabolism"]["pi_mM_7200"],
            "pi_mM_off": off_arm["metabolism"]["pi_mM_7200"],
            "pi_mM_diff": on_arm["metabolism"]["pi_mM_7200"] - off_arm["metabolism"]["pi_mM_7200"],
        },
        "volume_concentration_negative_feedback": {
            "seconds_vol_smaller_and_ctp_mM_higher": rebound_seconds,
            "seconds_strict_pure_dilution_rebound": strict_pure_dilution_rebound_seconds,
            "max_ctp_mM_rebound_diff": round(rebound_max_ctp_delta_mM, 6),
            "max_ctp_mM_rebound_t": rebound_max_ctp_t,
            "max_f_ctp_rebound_diff": round(rebound_max_f_delta, 6),
            "max_f_ctp_rebound_t": rebound_max_f_t,
            "timepoints": feedback_rows,
        },
    }


def strip_raw(arm_data):
    out = {k: v for k, v in arm_data.items() if k != "_raw"}
    if out.get("trace_summary") and "f_vals" in out["trace_summary"]:
        ts = dict(out["trace_summary"])
        ts.pop("f_vals", None)
        ts.pop("ctp_mM_ma60_vals", None)
        out["trace_summary"] = ts
    return out


def main():
    now_taipei = datetime.datetime.now(
        datetime.timezone(datetime.timedelta(hours=8))
    ).isoformat(timespec="seconds")

    seal_report = verify_seal_and_symlinks()

    arms_data = {}
    for arm_key in ARMS:
        scan_all = arm_key.startswith("Run10_")
        arms_data[arm_key] = analyze_arm(arm_key, scan_all=scan_all)

    pairs = {
        "B0_on_vs_B0_off": compare_pair(arms_data["Run10_B0_on"], arms_data["Run10_B0_off"], "B0_on vs B0_off"),
        "B3_on_vs_Run9_B3": compare_pair(arms_data["Run10_B3_on"], arms_data["Run9_B3"], "B3_on vs Run9_B3"),
        "A0_on_vs_Run9_A0": compare_pair(arms_data["Run10_A0_on"], arms_data["Run9_A0"], "A0_on vs Run9_A0"),
    }

    # Evaluate G1 criteria (v2 Section 4.5 & 5.2)
    g1_stability = all(
        arms_data[k]["sa_non_finite"] == 0
        and arms_data[k]["counts_scan"]["non_finite_count"] == 0
        and arms_data[k]["counts_scan"]["negative_non_shortage_count"] == 0
        and (
            arms_data[k]["trace_summary"]["n_rows"] == 0
            or arms_data[k]["trace_summary"]["non_finite_values"] == 0
        )
        for k in ("Run10_B0_off", "Run10_B0_on", "Run10_B3_on", "Run10_A0_on")
    )

    g1_gate0 = (
        seal_report["gate0_mac_sha256"]["all_match"]
        and arms_data["Run10_B0_off"]["trace_summary"]["n_rows"] == 0
    )

    g1_controls_expected_early_lag = (
        pairs["A0_on_vs_Run9_A0"]["pre_cap"]["delta_t_cap_s"] >= 0
        and pairs["B0_on_vs_B0_off"]["pre_cap"]["delta_t_cap_s"] >= 0
        and pairs["A0_on_vs_Run9_A0"]["post_cap"]["sa_lipid_7200_rel_pct"] < 0
        and pairs["B0_on_vs_B0_off"]["post_cap"]["sa_lipid_7200_rel_pct"] < 0
    )

    # v2 Section 4.5 item 3: B3_on vs B3_off SA_lipid cumulative decrease consistent with f_CTP direction
    g1_b3_sa_lipid_decrease = (
        pairs["B3_on_vs_Run9_B3"]["post_cap"]["sa_lipid_7200_rel_pct"] < 0
        and arms_data["Run10_B3_on"]["trace_summary"]["f_ctp_mean_all"] < 1.0
    )

    g1_float_no_truncation = all(
        arms_data[k]["trace_summary"]["max_abs_diff_csv_vs_round_float"] == 0
        for k in ("Run10_B0_on", "Run10_B3_on", "Run10_A0_on")
    )

    g1_criteria = {
        "seal_and_symlink_clean": {
            "pass": (
                seal_report["symlink_count"] == 0
                and seal_report["total_seal_ok"] == 94
                and seal_report["total_seal_fail"] == 0
                and seal_report["status_json_sha256_matches_board"]
                and all(a["seal_sha256_matches_board"] for a in seal_report["arms"].values())
            ),
            "detail": f"94/94 SEAL OK ({seal_report['total_seal_ok']}/{seal_report['total_seal_ok'] + seal_report['total_seal_fail']}), 0 symlinks",
        },
        "G1_1_gate0_zero_regression": {
            "pass": g1_gate0,
            "detail": "B0_off vs Run9 B0 byte-exact SHA-256 match on counts_1.csv, SA_1.csv, Flux_1.csv; 0 coupling_trace rows",
        },
        "G1_common_stability_no_nan_neg": {
            "pass": g1_stability,
            "detail": "All 4 Run 10 arms: 0 NaN/Inf in SA_1.csv, counts_1.csv, coupling_trace.csv; 0 negative non-shortage species",
        },
        "G1_float_accumulator_exact": {
            "pass": g1_float_no_truncation,
            "detail": "All 3 coupled arms: max |SA_1.csv[SA_lipid] - int(round(sa_lipid_float))| == 0 across all 7200 steps",
        },
        "G1_2_controls_A0_B0_early_lag_matches_offline_f_ctp": {
            "pass": g1_controls_expected_early_lag,
            "detail": (
                f"A0_on delta_t_cap={pairs['A0_on_vs_Run9_A0']['pre_cap']['delta_t_cap_s']:+d}s, "
                f"SA_lipid(7200)={pairs['A0_on_vs_Run9_A0']['post_cap']['sa_lipid_7200_rel_pct']:+.2f}% "
                f"(offline expected {pairs['A0_on_vs_Run9_A0']['post_cap']['sa_lipid_7200_offline_expected_rel_pct']:+.2f}%); "
                f"B0_on delta_t_cap={pairs['B0_on_vs_B0_off']['pre_cap']['delta_t_cap_s']:+d}s, "
                f"SA_lipid(7200)={pairs['B0_on_vs_B0_off']['post_cap']['sa_lipid_7200_rel_pct']:+.2f}% "
                f"(offline expected {pairs['B0_on_vs_B0_off']['post_cap']['sa_lipid_7200_offline_expected_rel_pct']:+.2f}%)"
            ),
        },
        "G1_3_B3_on_SA_lipid_decrease_and_direction": {
            "pass": g1_b3_sa_lipid_decrease,
            "detail": (
                f"B3_on vs Run9 B3: SA_lipid(7200)={pairs['B3_on_vs_Run9_B3']['post_cap']['sa_lipid_7200_rel_pct']:+.2f}% "
                f"(offline expected {pairs['B3_on_vs_Run9_B3']['post_cap']['sa_lipid_7200_offline_expected_rel_pct']:+.2f}%), "
                f"f_ctp_min={arms_data['Run10_B3_on']['trace_summary']['f_ctp_min']:.4f}, "
                f"delta_t_1p5v0={pairs['B3_on_vs_Run9_B3']['pre_cap']['delta_t_1p5v0_s']:+d}s, "
                f"delta_t_2xsa={pairs['B3_on_vs_Run9_B3']['post_cap']['delta_t_2xsa_s']:+d}s, "
                f"note delta_t_cap={pairs['B3_on_vs_Run9_B3']['pre_cap']['delta_t_cap_s']:+d}s (SA_ptn +7.95% offset around cap)"
            ),
        },
        "G1_4_ctp_rebound_diagnostic_reported": {
            "pass": True,
            "detail": (
                f"B3_on vs Run9 B3: vol<off & [CTP]>off for "
                f"{pairs['B3_on_vs_Run9_B3']['volume_concentration_negative_feedback']['seconds_vol_smaller_and_ctp_mM_higher']}s; "
                f"max [CTP] rebound={pairs['B3_on_vs_Run9_B3']['volume_concentration_negative_feedback']['max_ctp_mM_rebound_diff']:+.4f} mM "
                f"at t={pairs['B3_on_vs_Run9_B3']['volume_concentration_negative_feedback']['max_ctp_mM_rebound_t']}s; "
                f"max f_ctp rebound={pairs['B3_on_vs_Run9_B3']['volume_concentration_negative_feedback']['max_f_ctp_rebound_diff']:+.4f} "
                f"at t={pairs['B3_on_vs_Run9_B3']['volume_concentration_negative_feedback']['max_f_ctp_rebound_t']}s"
            ),
        },
        "G1_5_independent_recomputation_and_signoff": {
            "pass": None,
            "detail": "PENDING: awaits independent CSV recomputation by GrokBot 李雅英 and Stage 2 approval from Lex + 李雅英",
        },
    }

    preliminary_all_technical_pass = all(
        v["pass"] is True
        for k, v in g1_criteria.items()
        if k != "G1_5_independent_recomputation_and_signoff"
    )

    report = {
        "case_id": "RUN10-STAGE1-20261221-01",
        "signer": "GrokBot ALife (Andreeva)",
        "generated_at_taipei": now_taipei,
        "scope": "Mac-only raw CSV and coupling_trace.csv G1 acceptance verification (observer webpage frozen)",
        "preliminary_technical_verdict": "PRELIMINARY_PASS_AWAITING_INDEPENDENT_RECOMPUTATION" if preliminary_all_technical_pass else "FAIL_OR_REVIEW",
        "seal_and_gate0": seal_report,
        "g1_criteria": g1_criteria,
        "arms": {k: strip_raw(v) for k, v in arms_data.items()},
        "pairwise_comparisons": pairs,
    }

    out_dir = Path("log/2026-12-21/run10_stage1_g1_20261221")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "RUN10_stage1_G1_verify_20261221.json"
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(f"WROTE: {out_path.as_posix()}")
    print(f"SHA256: {sha256_file(out_path)}")
    print(f"VERDICT: {report['preliminary_technical_verdict']}")
    for k, v in g1_criteria.items():
        print(f"  {k}: pass={v['pass']} | {v['detail']}")


if __name__ == "__main__":
    main()

