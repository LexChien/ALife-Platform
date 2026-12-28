#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline self-check for Run 10 Stage 2 (ATP / Energy Charge + CTP coupling).

Case ID: RUN10-STAGE2-20261221-01
Signer: GrokBot ALife (Andreeva)
Date: 2026-12-21 Asia/Taipei (+0800)

Runs strictly on Mac against archived Run 9 CSVs (read-only).
Writes JSON report to log/2026-12-21/run10_stage2_20261221/RUN10_stage2_selfcheck_20261221.json.

Revision 2026-12-22 Asia/Taipei (GrokBot ALife (Andreeva)): added Test 5
run_test5_loaded_communicate_proof_locusNum (locusNum proof false-failure fix); when the
environment variable RUN10_S2_SELFCHECK_OUT is set, the JSON report is written there instead,
so the 2026-12-21 report is not overwritten.
"""
from __future__ import print_function

import csv
import datetime
import glob
import hashlib
import importlib.util
import json
import math
import os
import sys
import types
from pathlib import Path

CASE_ID = "RUN10-STAGE2-20261221-01"
SIGNER = "GrokBot ALife (Andreeva)"
TAIPEI_TZ = datetime.timezone(datetime.timedelta(hours=8))

ROOT = Path(__file__).resolve().parent.parent
MOD_S2_PATH = ROOT / "third_party/wcm/full/prep_run10_stage2/communicate_run10_stage2.py"
MOD_S1_PATH = ROOT / "third_party/wcm/full/prep_run10_stage1/communicate_run10_stage1.py"
MOD_8C_PATH = ROOT / "third_party/wcm/full/prep_run8C/communicate_run8C.py"
OUT_JSON = ROOT / "log/2026-12-21/run10_stage2_20261221/RUN10_stage2_selfcheck_20261221.json"
if os.environ.get("RUN10_S2_SELFCHECK_OUT"):
    OUT_JSON = Path(os.environ["RUN10_S2_SELFCHECK_OUT"])

LIPID_KEYS = (
    "M_clpn_c", "M_chsterol_c", "M_sm_c", "M_pc_c", "M_pg_c",
    "M_galfur12dgr_c", "M_12dgr_c", "M_pa_c", "M_cdpdag_c",
)
METAB_KEYS = ("M_ctp_c", "M_atp_c", "M_adp_c", "M_amp_c")
ALL_WANTED = set(LIPID_KEYS) | set(METAB_KEYS)


def sha256_file(path):
    h = hashlib.sha256()
    with open(str(path), "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _install_stub_modules():
    """Minimal stubs for h5py, initiation, filesaving, etc., so communicate imports offline."""
    for name in ("h5py", "initiation", "filesaving", "scipy", "scipy.integrate"):
        if name not in sys.modules:
            sys.modules[name] = types.ModuleType(name)
    ic = sys.modules["initiation"]
    ic.getMPCounts = lambda props: (props["_mock_mp_count"], 0, 0, 0, 0)


def load_module(mod_name, path):
    _install_stub_modules()
    spec = importlib.util.spec_from_file_location(mod_name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_run9_arm(arm_name):
    hits = sorted(h for h in glob.glob(str(ROOT / ("runs/wcm_run9_suite/run9_%s_*" % arm_name))) if os.path.isdir(h))
    assert len(hits) == 1, "Expected 1 Run 9 dir for %s, found %r" % (arm_name, hits)
    arm_dir = Path(hits[0])
    counts = {}
    with open(str(arm_dir / "counts_1.csv"), encoding="utf-8") as fh:
        r = csv.reader(fh)
        next(r)
        for row in r:
            if row[0] in ALL_WANTED:
                counts[row[0]] = [int(float(x)) for x in row[1:]]
                if len(counts) == len(ALL_WANTED):
                    break
    sa = {}
    with open(str(arm_dir / "SA_1.csv"), encoding="utf-8") as fh:
        r = csv.reader(fh)
        next(r)
        for row in r:
            sa[row[0]] = [float(x) for x in row[1:]]
    n_pts = len(sa["SA_lipid"])
    assert n_pts == 7201, "%s: expected 7201 points, got %d" % (arm_name, n_pts)
    return {
        "arm": arm_name,
        "dir_rel": arm_dir.relative_to(ROOT).as_posix(),
        "counts": counts,
        "sa": sa,
        "n_pts": n_pts,
    }


def make_props(arm_data, switches):
    sa = arm_data["sa"]
    counts0 = {k: [v[0]] for k, v in arm_data["counts"].items()}
    props = {
        "counts": counts0,
        "SA": {
            "SA_lipid": [int(round(sa["SA_lipid"][0]))],
            "SA_ptn": [int(round(sa["SA_ptn"][0]))],
            "SA_nm2": [int(round(sa["SA_nm2"][0]))],
            "SA_m2": [float(sa["SA_m2"][0])],
        },
        "volume_L": [float(sa["volume_L"][0])],
        "division_started": [],
        "avg_MP_area": 1.0,
        "_mock_mp_count": int(round(sa["SA_ptn"][0])),
    }
    props.update(switches)
    return props


def replay_arm(mod, arm_data, switches):
    props = make_props(arm_data, switches)
    sa = arm_data["sa"]
    counts = arm_data["counts"]
    for t in range(1, arm_data["n_pts"]):
        for k in ALL_WANTED:
            props["counts"][k].append(counts[k][t])
        props["_mock_mp_count"] = int(round(sa["SA_ptn"][t]))
        mod.updateSA(props)
    return props


def stability_metrics(series):
    if len(series) < 2:
        return {"max_abs_df": 0.0, "sign_flips_gt_1e3": 0, "total_variation": 0.0, "late_std_6000_7200": 0.0}
    dfs = [series[i] - series[i - 1] for i in range(1, len(series))]
    max_abs_df = max(abs(d) for d in dfs)
    tv = sum(abs(d) for d in dfs)
    flips = 0
    last_sign = 0
    for d in dfs:
        if abs(d) > 1e-3:
            s = 1 if d > 0 else -1
            if last_sign != 0 and s != last_sign:
                flips += 1
            last_sign = s
    late = series[5999:] if len(series) >= 6000 else series
    mean_late = sum(late) / len(late)
    var_late = sum((x - mean_late) ** 2 for x in late) / len(late)
    return {
        "max_abs_df": round(max_abs_df, 8),
        "sign_flips_gt_1e3": flips,
        "total_variation": round(tv, 6),
        "late_std_6000_7200": round(math.sqrt(var_late), 6),
    }


def first_crossing_time(series, threshold):
    for t, val in enumerate(series):
        if val >= threshold:
            return t
    return None


def run_test1_zero_regression(mod_s2, mod_s1, arms_data):
    combos = [
        ("missing_keys", {}),
        ("all_false", {
            "enable_volume_metabolism_coupling": False,
            "coupling_use_ctp": False,
            "coupling_use_ec": False,
            "coupling_use_pi": False,
        }),
        ("master_false_subs_true", {
            "enable_volume_metabolism_coupling": False,
            "coupling_use_ctp": True,
            "coupling_use_ec": True,
            "coupling_use_pi": True,
        }),
        ("master_true_subs_false", {
            "enable_volume_metabolism_coupling": True,
            "coupling_use_ctp": False,
            "coupling_use_ec": False,
            "coupling_use_pi": False,
        }),
    ]
    results = {}
    all_ok = True
    for arm_name in ("A0", "A1", "B0", "B1"):
        ad = arms_data[arm_name]
        sa_ref = ad["sa"]
        arm_res = {}
        for cname, sw in combos:
            props = replay_arm(mod_s2, ad, sw)
            diffs = 0
            for t in range(ad["n_pts"]):
                if props["SA"]["SA_lipid"][t] != int(round(sa_ref["SA_lipid"][t])):
                    diffs += 1
                if props["SA"]["SA_ptn"][t] != int(round(sa_ref["SA_ptn"][t])):
                    diffs += 1
                if props["SA"]["SA_nm2"][t] != int(round(sa_ref["SA_nm2"][t])):
                    diffs += 1
                if abs(props["SA"]["SA_m2"][t] - sa_ref["SA_m2"][t]) > 1e-24:
                    diffs += 1
                if abs(props["volume_L"][t] - sa_ref["volume_L"][t]) > 1e-24:
                    diffs += 1
            trace_len = len(props.get("coupling_trace") or [])
            ok = (diffs == 0 and trace_len == 0)
            arm_res[cname] = {"diffs": diffs, "trace_len": trace_len, "pass": ok}
            all_ok = all_ok and ok
        results[arm_name] = arm_res

    s1_parity = {}
    sw_s1 = {"enable_volume_metabolism_coupling": True, "coupling_use_ctp": True, "coupling_use_ec": False, "coupling_use_pi": False}
    for arm_name in ("B0", "B3"):
        ad = arms_data[arm_name]
        p2 = replay_arm(mod_s2, ad, sw_s1)
        p1 = replay_arm(mod_s1, ad, {"enable_volume_metabolism_coupling": True, "coupling_use_ctp": True})
        diffs = 0
        for t in range(ad["n_pts"]):
            if p2["SA"]["SA_lipid"][t] != p1["SA"]["SA_lipid"][t]:
                diffs += 1
            if abs(p2["volume_L"][t] - p1["volume_L"][t]) > 1e-24:
                diffs += 1
        max_f_diff = max(
            abs(r2["f_ctp"] - r1["f_ctp"])
            for r2, r1 in zip(p2["coupling_trace"], p1["coupling_trace"])
        )
        ok = (diffs == 0 and max_f_diff == 0.0)
        s1_parity[arm_name] = {"diffs": diffs, "max_f_ctp_diff": max_f_diff, "pass": ok}
        all_ok = all_ok and ok

    pi_raised = False
    try:
        mod_s2.coupling_active_modes({
            "enable_volume_metabolism_coupling": True,
            "coupling_use_ctp": False,
            "coupling_use_ec": False,
            "coupling_use_pi": True,
        })
    except NotImplementedError:
        pi_raised = True
    all_ok = all_ok and pi_raised

    return {
        "pass": all_ok,
        "disabled_zero_regression": results,
        "stage1_ctp_only_parity": s1_parity,
        "stage3_pi_raises_not_implemented": pi_raised,
    }


def _expect_value_error(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return True
    return False


def run_test2_guardrails(mod_s2):
    nan = float("nan")
    pinf = float("inf")
    ninf = float("-inf")
    checks = {}

    checks["ctp_mM_nan_count"] = _expect_value_error(mod_s2.coupling_ctp_mM, nan, 3e-17)
    checks["ctp_mM_pinf_count"] = _expect_value_error(mod_s2.coupling_ctp_mM, pinf, 3e-17)
    checks["ctp_mM_ninf_count"] = _expect_value_error(mod_s2.coupling_ctp_mM, ninf, 3e-17)
    checks["ctp_mM_neg_count"] = _expect_value_error(mod_s2.coupling_ctp_mM, -1.0, 3e-17)
    checks["ctp_mM_zero_vol"] = _expect_value_error(mod_s2.coupling_ctp_mM, 1000.0, 0.0)
    checks["ctp_mM_neg_vol"] = _expect_value_error(mod_s2.coupling_ctp_mM, 1000.0, -1e-17)
    checks["ctp_mM_nan_vol"] = _expect_value_error(mod_s2.coupling_ctp_mM, 1000.0, nan)
    checks["ctp_mM_inf_vol"] = _expect_value_error(mod_s2.coupling_ctp_mM, 1000.0, pinf)

    checks["ec_raw_nan_atp"] = _expect_value_error(mod_s2.coupling_ec_raw, nan, 100, 10)
    checks["ec_raw_nan_adp"] = _expect_value_error(mod_s2.coupling_ec_raw, 100, nan, 10)
    checks["ec_raw_nan_amp"] = _expect_value_error(mod_s2.coupling_ec_raw, 100, 10, nan)
    checks["ec_raw_pinf_atp"] = _expect_value_error(mod_s2.coupling_ec_raw, pinf, 100, 10)
    checks["ec_raw_ninf_amp"] = _expect_value_error(mod_s2.coupling_ec_raw, 100, 10, ninf)
    checks["ec_raw_neg_atp"] = _expect_value_error(mod_s2.coupling_ec_raw, -1, 100, 10)
    checks["ec_raw_neg_adp"] = _expect_value_error(mod_s2.coupling_ec_raw, 100, -1, 10)
    checks["ec_raw_neg_amp"] = _expect_value_error(mod_s2.coupling_ec_raw, 100, 10, -1)
    checks["ec_raw_zero_pool"] = _expect_value_error(mod_s2.coupling_ec_raw, 0, 0, 0)

    checks["f_ctp_nan"] = _expect_value_error(mod_s2.coupling_f_ctp_target, nan)
    checks["f_ctp_pinf"] = _expect_value_error(mod_s2.coupling_f_ctp_target, pinf)
    checks["f_ctp_neg"] = _expect_value_error(mod_s2.coupling_f_ctp_target, -0.01)
    checks["f_ec_nan"] = _expect_value_error(mod_s2.coupling_f_ec_target, nan)
    checks["f_ec_pinf"] = _expect_value_error(mod_s2.coupling_f_ec_target, pinf)
    checks["f_ec_ninf"] = _expect_value_error(mod_s2.coupling_f_ec_target, ninf)
    checks["f_ec_neg"] = _expect_value_error(mod_s2.coupling_f_ec_target, -0.01)
    checks["f_ec_gt1"] = _expect_value_error(mod_s2.coupling_f_ec_target, 1.05)

    checks["rate_limit_nan"] = _expect_value_error(mod_s2.coupling_rate_limit, nan, 0.8)
    checks["step_float_nan"] = _expect_value_error(mod_s2.coupling_step_float, 100.0, nan, 0.5)
    checks["round_output_nan"] = _expect_value_error(mod_s2.coupling_round_output, nan)

    ec_val = mod_s2.coupling_ec_raw(800, 200, 0)
    checks["ec_analytical_0p9"] = abs(ec_val - 0.9) < 1e-15
    checks["f_ec_at_ref_is_1"] = abs(mod_s2.coupling_f_ec_target(mod_s2.COUPLING_EC_REF) - 1.0) < 1e-15
    checks["f_ec_above_ref_is_1"] = abs(mod_s2.coupling_f_ec_target(0.95) - 1.0) < 1e-15
    checks["f_ec_at_zero_is_0"] = abs(mod_s2.coupling_f_ec_target(0.0) - 0.0) < 1e-15
    k = mod_s2.COUPLING_K_EC
    n = mod_s2.COUPLING_N_EC
    ref = mod_s2.COUPLING_EC_REF
    expected_at_k = 0.5 / ((ref ** n) / (k ** n + ref ** n))
    checks["f_ec_at_K_analytical"] = abs(mod_s2.coupling_f_ec_target(k) - expected_at_k) < 1e-15

    sf = 100.0
    for _ in range(10):
        sf = mod_s2.coupling_step_float(sf, 1.0, 0.4)
    checks["float_accum_subint"] = abs(sf - 104.0) < 1e-12
    sf_neg = mod_s2.coupling_step_float(104.0, -5.0, 0.4)
    checks["float_accum_neg_ungated"] = abs(sf_neg - 99.0) < 1e-12

    checks["rate_limit_down"] = abs(mod_s2.coupling_rate_limit(0.5, 0.8) - 0.78) < 1e-15
    checks["rate_limit_up"] = abs(mod_s2.coupling_rate_limit(0.95, 0.8) - 0.82) < 1e-15

    return {"pass": all(checks.values()), "n_checks": len(checks), "checks": checks}


def run_test3_open_loop(mod_s2, arms_data):
    def summarize_replay(arm_name, use_ctp, use_ec):
        ad = arms_data[arm_name]
        sa_ref = ad["sa"]
        sw = {
            "enable_volume_metabolism_coupling": True,
            "coupling_use_ctp": use_ctp,
            "coupling_use_ec": use_ec,
            "coupling_use_pi": False,
        }
        props = replay_arm(mod_s2, ad, sw)
        tr = props["coupling_trace"]
        f_ec_s = [r["f_ec"] for r in tr]
        f_ctp_s = [r["f_ctp"] for r in tr]
        f_tot_s = [r["f_total"] for r in tr]
        ec_ma_s = [r["ec_ma60"] for r in tr]

        max_round_err = max(
            abs(props["SA"]["SA_lipid"][i + 1] - int(round(tr[i]["sa_lipid_float"])))
            for i in range(len(tr))
        )

        sa_lip_ref_end = sa_ref["SA_lipid"][-1]
        sa_lip_on_end = props["SA"]["SA_lipid"][-1]
        sa_lip_pct = (sa_lip_on_end - sa_lip_ref_end) / sa_lip_ref_end * 100.0

        v0 = sa_ref["volume_L"][0]
        sa0 = sa_ref["SA_nm2"][0]
        vol_cap_thresh = (4.0 / 3.0) * math.pi * (2.52e-7 ** 3) * 1000.0 - 1e-22

        t_15v_ref = first_crossing_time(sa_ref["volume_L"], 1.5 * v0)
        t_15v_on = first_crossing_time(props["volume_L"], 1.5 * v0)
        t_cap_ref = first_crossing_time(sa_ref["volume_L"], vol_cap_thresh)
        t_cap_on = first_crossing_time(props["volume_L"], vol_cap_thresh)
        t_2sa_ref = first_crossing_time(sa_ref["SA_nm2"], 2.0 * sa0)
        t_2sa_on = first_crossing_time(props["SA"]["SA_nm2"], 2.0 * sa0)

        return {
            "arm": arm_name,
            "mode": "EC+CTP" if (use_ctp and use_ec) else ("EC_only" if use_ec else "CTP_only"),
            "n_trace_rows": len(tr),
            "max_round_err": max_round_err,
            "ec_ma60_min": round(min(ec_ma_s), 6),
            "f_ec_min": round(min(f_ec_s), 6),
            "f_ec_mean": round(sum(f_ec_s) / len(f_ec_s), 6),
            "f_ec_post3840_min": round(min(f_ec_s[3839:4200]), 6),
            "f_ctp_min": round(min(f_ctp_s), 6),
            "f_total_min": round(min(f_tot_s), 6),
            "f_total_mean": round(sum(f_tot_s) / len(f_tot_s), 6),
            "stability_f_ec": stability_metrics(f_ec_s),
            "stability_f_total": stability_metrics(f_tot_s),
            "sa_lipid_7200_ref": int(round(sa_lip_ref_end)),
            "sa_lipid_7200_on": int(round(sa_lip_on_end)),
            "sa_lipid_7200_pct": round(sa_lip_pct, 4),
            "t_1p5V0_ref": t_15v_ref,
            "t_1p5V0_on": t_15v_on,
            "dt_1p5V0_s": (t_15v_on - t_15v_ref) if (t_15v_on is not None and t_15v_ref is not None) else None,
            "t_cap_ref": t_cap_ref,
            "t_cap_on": t_cap_on,
            "dt_cap_s": (t_cap_on - t_cap_ref) if (t_cap_on is not None and t_cap_ref is not None) else None,
            "t_2xSA_ref": t_2sa_ref,
            "t_2xSA_on": t_2sa_on,
            "dt_2xSA_s": (t_2sa_on - t_2sa_ref) if (t_2sa_on is not None and t_2sa_ref is not None) else None,
        }

    ec_only = {k: summarize_replay(k, False, True) for k in ("A0", "A1", "B0", "B1", "B3")}
    ec_ctp = {k: summarize_replay(k, True, True) for k in ("B0", "B3")}
    ok = all(r["max_round_err"] == 0 and r["n_trace_rows"] == 7200 for r in list(ec_only.values()) + list(ec_ctp.values()))
    return {"pass": ok, "ec_only": ec_only, "ec_plus_ctp": ec_ctp}


def run_test4_real_kinetic_params_ctps2():
    """B1 regression test (2026-12-21 Asia/Taipei, GrokBot ALife (Andreeva)): run the Stage 2 runner's
    scale_nucleotide_frame / _PdShim against the REAL kinetic_params.xlsx (read-only) archived from
    Run 10 Stage 1 B3_on. Expects exactly the two CTPS2 Value cells (rows 266, 267) scaled x0.615."""
    import copy
    import pandas as pd

    runner = load_module("run10_stage2_runner", ROOT / "prep_ops/run10_stage2_runner.py")
    xlsx = ROOT / "runs/wcm_run10_stage1/run10_S1_B3_on_7200_20261221_030919/_cwd/input_data/kinetic_params.xlsx"
    expected_sha = "b6da236c070b2fb6a1fffdb63a446b387627c2bb60d2d2e49c0f1d759f6e2821"
    sha_before = sha256_file(xlsx)
    checks = {}
    checks["xlsx_sha256_matches_stage1_record"] = (sha_before == expected_sha)
    df = pd.read_excel(str(xlsx), sheet_name="Nucleotide")
    checks["columns_match_real_sheet"] = list(df.columns) == [
        "Reaction Name", "Subsystem", "Parameter Type", "Related Species", "Value", "Units"]
    orig = df.copy(deep=True)
    new, rec = runner.scale_nucleotide_frame(df.copy(deep=True), runner.CTPS2_SCALE)
    changed = []
    for col in orig.columns:
        for r, (x, y) in enumerate(zip(orig[col].tolist(), new[col].tolist())):
            if not ((x == y) or (x != x and y != y)):
                changed.append([int(orig.index[r]), str(col)])
    checks["exactly_two_cells_changed"] = sorted(changed) == [[266, "Value"], [267, "Value"]]
    checks["shape_unchanged"] = orig.shape == new.shape
    checks["index_unchanged"] = list(orig.index) == list(new.index)
    sub_pre, sub_post = orig.at[266, "Value"], new.at[266, "Value"]
    prd_pre, prd_post = orig.at[267, "Value"], new.at[267, "Value"]
    checks["row266_is_ctps2_substrate"] = (orig.at[266, "Reaction Name"] == "CTPS2"
                                          and orig.at[266, "Parameter Type"] == "Substrate Catalytic Rate Constant")
    checks["row267_is_ctps2_product"] = (orig.at[267, "Reaction Name"] == "CTPS2"
                                        and orig.at[267, "Parameter Type"] == "Product Catalytic Rate Constant")
    checks["row266_values_2.2_to_1.353"] = (float(sub_pre) == 2.2 and abs(float(sub_post) - 1.353) < 1e-12)
    checks["row267_values_product"] = (abs(float(prd_pre) - 0.027698870056497) < 1e-15
                                      and abs(float(prd_post) - 0.017034805084745655) < 1e-15)
    checks["row266_ratio_0.615"] = abs(float(sub_post) / float(sub_pre) - 0.615) < 1e-12
    checks["row267_ratio_0.615"] = abs(float(prd_post) / float(prd_pre) - 0.615) < 1e-12
    checks["record_only_expected_two_cells_changed"] = rec.get("only_expected_two_cells_changed") is True
    checks["record_rows_266_267"] = rec.get("rows") == {
        "Substrate Catalytic Rate Constant": 266, "Product Catalytic Rate Constant": 267}
    checks["input_frame_not_mutated"] = orig.equals(df)
    # _PdShim path: real pandas read_excel of the real file through the shim, as rxns_ODE would.
    applied = []
    shim = runner._PdShim(pd, lambda rec_, path_, n_: applied.append((rec_, n_)), runner.CTPS2_SCALE)
    shim_df = shim.read_excel(str(xlsx), sheet_name="Nucleotide")
    checks["pdshim_same_result_as_scale"] = shim_df.equals(new)
    checks["pdshim_first_call_recorded"] = len(applied) == 1 and applied[0][1] == 1
    sha_after = sha256_file(xlsx)
    checks["xlsx_on_disk_untouched"] = (sha_after == sha_before)
    return {
        "pass": all(checks.values()),
        "n_checks": len(checks),
        "n_pass": sum(1 for v in checks.values() if v),
        "checks": checks,
        "xlsx": str(xlsx.relative_to(ROOT)),
        "xlsx_sha256_before": sha_before,
        "xlsx_sha256_after": sha_after,
        "changed_cells": sorted(changed),
        "row266": {"pre": repr(sub_pre), "post": repr(sub_post), "ratio": float(sub_post) / float(sub_pre)},
        "row267": {"pre": repr(prd_pre), "post": repr(prd_post), "ratio": float(prd_post) / float(prd_pre)},
        "runner_record": rec,
    }


def run_test5_loaded_communicate_proof_locusNum():
    """locusNum proof regression test (2026-12-22 Asia/Taipei, GrokBot ALife (Andreeva)).

    The 2026-12-21 Stage 2 launch stopped after B0_off with rc=4 because the runner's loaded
    communicate proof expected "locusNum = locusTag.split('_')[-1]" while the real
    communicate_run10_stage2.py (like Stage 1 / 8C) uses split('_')[1].
    This test executes the REAL runner function _load_communicate_run10_s2 against the REAL
    communicate_run10_stage2.py (read-only) in a temporary directory, with lightweight stub
    hook_CMEODE / WCM_CMEODE_Hook modules whose `communicate` attribute points at the loaded
    module, then evaluates the parent-side proof_ok predicate exactly as written in the runner
    source (extracted via ast). It also checks the pre-fix runner backup fails the same check."""
    import ast
    import tempfile

    runner_path = ROOT / "prep_ops/run10_stage2_runner.py"
    prefix_runner_path = ROOT / "oldBackup/run10_stage2_pre_locusNum_fix_20261222/prep_ops/run10_stage2_runner.py"
    s1_runner_path = ROOT / "prep_ops/run10_stage1_runner.py"
    expected_mod_sha = "f5844e482d3a9ecdc7cbb4f012e58c04da0c4c320679e73c0f5d8c1a375a2e0b"
    fix_1 = "locusNum = locusTag.split('_')[1]"
    fix_m1 = "locusNum = locusTag.split('_')[-1]"
    checks = {}
    detail = {}

    def proof_ok_expr(path):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                    and node.targets[0].id == "proof_ok" and isinstance(node.value, ast.BoolOp):
                if any(isinstance(n, ast.Constant) and n.value == "has_locusNum_fix" for n in ast.walk(node.value)):
                    found.append(node.value)
        return found

    def literal_in_proof_dict(path):
        lits = []
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Dict):
                for k, v in zip(node.keys, node.values):
                    if isinstance(k, ast.Constant) and k.value == "has_locusNum_fix" and isinstance(v, ast.Compare) \
                            and isinstance(v.left, ast.Constant):
                        lits.append(v.left.value)
        return lits

    def run_loader(runner_mod, arm_id, tmp_root):
        saved = {n: sys.modules.get(n) for n in ("hook_CMEODE", "WCM_CMEODE_Hook", "communicate")}
        saved_path = list(sys.path)
        try:
            class _HookStub(types.ModuleType):
                # Real hooks bind `communicate` at import time; mirror that lazily.
                def __getattr__(self, name):
                    if name == "communicate" and "communicate" in sys.modules:
                        return sys.modules["communicate"]
                    raise AttributeError(name)
            for n in ("hook_CMEODE", "WCM_CMEODE_Hook"):
                sys.modules[n] = _HookStub(n)
            sys.modules.pop("communicate", None)
            arm_dir = Path(tempfile.mkdtemp(prefix="arm_%s_" % arm_id, dir=tmp_root))
            audit = {"sanitized_path": "offline_selfcheck", "lm25_bin_in_path": False,
                     "which_gcc": None, "which_gxx": None}
            mod = runner_mod._load_communicate_run10_s2(arm_id, arm_dir, audit)
            proof = json.loads((arm_dir / "loaded_communicate_proof.json").read_text(encoding="utf-8"))
            return proof
        finally:
            sys.path[:] = saved_path
            for n, m in saved.items():
                if m is None:
                    sys.modules.pop(n, None)
                else:
                    sys.modules[n] = m

    def eval_proof_ok(expr_nodes, proof, runner_mod, arm_id):
        a = runner_mod.ARMS[arm_id]
        env = {"p": proof, "COMM10S2_SHA": runner_mod.COMM10S2_SHA, "arm_id": arm_id, "a": a, "bool": bool}
        return [bool(eval(compile(ast.Expression(body=e), "<proof_ok>", "eval"), env)) for e in expr_nodes]

    mod_sha = sha256_file(MOD_S2_PATH)
    checks["real_module_sha256_matches_f5844e48"] = (mod_sha == expected_mod_sha)
    mod_src = MOD_S2_PATH.read_text(encoding="utf-8")
    checks["real_module_contains_split_1"] = fix_1 in mod_src
    checks["real_module_lacks_split_minus1"] = fix_m1 not in mod_src
    checks["runner_proof_literal_is_split_1"] = literal_in_proof_dict(runner_path) == [fix_1]
    checks["stage1_runner_uses_split_1"] = ('"%s" in fh.read()' % fix_1) in s1_runner_path.read_text(encoding="utf-8")
    checks["prefix_backup_runner_literal_was_split_minus1"] = literal_in_proof_dict(prefix_runner_path) == [fix_m1]

    exprs = proof_ok_expr(runner_path)
    checks["runner_proof_ok_predicate_found_once"] = len(exprs) == 1
    prefix_exprs = proof_ok_expr(prefix_runner_path)

    # The runner resolves ROOT from RUN10_S2_ROOT / ALIFE_BOARD_ROOT at import (board default
    # otherwise); pin it to this Mac checkout for the duration of the import only.
    saved_env = {k: os.environ.get(k) for k in ("RUN10_S2_ROOT",)}
    os.environ["RUN10_S2_ROOT"] = str(ROOT)
    try:
        runner = load_module("run10_stage2_runner_t5", runner_path)
        prefix_runner = load_module("run10_stage2_runner_prefix_t5", prefix_runner_path)
    finally:
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    checks["runner_root_resolves_to_mac_checkout"] = Path(runner.ROOT).resolve() == ROOT.resolve()
    checks["runner_comm10s2_sha_constant_matches"] = runner.COMM10S2_SHA == expected_mod_sha

    per_arm = {}
    with tempfile.TemporaryDirectory(prefix="run10_s2_t5_") as tmp_root:
        for arm_id in sorted(runner.ARMS):
            proof = run_loader(runner, arm_id, tmp_root)
            oks = eval_proof_ok(exprs, proof, runner, arm_id)
            per_arm[arm_id] = {
                "has_locusNum_fix": proof.get("has_locusNum_fix"),
                "sha256_match": proof.get("sha256_match"),
                "sha256": proof.get("sha256"),
                "proof_ok": oks[0] if oks else None,
            }
            checks["%s_has_locusNum_fix_true" % arm_id] = proof.get("has_locusNum_fix") is True
            checks["%s_proof_ok_true" % arm_id] = bool(oks) and oks[0] is True
        # Negative control: the pre-fix runner on the same real module must give False (reproduces rc=4 cause).
        old_proof = run_loader(prefix_runner, "B0_off", tmp_root)
        old_ok = eval_proof_ok(prefix_exprs, old_proof, prefix_runner, "B0_off")
        detail["prefix_B0_off"] = {"has_locusNum_fix": old_proof.get("has_locusNum_fix"),
                                  "proof_ok": old_ok[0] if old_ok else None}
        checks["prefix_runner_B0_off_has_locusNum_fix_false"] = old_proof.get("has_locusNum_fix") is False
        checks["prefix_runner_B0_off_proof_ok_false"] = bool(old_ok) and old_ok[0] is False
    checks["real_module_untouched_after_test"] = sha256_file(MOD_S2_PATH) == mod_sha
    detail["per_arm"] = per_arm
    detail["proof_ok_predicate_source"] = [ast.unparse(e) if hasattr(ast, "unparse") else None for e in exprs]
    return {
        "pass": all(checks.values()),
        "n_checks": len(checks),
        "n_pass": sum(1 for v in checks.values() if v),
        "checks": checks,
        "detail": detail,
        "runner_sha256": sha256_file(runner_path),
        "prefix_runner_sha256": sha256_file(prefix_runner_path),
        "module_sha256": mod_sha,
    }


def main():
    mod_s2 = load_module("communicate_run10_stage2", MOD_S2_PATH)
    mod_s1 = load_module("communicate_run10_stage1", MOD_S1_PATH)
    arms_data = {k: load_run9_arm(k) for k in ("A0", "A1", "B0", "B1", "B3")}

    t1 = run_test1_zero_regression(mod_s2, mod_s1, arms_data)
    t2 = run_test2_guardrails(mod_s2)
    t3 = run_test3_open_loop(mod_s2, arms_data)
    t4 = run_test4_real_kinetic_params_ctps2()
    t5 = run_test5_loaded_communicate_proof_locusNum()

    overall = bool(t1["pass"] and t2["pass"] and t3["pass"] and t4["pass"] and t5["pass"])
    report = {
        "case_id": CASE_ID,
        "signer": SIGNER,
        "generated_at_taipei": datetime.datetime.now(TAIPEI_TZ).strftime("%Y-%m-%d %H:%M:%S Asia/Taipei"),
        "overall_status": "ALL_PASS" if overall else "FAIL",
        "constants": {
            "COUPLING_K_CTP_MM": mod_s2.COUPLING_K_CTP_MM,
            "COUPLING_C_REF_MM": mod_s2.COUPLING_C_REF_MM,
            "COUPLING_K_EC": mod_s2.COUPLING_K_EC,
            "COUPLING_N_EC": mod_s2.COUPLING_N_EC,
            "COUPLING_EC_REF": mod_s2.COUPLING_EC_REF,
            "COUPLING_MA_WINDOW_S": mod_s2.COUPLING_MA_WINDOW_S,
            "COUPLING_MAX_DF_PER_STEP": mod_s2.COUPLING_MAX_DF_PER_STEP,
        },
        "module_hashes": {
            "communicate_run8C.py": sha256_file(MOD_8C_PATH),
            "communicate_run10_stage1.py": sha256_file(MOD_S1_PATH),
            "communicate_run10_stage2.py": sha256_file(MOD_S2_PATH),
        },
        "test1_zero_regression": t1,
        "test2_guardrails": t2,
        "test3_open_loop_replay": t3,
        "test4_real_kinetic_params_ctps2": t4,
        "test5_loaded_communicate_proof_locusNum": t5,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("OVERALL=%s | T1=%s | T2=%s (%d checks) | T3=%s | T4=%s (%d/%d checks) | T5=%s (%d/%d checks)" % (
        report["overall_status"], t1["pass"], t2["pass"], t2["n_checks"], t3["pass"], t4["pass"], t4["n_pass"], t4["n_checks"],
        t5["pass"], t5["n_pass"], t5["n_checks"]))
    print("  selfcheck JSON: %s" % OUT_JSON.relative_to(ROOT))
    for k, r in t3["ec_only"].items():
        print("  EC_only %s: min_f_ec=%.4f mean=%.4f dSA_lipid=%+.2f%% dt_1.5V0=%ss dt_cap=%ss dt_2xSA=%ss TV=%.3f flips=%d" % (
            k, r["f_ec_min"], r["f_ec_mean"], r["sa_lipid_7200_pct"], r["dt_1p5V0_s"], r["dt_cap_s"], r["dt_2xSA_s"],
            r["stability_f_ec"]["total_variation"], r["stability_f_ec"]["sign_flips_gt_1e3"]))
    for k, r in t3["ec_plus_ctp"].items():
        print("  EC+CTP  %s: min_f_tot=%.4f mean=%.4f dSA_lipid=%+.2f%% dt_1.5V0=%ss dt_cap=%ss dt_2xSA=%ss TV=%.3f" % (
            k, r["f_total_min"], r["f_total_mean"], r["sa_lipid_7200_pct"], r["dt_1p5V0_s"], r["dt_cap_s"], r["dt_2xSA_s"],
            r["stability_f_total"]["total_variation"]))
    sys.exit(0 if overall else 1)


if __name__ == "__main__":
    main()
