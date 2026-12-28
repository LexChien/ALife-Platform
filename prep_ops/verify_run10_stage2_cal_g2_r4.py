#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run 10 Stage 2 Option B (EC gating calibration) G2-cal verification (r4).

Signer: GrokBot ALife (Andreeva)
Written: 2026-12-26 Asia/Taipei
Case: RUN10-STAGE2-CAL-RESEED-20261226-01

Add-only r4 of prep_ops/verify_run10_stage2_cal_g2_r3.py
(SHA-256 21bd40f060cbaca19a6246ca8a5352ca363b94369844f7b82695b358f7fd359f).
r3 retired untouched under oldBackup/verify_run10_stage2_cal_g2_r3_pre_b1_caltag_fix_20261226/.

Change vs r3 (B1_ec selection, adjudicated by GrokBot 李雅英 2026-12-26):
r3 already fixed A0 selection. r4 applies the same cal_tag-based selection to the
B1_ec ATP-response arm (previously find_latest_arm / mtime), so params is verified
against the B1_ec arm actually run at the operating K (not the stale B-2 K=0.52 arm).
B1_ec uses --b1-dir when given, else the B1_ec arm whose coupling_trace_meta.json
cal_tag equals --cal-tag; no match -> B1_ec reported missing (no mtime fallback).
All thresholds, per-arm metrics and every other arm's selection are unchanged from r3.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path

NA = 6.022e23
EC_REF_FIXED = 0.75
MA_WINDOW = 60
MAX_DF = 0.02
TV_MAX = 5.0
LATE_STD_MAX = 0.05
SA_LIPID_PCT_MAX = 2.0
PRODUCT_TOL = 1e-12
RADIUS_2V = 2.52e-7
SA_CAP_NM2 = 4.0 * math.pi * ((RADIUS_2V * 1e9) ** 2)

CASE_ID = "RUN10-STAGE2-CAL-RESEED-20261226-01"
SIGNER = "GrokBot ALife (Andreeva)"

RUN10_CAL = Path("runs/wcm_run10_stage2_cal")
RUN10_S2 = Path("runs/wcm_run10_stage2")
RUN10_S1 = Path("runs/wcm_run10_stage1")
RUN9 = Path("runs/wcm_run9_suite")
OUT_DIR = Path("log/2026-12-24/run10_stage2_cal_prep")

# Fixed Stage 2 B0_off reference for screening (and Gate 0 peer).
S2_B0_OFF = RUN10_S2 / "run10_S2_B0_off_7200_20261222_125427"
RUN9_B0 = RUN9 / "run9_B0_control_7200_20261219_195411"
RUN9_A0 = RUN9 / "run9_A0_control_7200_20261220_131135"
RUN9_B3 = RUN9 / "run9_B3_ctps2_kcat_7200_20261220_074423"
S1_B3_ON = RUN10_S1 / "run10_S1_B3_on_7200_20261221_030919"

