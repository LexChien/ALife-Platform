#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Run 10 Stage 3 pre-registered G3 verifier (Pi bidirectional gating + three-factor integration).
# r2: GrokBot ALife (Andreeva), 2027-01-01 Asia/Taipei. Add-only revision of verify_run10_stage3_g3.py.
#     r1 identity failure: label switches are named enable / use_*; r1 read only coupling_enable / coupling_use_*.
#     All pre-registered thresholds unchanged.
#
# Signer: GrokBot ALife (Andreeva)
# Written: 2026-12-28 Asia/Taipei (+0800)
# Case: RUN10-STAGE3-20261228-01
# Status: candidate, add-only. Thresholds are PRE-REGISTERED here before any Stage 3 run and must not be
#         relaxed after seeing results. Awaiting GrokBot 李雅英 review.
# Python 3.7 compatible; standard library only. Read-only on run directories.
#
# Hard gates (any failure -> exit 2):
#   H0  Gate 0: S3 B0_off counts_1/SA_1/Flux_1 byte-identical (SHA-256) to Run 9-B0; n_trace_rows == 0;
#       proof: stage3 communicate SHA, four switches all False.
#   H0b S3 B2_off counts_1/SA_1/Flux_1 byte-identical to Run 9-B2 (Pi clamp, coupling disabled); n_trace_rows == 0.
#   H0c Optional Pi-off decomposition arms (B0_ec_ctp / B2_ec_ctp), when supplied: byte-identical to the
#       supplied Stage 2 reference dirs (G3 item 1: coupling_use_pi off -> Stage 2 result 0-cell EXACT_MATCH).
#   H1  Stability for every supplied active arm: 7200 trace rows; 0 non-finite cells in counts/SA/Flux/trace;
#       0 negative molecule counts (M_* rows); per-factor |df| <= 0.02 + 1e-9; late std (time_second >= 5999) of f_total
#       <= 0.05; total variation of f_total <= 5.0 (stability limits inherited from G2 r6).
#   H2  Float accumulator: recomputed recursion == recorded sa_lipid_float exactly; int(round()) == SA_lipid.
#   H3  f_Pi formula recomputed from recorded pi_mM_ma60 and recorded Pi params matches f_pi_target (<=1e-12);
#       60 s trailing MA recomputed from pi_mM matches pi_mM_ma60 (<=1e-9); f_pi equals rate-limited target.
#   H4  Bidirectional response: B0_pi low-side active (min f_pi_low < 1) and high-side ~inactive
#       (min f_pi_high t>=60 >= 0.99); B2_pi high-side active (mean f_pi_high t>=60 <= 0.05) and
#       mean f_pi(B2_pi, t>=60) < mean f_pi(B0_pi, t>=60).
#   H5  Three-factor arms: f_total == f_ctp * f_ec * f_pi (<=1e-12); Pi-only arms: f_total == f_pi.
#   H6  Pi clamp arms: ledger has 7200 apply records, post M_pi_c == target_count.
#   H7  Proof/label consistency: arm_id, four switches, communicate SHA match the arm definition.
# Report-only (never changes the verdict): control-arm drift, SA_lipid / milestones, direction of B2 response,
#   interaction decomposition when decomposition arms are supplied.
from __future__ import print_function

import argparse
import csv
import datetime
import hashlib
import json
import math
import sys
from pathlib import Path

CASE_ID = "RUN10-STAGE3-20261228-01"
SIGNER = "GrokBot ALife (Andreeva)"
TAIPEI = datetime.timezone(datetime.timedelta(hours=8))
COMM10S3_SHA = "25e02bb04b73d23be877887bb1a321686d54607cdc62f3f83d8ae56c3e00a556"
GATE0_FILES = ("counts_1.csv", "SA_1.csv", "Flux_1.csv")
N_TRACE = 7200
MAX_DF = 0.02
DF_TOL = 1e-9
LATE_STD_MAX = 0.05
LATE_STD_START_SECOND = 5999
TV_MAX = 5.0
FORMULA_TOL = 1e-12
MA_TOL = 1e-9
PRODUCT_TOL = 1e-12
B0_HIGH_SIDE_MIN = 0.99
B2_HIGH_SIDE_MEAN_MAX = 0.05
RADIUS_2V = 2.52e-7
SA_CAP_NM2 = 4.0 * math.pi * ((RADIUS_2V * 1e9) ** 2)

ARM_DEF = {
    "B0_off": (False, False, False, False, "none"),
    "B0_pi": (True, False, False, True, "none"),
    "B2_off": (False, False, False, False, "pi_clamp"),
    "B2_pi": (True, False, False, True, "pi_clamp"),
    "B0_3f": (True, True, True, True, "none"),
    "B2_3f": (True, True, True, True, "pi_clamp"),
    "B0_ec_ctp": (True, True, True, False, "none"),
    "B2_ec_ctp": (True, True, True, False, "pi_clamp"),
    "A0_off": (False, False, False, False, "none"),
    "A0_pi": (True, False, False, True, "none"),
    "A2_off": (False, False, False, False, "pi_clamp"),
    "A2_pi": (True, False, False, True, "pi_clamp"),
    "A0_3f": (True, True, True, True, "none"),
    "A2_3f": (True, True, True, True, "pi_clamp"),
}
REQUIRED = ("B0_off", "B0_pi", "B2_off", "B2_pi", "B0_3f", "B2_3f")


def now_taipei():
    return datetime.datetime.now(TAIPEI).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def sha256_file(p):
    h = hashlib.sha256()
    with open(str(p), "rb") as fh:
        for c in iter(lambda: fh.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def fnum(v):
    if v is None:
        return None
    s = str(v).strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        s = s[1:-1]
    if s == "" or s == "None":
        return None
    return float(s)


def read_rows(p):
    d = {}
    with open(str(p), newline="") as fh:
        for r in csv.reader(fh):
            if r:
                d[r[0]] = r[1:]
    return d


def read_trace(arm_dir):
    p = Path(arm_dir) / "coupling_trace.csv"
    if not p.is_file():
        return None
    with open(str(p), newline="") as fh:
        return list(csv.DictReader(fh))


def read_json(p):
    p = Path(p)
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return None


def byte_compare(ref_dir, got_dir):
    out = {}
    ok = True
    for n in GATE0_FILES:
        a, b = Path(ref_dir) / n, Path(got_dir) / n
        if not a.is_file() or not b.is_file():
            out[n] = {"present": False, "sha256_match": False}
            ok = False
            continue
        sa, sb = sha256_file(a), sha256_file(b)
        out[n] = {"ref_sha256": sa, "got_sha256": sb, "sha256_match": sa == sb}
        ok = ok and sa == sb
    return ok, out


def scan_csv(arm_dir):
    nonfinite = 0
    negative = 0
    for n in GATE0_FILES:
        p = Path(arm_dir) / n
        if not p.is_file():
            return {"missing": n, "nonfinite": None, "negative_counts": None}
        with open(str(p), newline="") as fh:
            for r in csv.reader(fh):
                if not r:
                    continue
                is_mol = n == "counts_1.csv" and r[0].startswith("M_")
                for c in r[1:]:
                    try:
                        v = float(c)
                    except ValueError:
                        continue
                    if not math.isfinite(v):
                        nonfinite += 1
                    elif is_mol and v < 0:
                        negative += 1
    return {"nonfinite": nonfinite, "negative_counts": negative}


def stability(series, times):
    if len(series) < 2:
        return {"max_abs_df": 0.0, "total_variation": 0.0, "late_std": 0.0}
    if len(times) != len(series):
        raise ValueError("time_second and series length mismatch")
    dfs = [series[i] - series[i - 1] for i in range(1, len(series))]
    # late_std uses time_second >= 5999 (r1: series[5999:], whose header incorrectly said t>=6000).
    # For time_second = 0..7199 this is 5999..7199 inclusive: 1201 points. Threshold unchanged.
    # Series shorter than 6000 retain r1 behavior and use the whole series.
    late = [x for x, t in zip(series, times) if t >= LATE_STD_START_SECOND] if len(series) >= 6000 else series
    mu = sum(late) / len(late)
    return {"max_abs_df": max(abs(d) for d in dfs), "total_variation": sum(abs(d) for d in dfs),
            "late_std": math.sqrt(sum((x - mu) ** 2 for x in late) / len(late))}


def first_ge(arr, thr):
    for i, v in enumerate(arr):
        if v >= thr:
            return i
    return None


def sa_metrics(arm_dir):
    sa = read_rows(Path(arm_dir) / "SA_1.csv")
    lip = [float(x) for x in sa["SA_lipid"]]
    nm = [float(x) for x in sa["SA_nm2"]]
    vol = [float(x) for x in sa["volume_L"]]
    return {"SA_lipid_7200": lip[-1], "SA_nm2_7200": nm[-1], "SA_ptn_7200": float(sa["SA_ptn"][-1]),
            "t_1p5V0": first_ge(vol, 1.5 * vol[0]), "t_cap": first_ge(nm, SA_CAP_NM2),
            "t_2xSA_lipid": first_ge(lip, 2.0 * lip[0]), "n_points": len(lip)}


def switches_of(d):
    if d is None:
        return None
    out = []
    for name in ("enable", "use_ctp", "use_ec", "use_pi"):
        legacy = "coupling_" + name
        # RUN10_ARM_LABEL.json uses enable / use_*; loaded_communicate_proof.json uses the legacy names.
        # Test key presence so that a recorded False is kept.
        if name in d:
            if legacy in d and not (d[legacy] == d[name] and isinstance(d[legacy], bool) == isinstance(d[name], bool)):
                out.append("conflicting switch fields: " + name + " / " + legacy)
            else:
                out.append(d[name])
        elif legacy in d:
            out.append(d[legacy])
        else:
            out.append(None)
    return tuple(out)


def check_identity(arm, arm_dir):
    exp = ARM_DEF[arm]
    proof = read_json(Path(arm_dir) / "loaded_communicate_proof.json")
    label = read_json(Path(arm_dir) / "RUN10_ARM_LABEL.json")
    res = {"proof_present": proof is not None, "label_present": label is not None}
    ok = proof is not None and label is not None
    if proof is not None:
        res["proof_switches"] = list(switches_of(proof))
        res["proof_sha256"] = proof.get("sha256")
        res["proof_arm_id"] = proof.get("arm_id")
        ok = ok and switches_of(proof) == tuple(exp[:4]) and proof.get("sha256") == COMM10S3_SHA \
            and proof.get("sha256_match") is True and proof.get("arm_id") == arm
    if label is not None:
        res["label_arm_id"] = label.get("arm_id")
        res["label_switches"] = list(switches_of(label))
        ok = ok and label.get("arm_id") == arm and switches_of(label) == tuple(exp[:4])
    res["expected_switches"] = list(exp[:4])
    res["pass"] = bool(ok)
    return res


def check_active(arm, arm_dir):
    exp = ARM_DEF[arm]
    out = {"arm": arm}
    ok = True
    tr = read_trace(arm_dir)
    if tr is None:
        return {"arm": arm, "pass": False, "error": "coupling_trace.csv missing"}
    out["n_trace_rows"] = len(tr)
    ok = ok and len(tr) == N_TRACE
    sc = scan_csv(arm_dir)
    out["csv_scan"] = sc
    ok = ok and sc.get("nonfinite") == 0 and sc.get("negative_counts") == 0
    cols = {}
    nonfinite_trace = 0
    for key in ("f_ctp", "f_ec", "f_pi", "f_total", "sa_lipid_float", "delta_sa_raw", "sa_lipid_raw"):
        vals = []
        for r in tr:
            v = fnum(r.get(key))
            if v is None or not math.isfinite(v):
                nonfinite_trace += 1
                v = float("nan")
            vals.append(v)
        cols[key] = vals
    if exp[3]:
        for key in ("f_pi_target", "f_pi_low", "f_pi_high", "pi_mM", "pi_mM_ma60", "k_pi_low", "k_pi_high", "m_pi"):
            vals = []
            for r in tr:
                v = fnum(r.get(key))
                if v is None or not math.isfinite(v):
                    nonfinite_trace += 1
                    v = float("nan")
                vals.append(v)
            cols[key] = vals
    out["nonfinite_trace_cells"] = nonfinite_trace
    ok = ok and nonfinite_trace == 0
    if nonfinite_trace:
        out["pass"] = False
        return out
    times = [fnum(r.get("time_second")) for r in tr]
    bad_times = sum(1 for t in times if t is None or not math.isfinite(t))
    late_times = [t for t in times if t is not None and math.isfinite(t) and t >= LATE_STD_START_SECOND]
    if bad_times or (len(tr) >= 6000 and not late_times):
        out["pass"] = False
        out["error"] = "time_second missing, non-finite, or no rows in late_std window"
        out["invalid_time_second_rows"] = bad_times
        return out
    st = {k: stability(cols[k], times) for k in ("f_ctp", "f_ec", "f_pi", "f_total")}
    out["stability"] = st
    out["late_std_window"] = {
        "definition": "time_second >= 5999",
        "fallback_whole_series": len(tr) < 6000,
        "n_points": len(late_times) if len(tr) >= 6000 else len(tr),
        "first_time_second": (late_times[0] if late_times else None) if len(tr) >= 6000 else (times[0] if times else None),
        "last_time_second": (late_times[-1] if late_times else None) if len(tr) >= 6000 else (times[-1] if times else None),
    }
    rate_ok = all(st[k]["max_abs_df"] <= MAX_DF + DF_TOL for k in ("f_ctp", "f_ec", "f_pi"))
    osc_ok = st["f_total"]["late_std"] <= LATE_STD_MAX and st["f_total"]["total_variation"] <= TV_MAX
    out["rate_limit_ok"] = rate_ok
    out["no_sustained_oscillation_ok"] = osc_ok
    ok = ok and rate_ok and osc_ok
    # H2 float accumulator
    sa = read_rows(Path(arm_dir) / "SA_1.csv")
    lip = [float(x) for x in sa["SA_lipid"]]
    sf = lip[0]
    maxerr = 0.0
    mism = 0
    for i, r in enumerate(tr):
        d = cols["delta_sa_raw"][i]
        f = cols["f_total"][i]
        sf = sf + f * max(0.0, d) + min(0.0, d)
        maxerr = max(maxerr, abs(sf - cols["sa_lipid_float"][i]))
        if i + 1 < len(lip) and int(round(cols["sa_lipid_float"][i])) != int(lip[i + 1]):
            mism += 1
    raw_delta_mismatch = 0
    for i, r in enumerate(tr):
        if abs((cols["sa_lipid_raw"][i] - (cols["sa_lipid_raw"][i - 1] if i else lip[0])) - cols["delta_sa_raw"][i]) > 1e-9:
            raw_delta_mismatch += 1
    out["float_accumulator"] = {"recursion_max_abs_err": maxerr, "rounded_output_mismatch": mism,
                                "delta_raw_mismatch": raw_delta_mismatch, "sa_points": len(lip)}
    ok = ok and maxerr == 0.0 and mism == 0 and raw_delta_mismatch == 0 and len(lip) == N_TRACE + 1
    # H5 product
    if exp[3]:
        perr = max(abs(cols["f_total"][i] - cols["f_ctp"][i] * cols["f_ec"][i] * cols["f_pi"][i]) for i in range(len(tr)))
    else:
        perr = max(abs(cols["f_total"][i] - cols["f_ctp"][i] * cols["f_ec"][i]) for i in range(len(tr)))
    out["product_max_abs_err"] = perr
    ok = ok and perr <= PRODUCT_TOL
    if not exp[1]:
        ok = ok and all(v == 1.0 for v in cols["f_ctp"])
    if not exp[2]:
        ok = ok and all(v == 1.0 for v in cols["f_ec"])
    # H3 formula
    if exp[3]:
        kl, kh, m = cols["k_pi_low"][0], cols["k_pi_high"][0], cols["m_pi"][0]
        const_params = all(cols["k_pi_low"][i] == kl and cols["k_pi_high"][i] == kh and cols["m_pi"][i] == m for i in range(len(tr)))
        ferr = 0.0
        cerr = 0.0
        for i in range(len(tr)):
            p = cols["pi_mM_ma60"][i]
            lo = p / (kl + p)
            hi = kh ** m / (kh ** m + p ** m)
            ferr = max(ferr, abs(lo * hi - cols["f_pi_target"][i]))
            cerr = max(cerr, abs(lo - cols["f_pi_low"][i]), abs(hi - cols["f_pi_high"][i]))
        hist = []
        maerr = 0.0
        for i in range(len(tr)):
            hist.append(cols["pi_mM"][i])
            if len(hist) > 60:
                hist.pop(0)
            maerr = max(maerr, abs(sum(hist) / len(hist) - cols["pi_mM_ma60"][i]))
        rl = []
        prev = None
        for x in cols["f_pi_target"]:
            f = x if prev is None else min(max(x, prev - MAX_DF), prev + MAX_DF)
            f = min(1.0, max(0.0, f))
            rl.append(f)
            prev = f
        rlerr = max(abs(a - b) for a, b in zip(rl, cols["f_pi"]))
        out["pi_formula"] = {"k_pi_low": kl, "k_pi_high": kh, "m_pi": m, "params_constant": const_params,
                             "target_max_abs_err": ferr, "component_max_abs_err": cerr,
                             "ma60_max_abs_err": maerr, "rate_limited_max_abs_err": rlerr}
        ok = ok and const_params and ferr <= FORMULA_TOL and cerr <= FORMULA_TOL and maerr <= MA_TOL and rlerr <= FORMULA_TOL
        seg = slice(60, len(tr))
        out["f_pi_stats"] = {
            "f_pi_min": min(cols["f_pi"]), "f_pi_mean": sum(cols["f_pi"]) / len(tr),
            "f_pi_mean_t_ge_60": sum(cols["f_pi"][seg]) / len(cols["f_pi"][seg]),
            "f_pi_low_min": min(cols["f_pi_low"]),
            "f_pi_high_min_t_ge_60": min(cols["f_pi_high"][seg]),
            "f_pi_high_mean_t_ge_60": sum(cols["f_pi_high"][seg]) / len(cols["f_pi_high"][seg]),
            "pi_mM_min": min(cols["pi_mM"]), "pi_mM_max": max(cols["pi_mM"]),
        }
    # H6 clamp ledger
    if exp[4] == "pi_clamp":
        led = Path(arm_dir) / "run10_event_ledger.jsonl"
        n_apply = 0
        bad = 0
        if led.is_file():
            for line in led.read_text(encoding="utf-8").splitlines():
                try:
                    rec = json.loads(line)
                except ValueError:
                    bad += 1
                    continue
                if rec.get("kind") == "apply":
                    n_apply += 1
                    if (rec.get("post") or {}).get("M_pi_c") != rec.get("target_count"):
                        bad += 1
        out["pi_clamp_ledger"] = {"apply_records": n_apply, "bad_records": bad, "expected": N_TRACE}
        ok = ok and n_apply == N_TRACE and bad == 0
    out["metrics"] = sa_metrics(arm_dir)
    out["pass"] = bool(ok)
    return out


def pct(a, b):
    return None if b in (None, 0) else 100.0 * (a - b) / b


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run 10 Stage 3 pre-registered G3 verifier")
    ap.add_argument("--root", default=".")
    for arm in ARM_DEF:
        ap.add_argument("--" + arm.lower().replace("_", "-"), dest=arm, default=None)
    ap.add_argument("--ref-b0", default=None, help="Run 9-B0 dir (default <root>/runs/wcm_run9_suite/run9_B0_control_7200_20261219_195411)")
    ap.add_argument("--ref-b2", default=None, help="Run 9-B2 dir (default <root>/runs/wcm_run9_suite/run9_B2_pi_clamp_7200_20261220_034439)")
    ap.add_argument("--ref-b0-ec-ctp", default=None, help="Stage 2 reference for optional B0_ec_ctp")
    ap.add_argument("--ref-b2-ec-ctp", default=None, help="Stage 2 reference for optional B2_ec_ctp")
    ap.add_argument("--out", required=True)
    ns = ap.parse_args(argv)
    root = Path(ns.root)
    ref_b0 = Path(ns.ref_b0) if ns.ref_b0 else root / "runs/wcm_run9_suite/run9_B0_control_7200_20261219_195411"
    ref_b2 = Path(ns.ref_b2) if ns.ref_b2 else root / "runs/wcm_run9_suite/run9_B2_pi_clamp_7200_20261220_034439"
    arms = {a: Path(getattr(ns, a)) for a in ARM_DEF if getattr(ns, a)}
    rep = {"case_id": CASE_ID, "signer": SIGNER, "verified_at_taipei": now_taipei(),
           "verifier": "prep_ops/verify_run10_stage3_g3_r2.py", "status": "PRELIMINARY_AWAITING_INDEPENDENT_RECOMPUTATION",
           "thresholds": {"max_df": MAX_DF, "late_std_max": LATE_STD_MAX, "tv_max": TV_MAX, "formula_tol": FORMULA_TOL,
                          "ma_tol": MA_TOL, "product_tol": PRODUCT_TOL, "b0_high_side_min": B0_HIGH_SIDE_MIN,
                          "b2_high_side_mean_max": B2_HIGH_SIDE_MEAN_MAX},
           "arms": {a: str(p) for a, p in arms.items()}, "gates": {}}
    missing = [a for a in REQUIRED if a not in arms or not arms[a].is_dir()]
    if missing:
        rep["gates"]["inputs"] = {"pass": False, "missing_required_arms": missing}
        rep["g3_hard_gates_pass"] = False
        Path(ns.out).write_text(json.dumps(rep, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps({"g3_hard_gates_pass": False, "missing_required_arms": missing}))
        return 3
    G = rep["gates"]
    # H0
    ok0, c0 = byte_compare(ref_b0, arms["B0_off"])
    tr0 = read_trace(arms["B0_off"])
    id0 = check_identity("B0_off", arms["B0_off"])
    rows0 = None if tr0 is None else len(tr0)
    G["H0_gate0_B0_off_vs_Run9_B0"] = {"files": c0, "n_trace_rows": rows0, "identity": id0,
                                      "pass": bool(ok0 and rows0 == 0 and id0["pass"])}
    okb, cb = byte_compare(ref_b2, arms["B2_off"])
    trb = read_trace(arms["B2_off"])
    idb = check_identity("B2_off", arms["B2_off"])
    rowsb = None if trb is None else len(trb)
    G["H0b_B2_off_vs_Run9_B2"] = {"files": cb, "n_trace_rows": rowsb, "identity": idb,
                                  "pass": bool(okb and rowsb == 0 and idb["pass"])}
    for arm, ref in (("B0_ec_ctp", ns.ref_b0_ec_ctp), ("B2_ec_ctp", ns.ref_b2_ec_ctp)):
        if arm in arms:
            if not ref:
                G["H0c_%s_pi_off_vs_stage2" % arm] = {"pass": False, "error": "decomposition arm supplied without Stage 2 reference"}
            else:
                okc, cc = byte_compare(Path(ref), arms[arm])
                G["H0c_%s_pi_off_vs_stage2" % arm] = {"files": cc, "pass": bool(okc)}
    active = [a for a in arms if ARM_DEF[a][0] and any(ARM_DEF[a][1:4])]
    checks = {}
    for a in active:
        checks[a] = check_active(a, arms[a])
        checks[a]["identity"] = check_identity(a, arms[a])
        checks[a]["pass"] = bool(checks[a]["pass"] and checks[a]["identity"]["pass"])
    rep["active_arm_checks"] = checks
    G["H1_H2_H3_H5_H6_H7_active_arms"] = {"pass": all(c["pass"] for c in checks.values()),
                                         "per_arm": {a: c["pass"] for a, c in checks.items()}}
    # H4 bidirectional
    h4 = {}
    ok4 = True
    try:
        b0s = checks["B0_pi"]["f_pi_stats"]
        b2s = checks["B2_pi"]["f_pi_stats"]
        h4["B0_pi_low_side_active"] = b0s["f_pi_low_min"] < 1.0
        h4["B0_pi_high_side_inactive_t_ge_60"] = b0s["f_pi_high_min_t_ge_60"] >= B0_HIGH_SIDE_MIN
        h4["B2_pi_high_side_active"] = b2s["f_pi_high_mean_t_ge_60"] <= B2_HIGH_SIDE_MEAN_MAX
        h4["B2_pi_mean_f_pi_below_B0_pi"] = b2s["f_pi_mean_t_ge_60"] < b0s["f_pi_mean_t_ge_60"]
        h4["values"] = {"B0_pi": b0s, "B2_pi": b2s}
        ok4 = all(v for k, v in h4.items() if isinstance(v, bool))
    except (KeyError, TypeError) as exc:
        ok4 = False
        h4["error"] = "missing f_pi stats: %s" % exc
    h4["pass"] = bool(ok4)
    G["H4_f_pi_bidirectional_response"] = h4
    # report-only
    ro = {}
    try:
        m = {a: sa_metrics(arms[a]) for a in arms}
        ro["metrics"] = m
        ro["B0_pi_vs_B0_off_SA_lipid_7200_pct"] = pct(m["B0_pi"]["SA_lipid_7200"], m["B0_off"]["SA_lipid_7200"])
        ro["B2_pi_vs_B2_off_SA_lipid_7200_pct"] = pct(m["B2_pi"]["SA_lipid_7200"], m["B2_off"]["SA_lipid_7200"])
        ro["B0_3f_vs_B0_off_SA_lipid_7200_pct"] = pct(m["B0_3f"]["SA_lipid_7200"], m["B0_off"]["SA_lipid_7200"])
        ro["B2_3f_vs_B2_off_SA_lipid_7200_pct"] = pct(m["B2_3f"]["SA_lipid_7200"], m["B2_off"]["SA_lipid_7200"])
        ro["t_cap_shift_B2_pi_minus_B2_off"] = None if None in (m["B2_pi"]["t_cap"], m["B2_off"]["t_cap"]) else m["B2_pi"]["t_cap"] - m["B2_off"]["t_cap"]
        if "B0_ec_ctp" in m:
            ro["interaction_B0_3f_minus_additive"] = (m["B0_3f"]["SA_lipid_7200"] - m["B0_off"]["SA_lipid_7200"]) - (
                (m["B0_pi"]["SA_lipid_7200"] - m["B0_off"]["SA_lipid_7200"]) + (m["B0_ec_ctp"]["SA_lipid_7200"] - m["B0_off"]["SA_lipid_7200"]))
        ro["note"] = "Direction of the B2 response is reported as measured; design v2 final section 4.4 does not pre-judge it. Control drift has no numeric threshold in the design; reported only."
    except Exception as exc:
        ro["error"] = "%s: %s" % (type(exc).__name__, exc)
    rep["report_only"] = ro
    allpass = all(g.get("pass") for g in G.values())
    rep["g3_hard_gates_pass"] = bool(allpass)
    rep["gate_summary"] = {k: g.get("pass") for k, g in G.items()}
    Path(ns.out).write_text(json.dumps(rep, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    # Print the measured component errors; nonzero floating-point values are kept as computed.
    component_errors = {a: checks[a]["pi_formula"]["component_max_abs_err"]
                        for a in checks if "pi_formula" in checks[a]}
    print(json.dumps({"g3_hard_gates_pass": bool(allpass), "gate_summary": rep["gate_summary"],
                      "component_max_abs_err": component_errors}, sort_keys=True))
    return 0 if allpass else 2


if __name__ == "__main__":
    sys.exit(main())