GATE0_FILES = ("counts_1.csv", "SA_1.csv", "Flux_1.csv")
CANDIDATES = {
    "C1_B0_ec": {"k_ec": 0.52, "n_ec": 6.0, "prefix": "run10_S2cal_C1_B0_ec_7200"},
    "C2_B0_ec": {"k_ec": 0.50, "n_ec": 6.0, "prefix": "run10_S2cal_C2_B0_ec_7200"},
    "C3_B0_ec": {"k_ec": 0.55, "n_ec": 6.0, "prefix": "run10_S2cal_C3_B0_ec_7200"},
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            c = f.read(1024 * 1024)
            if not c:
                break
            h.update(c)
    return h.hexdigest()


def find_latest_arm(prefix: str, base: Path = RUN10_CAL) -> Path | None:
    if not base.is_dir():
        return None
    hits = sorted(
        [p for p in base.iterdir() if p.is_dir() and p.name.startswith(prefix + "_")],
        key=lambda p: p.name,
    )
    return hits[-1] if hits else None


def _arm_cal_tag(arm_dir: Path):
    meta = arm_dir / "coupling_trace_meta.json"
    if meta.is_file():
        try:
            return json.loads(meta.read_text()).get("cal_tag")
        except Exception:
            return None
    return None


def find_arm_by_cal_tag(prefix: str, cal_tag: str, base: Path = RUN10_CAL) -> Path | None:
    if not base.is_dir() or not cal_tag:
        return None
    hits = sorted(
        [p for p in base.iterdir()
         if p.is_dir() and p.name.startswith(prefix + "_") and _arm_cal_tag(p) == cal_tag],
        key=lambda p: p.name,
    )
    return hits[-1] if hits else None


def resolve_a0_arm(prefix: str, cal_tag, a0_dir):
    """r3 fix: never pick the A0 control arm by mtime (that chose A4/K0.50 over the
    A1/K0.44 winner in the reseed). Prefer an explicit dir, then a cal_tag match."""
    if a0_dir:
        p = Path(a0_dir)
        if not p.is_dir():
            p = RUN10_CAL / a0_dir
        return (p if p.is_dir() else None, "a0_dir_explicit", "explicit --a0-dir=%s" % a0_dir)
    if cal_tag:
        p = find_arm_by_cal_tag(prefix, cal_tag)
        if p is not None:
            return (p, "cal_tag_match", "matched coupling_trace_meta cal_tag==%s" % cal_tag)
        return (None, "cal_tag_no_match",
                "no A0 arm with cal_tag==%s; refusing mtime fallback" % cal_tag)
    p = find_latest_arm(prefix)
    return (p, "mtime_fallback_no_cal_tag",
            "no cal_tag/a0_dir given; fell back to latest mtime (NOT recommended)")


def resolve_tagged_arm(prefix: str, cal_tag, arm_dir):
    """r4: generic cal_tag-based arm selector (used for B1_ec), mirroring the A0 fix.
    Never falls back to mtime when a cal_tag is given."""
    if arm_dir:
        p = Path(arm_dir)
        if not p.is_dir():
            p = RUN10_CAL / arm_dir
        return (p if p.is_dir() else None, "dir_explicit", "explicit dir=%s" % arm_dir)
    if cal_tag:
        p = find_arm_by_cal_tag(prefix, cal_tag)
        if p is not None:
            return (p, "cal_tag_match", "matched coupling_trace_meta cal_tag==%s" % cal_tag)
        return (None, "cal_tag_no_match",
                "no arm for %s with cal_tag==%s; refusing mtime fallback" % (prefix, cal_tag))
    p = find_latest_arm(prefix)
    return (p, "mtime_fallback_no_cal_tag",
            "no cal_tag/dir given; fell back to latest mtime (NOT recommended)")


def load_sa(arm_dir: Path):
    rows = {}
    with (arm_dir / "SA_1.csv").open(newline="") as f:
        for row in csv.reader(f):
            if row:
                rows[row[0]] = [float(x) for x in row[1:]]
    return rows


def load_trace(arm_dir: Path):
    path = arm_dir / "coupling_trace.csv"
    if not path.is_file():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def _f(v):
    if v is None or v == "":
        return None
    # runner writes floats via repr occasionally
    s = str(v).strip()
    if s.startswith("'") or s.startswith('"'):
        s = s[1:-1]
    return float(s)


def stability_from_series(series):
    if not series:
        return {"max_abs_df": None, "total_variation": None, "late_std_6000_7200": None, "n": 0}
    if len(series) < 2:
        return {"max_abs_df": 0.0, "total_variation": 0.0, "late_std_6000_7200": 0.0, "n": len(series)}
    dfs = [series[i] - series[i - 1] for i in range(1, len(series))]
    max_abs_df = max(abs(d) for d in dfs)
    tv = sum(abs(d) for d in dfs)
    late = series[5999:] if len(series) >= 6000 else series
    mean_late = sum(late) / len(late)
    var_late = sum((x - mean_late) ** 2 for x in late) / len(late)
    return {
        "max_abs_df": max_abs_df,
        "total_variation": tv,
        "late_std_6000_7200": math.sqrt(var_late),
        "n": len(series),
    }


def first_ge(arr, thr):
    for i, v in enumerate(arr):
        if v >= thr:
            return i
    return None


def arm_metrics(arm_dir: Path):
    sa = load_sa(arm_dir)
    lipid = sa["SA_lipid"]
    nm2 = sa["SA_nm2"]
    ptn = sa["SA_ptn"]
    vol = sa["volume_L"]
    v0 = vol[0]
    t_1p5 = first_ge(vol, 1.5 * v0)
    t_cap = first_ge(nm2, SA_CAP_NM2)
    t_2x = first_ge(lipid, 2.0 * lipid[0])
    trace = load_trace(arm_dir)
    f_total = [_f(r.get("f_total")) for r in trace]
    f_ec = [_f(r.get("f_ec")) for r in trace]
    f_ctp = [_f(r.get("f_ctp")) for r in trace]
    f_total = [x for x in f_total if x is not None]
    f_ec = [x for x in f_ec if x is not None]
    f_ctp = [x for x in f_ctp if x is not None]
    product_err = 0.0
    for i in range(min(len(f_total), len(f_ec), len(f_ctp))):
        product_err = max(product_err, abs(f_total[i] - f_ec[i] * f_ctp[i]))
    stab = stability_from_series(f_total)
    # NaN/Inf scan on key CSVs
    non_finite = 0
    for name in ("counts_1.csv", "SA_1.csv", "Flux_1.csv"):
        p = arm_dir / name
        if not p.is_file():
            continue
        with p.open(newline="") as f:
            for row in csv.reader(f):
                for cell in row[1:]:
                    try:
                        v = float(cell)
                    except ValueError:
                        continue
                    if not math.isfinite(v):
                        non_finite += 1
    # CTP pool at end
    ctp_end = None
    counts_path = arm_dir / "counts_1.csv"
    if counts_path.is_file():
        with counts_path.open(newline="") as f:
            r = csv.reader(f)
            next(r, None)
            for row in r:
                if row and row[0] == "M_ctp_c":
                    ctp_end = float(row[-1])
                    break
    return {
        "arm_dir": str(arm_dir).replace("\\", "/"),
        "SA_lipid_7200": lipid[-1] if lipid else None,
        "SA_nm2_7200": nm2[-1] if nm2 else None,
        "SA_ptn_7200": ptn[-1] if ptn else None,
        "t_1p5V0": t_1p5,
        "t_cap": t_cap,
        "t_2xSA": t_2x,
        "n_trace_rows": len(trace),
        "f_ec_min": min(f_ec) if f_ec else None,
        "f_total_min": min(f_total) if f_total else None,
        "f_ctp_end_mean_last60": (sum(f_ctp[-60:]) / len(f_ctp[-60:])) if len(f_ctp) >= 60 else None,
        "product_max_abs_err": product_err,
        "stability": stab,
        "non_finite_cells": non_finite,
        "ctp_count_end": ctp_end,
        "k_ec": _f(trace[0].get("k_ec")) if trace else None,
        "n_ec": _f(trace[0].get("n_ec")) if trace else None,
        "ec_ref": _f(trace[0].get("ec_ref")) if trace else None,
        "cal_tag": (trace[0].get("cal_tag") if trace else None),
    }


def gate0_byte_exact(arm_dir: Path, ref_dir: Path):
    files = {}
    ok = True
    for name in GATE0_FILES:
        ref_p = ref_dir / name
        got_p = arm_dir / name
        if not ref_p.is_file() or not got_p.is_file():
            files[name] = {"sha256_match": False, "error": "missing"}
            ok = False
            continue
        rs, gs = sha256_file(ref_p), sha256_file(got_p)
        match = rs == gs
        files[name] = {"ref_sha256": rs, "got_sha256": gs, "sha256_match": match}
        ok = ok and match
    meta = arm_dir / "coupling_trace_meta.json"
    n_trace = None
    if meta.is_file():
        n_trace = json.loads(meta.read_text(encoding="utf-8")).get("n_trace_rows")
    ok = ok and (n_trace == 0)
    return {"pass": bool(ok), "files": files, "n_trace_rows": n_trace, "ref_dir": str(ref_dir)}


def atp_ledger_ok(arm_dir: Path):
    ledger = arm_dir / "run10_event_ledger.jsonl"
    if not ledger.is_file():
        return False
    for line in ledger.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("kind") == "apply" and float(e.get("frame_time_s", -1)) == 3840.0 and e.get("state_changed") is True:
            return True
    return False


def control_gates(m_ec, m_off, label):
    lipid_ec = m_ec["SA_lipid_7200"]
    lipid_off = m_off["SA_lipid_7200"]
    pct = None if (lipid_ec is None or not lipid_off) else (lipid_ec / lipid_off - 1.0) * 100.0
    stab = m_ec["stability"] or {}
    gates = {
        "sa_lipid_pct_vs_off": pct,
        "sa_lipid_pct_abs_le_2": (pct is not None and abs(pct) <= SA_LIPID_PCT_MAX),
        "late_std_lt_0_05": (stab.get("late_std_6000_7200") is not None and stab["late_std_6000_7200"] < LATE_STD_MAX),
        "tv_lt_5": (stab.get("total_variation") is not None and stab["total_variation"] < TV_MAX),
        "max_abs_df_le_0_02": (stab.get("max_abs_df") is not None and stab["max_abs_df"] <= MAX_DF + 1e-15),
        "zero_nan_inf": m_ec.get("non_finite_cells", 1) == 0,
    }
    gates["pass"] = all(
        gates[k] for k in (
            "sa_lipid_pct_abs_le_2", "late_std_lt_0_05", "tv_lt_5",
            "max_abs_df_le_0_02", "zero_nan_inf",
        )
    )
    gates["label"] = label
    return gates


def phase_b1(report):
    m_off = arm_metrics(S2_B0_OFF)
    report["baselines"]["S2_B0_off"] = m_off
    report["baselines"]["Run9_B0_gate0"] = gate0_byte_exact(S2_B0_OFF, RUN9_B0)
    winners = []
    for arm_id, meta in CANDIDATES.items():
        d = find_latest_arm(meta["prefix"])
        entry = {"arm_id": arm_id, "expected_k_ec": meta["k_ec"], "expected_n_ec": meta["n_ec"], "arm_dir": str(d) if d else None}
        if d is None:
            entry["missing"] = True
            entry["gates"] = {"pass": False}
            report["candidates"][arm_id] = entry
            continue
        m = arm_metrics(d)
        entry["metrics"] = m
        entry["gates"] = control_gates(m, m_off, arm_id)
        # param consistency
        entry["param_match"] = (
            m.get("k_ec") is not None
            and abs(m["k_ec"] - meta["k_ec"]) < 1e-12
            and abs((m.get("n_ec") or -1) - meta["n_ec"]) < 1e-12
            and abs((m.get("ec_ref") or -1) - EC_REF_FIXED) < 1e-12
        )
        entry["gates"]["param_match"] = entry["param_match"]
        entry["gates"]["pass"] = bool(entry["gates"]["pass"] and entry["param_match"])
        report["candidates"][arm_id] = entry
        if entry["gates"]["pass"]:
            winners.append(arm_id)
    # Prefer C1 then C3 then C2 among passers (recommended main candidate first)
    preference = ["C1_B0_ec", "C3_B0_ec", "C2_B0_ec"]
    winner = None
    for p in preference:
        if p in winners:
            winner = p
            break
    report["winner"] = winner
    report["winner_params"] = (
        None if winner is None else {
            "k_ec": CANDIDATES[winner]["k_ec"],
            "n_ec": CANDIDATES[winner]["n_ec"],
            "ec_ref": EC_REF_FIXED,
            "cal_tag": winner.replace("_B0_ec", "") + (
                "_k052_n6" if winner.startswith("C1") else
                "_k050_n6" if winner.startswith("C2") else "_k055_n6"
            ),
        }
    )
    report["checklist"] = {
        "phase": "B1",
        "any_candidate_pass": bool(winners),
        "winner": winner,
        "hard_gates": {
            "sa_lipid_pct_abs_le_2": SA_LIPID_PCT_MAX,
            "late_std_6000_7200_lt": LATE_STD_MAX,
            "tv_lt": TV_MAX,
            "max_abs_df_le": MAX_DF,
            "zero_nan_inf": True,
            "ec_ref_fixed": EC_REF_FIXED,
        },
    }
    report["g2_cal_pass"] = bool(winners)


def phase_b2(report, k_ec: float, n_ec: float, cal_tag: str | None, a0_dir: str | None = None, b1_dir: str | None = None):
    a0_arm, a0_method, a0_note = resolve_a0_arm("run10_S2cal_A0_ec_7200", cal_tag, a0_dir)
    b1_arm, b1_method, b1_note = resolve_tagged_arm("run10_S2cal_B1_ec_7200", cal_tag, b1_dir)
    arms = {
        "B0_off": find_latest_arm("run10_S2cal_B0_off_7200"),
        "B1_ec": b1_arm,
        "A0_ec": a0_arm,
        "B3_ec_ctp": find_latest_arm("run10_S2cal_B3_ec_ctp_7200"),
        "A1_ec": find_latest_arm("run10_S2cal_A1_ec_7200"),
    }
    report["arm_dirs"] = {k: (str(v) if v else None) for k, v in arms.items()}
    report["a0_selection"] = {"method": a0_method, "note": a0_note,
                              "requested_cal_tag": cal_tag, "a0_dir_arg": a0_dir}
    report["b1_selection"] = {"method": b1_method, "note": b1_note,
                              "requested_cal_tag": cal_tag, "b1_dir_arg": b1_dir}
    checklist = {}

    # Gate 0
    if arms["B0_off"] is None:
        checklist["gate0"] = {"pass": False, "error": "B0_off missing"}
        m_off = None
    else:
        g0 = gate0_byte_exact(arms["B0_off"], RUN9_B0)
        checklist["gate0"] = g0
        m_off = arm_metrics(arms["B0_off"])
        report["arms"]["B0_off"] = m_off

    # B1 ATP ledger
    if arms["B1_ec"] is None:
        checklist["atp_ledger_B1"] = {"pass": False, "error": "B1_ec missing"}
    else:
        m_b1 = arm_metrics(arms["B1_ec"])
        report["arms"]["B1_ec"] = m_b1
        checklist["atp_ledger_B1"] = {
            "pass": atp_ledger_ok(arms["B1_ec"]),
            "apply_at_3840_state_changed": atp_ledger_ok(arms["B1_ec"]),
        }

    # Control protection using B0_off (cal) if present else Stage2 B0_off
    off_for_ctrl = m_off if m_off is not None else arm_metrics(S2_B0_OFF)
    # Note: B2 does not re-run B0_ec; control harm for B0 is judged from Phase B1 winner.
    # Here we still check A0_ec vs Run9 A0.
    if arms["A0_ec"] is None:
        checklist["A0_ec_control"] = {"pass": False, "error": "A0_ec missing"}
    else:
        m_a0 = arm_metrics(arms["A0_ec"])
        report["arms"]["A0_ec"] = m_a0
        m_run9_a0 = arm_metrics(RUN9_A0)
        report["baselines"]["Run9_A0"] = m_run9_a0
        pct = (m_a0["SA_lipid_7200"] / m_run9_a0["SA_lipid_7200"] - 1.0) * 100.0
        stab = m_a0["stability"]
        checklist["A0_ec_control"] = {
            "sa_lipid_pct_vs_Run9_A0": pct,
            "sa_lipid_pct_abs_le_2": abs(pct) <= SA_LIPID_PCT_MAX,
            "late_std_lt_0_05": stab["late_std_6000_7200"] < LATE_STD_MAX,
            "tv_lt_5": stab["total_variation"] < TV_MAX,
            "max_abs_df_le_0_02": stab["max_abs_df"] <= MAX_DF + 1e-15,
            "zero_nan_inf": m_a0["non_finite_cells"] == 0,
        }
        checklist["A0_ec_control"]["pass"] = all(
            checklist["A0_ec_control"][k] for k in (
                "sa_lipid_pct_abs_le_2", "late_std_lt_0_05", "tv_lt_5",
                "max_abs_df_le_0_02", "zero_nan_inf",
            )
        )

    # Dual-factor B3
    if arms["B3_ec_ctp"] is None:
        checklist["B3_dual_factor"] = {"pass": False, "error": "B3_ec_ctp missing"}
    else:
        m_b3 = arm_metrics(arms["B3_ec_ctp"])
        report["arms"]["B3_ec_ctp"] = m_b3
        m_r9b3 = arm_metrics(RUN9_B3)
        m_s1b3 = arm_metrics(S1_B3_ON)
        report["baselines"]["Run9_B3"] = m_r9b3
        report["baselines"]["S1_B3_on"] = m_s1b3
        stab_b3 = m_b3["stability"]
        checklist["B3_dual_factor"] = {
            "product_max_abs_err": m_b3["product_max_abs_err"],
            "f_total_equals_product": m_b3["product_max_abs_err"] <= PRODUCT_TOL,
            "SA_lipid_7200": m_b3["SA_lipid_7200"],
            "SA_nm2_7200": m_b3["SA_nm2_7200"],
            "SA_ptn_7200": m_b3["SA_ptn_7200"],
            "t_1p5V0": m_b3["t_1p5V0"],
            "t_cap": m_b3["t_cap"],
            "t_2xSA": m_b3["t_2xSA"],
            "ctp_count_end": m_b3["ctp_count_end"],
            "ctp_vs_Run9_B3": None if not m_r9b3["ctp_count_end"] else m_b3["ctp_count_end"] / m_r9b3["ctp_count_end"],
            "ctp_vs_S1_B3_on": None if not m_s1b3["ctp_count_end"] else m_b3["ctp_count_end"] / m_s1b3["ctp_count_end"],
            "sa_lipid_pct_vs_Run9_B3": (m_b3["SA_lipid_7200"] / m_r9b3["SA_lipid_7200"] - 1.0) * 100.0,
            "sa_lipid_pct_vs_S1_B3_on": (m_b3["SA_lipid_7200"] / m_s1b3["SA_lipid_7200"] - 1.0) * 100.0,
            "zero_nan_inf": m_b3["non_finite_cells"] == 0,
            # r2: surface B3 late_std and fold into pass / g2_cal_pass (gap fix 2026-12-26)
            "late_std_6000_7200": stab_b3["late_std_6000_7200"],
            "late_std_lt_0_05": (stab_b3.get("late_std_6000_7200") is not None
                                 and stab_b3["late_std_6000_7200"] < LATE_STD_MAX),
        }
        checklist["B3_dual_factor"]["pass"] = bool(
            checklist["B3_dual_factor"]["f_total_equals_product"]
            and checklist["B3_dual_factor"]["zero_nan_inf"]
            and checklist["B3_dual_factor"]["late_std_lt_0_05"]
        )

    # Param stamp on active arms
    param_ok = True
    for key in ("B1_ec", "A0_ec", "B3_ec_ctp"):
        m = report["arms"].get(key)
        if not m:
            param_ok = False
            continue
        if m.get("k_ec") is None or abs(m["k_ec"] - k_ec) > 1e-12 or abs((m.get("n_ec") or -1) - n_ec) > 1e-12:
            param_ok = False
    checklist["params"] = {"k_ec": k_ec, "n_ec": n_ec, "ec_ref": EC_REF_FIXED, "cal_tag": cal_tag, "pass": param_ok}

    report["checklist"] = checklist
    report["g2_cal_pass"] = all(
        bool((checklist.get(k) or {}).get("pass"))
        for k in ("gate0", "atp_ledger_B1", "A0_ec_control", "B3_dual_factor", "params")
    )


def scrub(obj):
    if isinstance(obj, dict):
        return {k: scrub(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [scrub(x) for x in obj]
    if isinstance(obj, str):
        users = '/' + 'Users' + '/'
        home = '/' + 'home' + '/'
        s = obj
        for pref in (users, home):
            parts = []
            idx = 0
            while True:
                a = s.find(pref, idx)
                if a < 0:
                    parts.append(s[idx:])
                    break
                parts.append(s[idx:a])
                b = a + len(pref)
                while b < len(s) and (not s[b].isspace()) and s[b] not in '"\'':
                    b += 1
                parts.append('[REPO]')
                idx = b
            s = ''.join(parts)
        return s
    return obj



def main(argv=None):
    ap = argparse.ArgumentParser(description="Run 10 Stage 2 Option B G2-cal verifier")
    ap.add_argument("--phase", choices=["B1", "B2"], required=True)
    ap.add_argument("--k-ec", type=float, default=None)
    ap.add_argument("--n-ec", type=float, default=None)
    ap.add_argument("--cal-tag", default=None)
    ap.add_argument("--a0-dir", default=None,
                    help="explicit A0_ec control arm dir; else selected by --cal-tag")
    ap.add_argument("--b1-dir", default=None,
                    help="explicit B1_ec arm dir; else selected by --cal-tag")
    ap.add_argument("--out", default=None)
    ns = ap.parse_args(argv)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "case_id": CASE_ID,
        "signer": SIGNER,
        "phase": ns.phase,
        "written_taipei": "2026-12-26 Asia/Taipei",
        "arms": {},
        "baselines": {},
        "candidates": {},
        "g2_cal_pass": False,
    }
    if ns.phase == "B1":
        phase_b1(report)
        out = Path(ns.out) if ns.out else OUT_DIR / "RUN10_stage2_cal_G2_B1_verify.json"
    else:
        if ns.k_ec is None or ns.n_ec is None:
            ap.error("Phase B2 requires --k-ec and --n-ec")
        phase_b2(report, ns.k_ec, ns.n_ec, ns.cal_tag, ns.a0_dir, ns.b1_dir)
        out = Path(ns.out) if ns.out else OUT_DIR / "RUN10_stage2_cal_G2_B2_verify.json"

    report = scrub(report)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("WROTE", out.as_posix(), "sha", sha256_file(out))
    print("G2_CAL_PASS", report["g2_cal_pass"])
    print("CHECKLIST", json.dumps(report.get("checklist"), indent=2, ensure_ascii=False))
    return 0 if report["g2_cal_pass"] else 2


if __name__ == "__main__":
    sys.exit(main())
