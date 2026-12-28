#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run 10 Stage 2 Option B (EC gating calibration) G2-cal verification (r6, B-iii H=60s).

Signer: GrokBot ALife (Andreeva)
Written: 2026-12-28 Asia/Taipei
Case: RUN10-STAGE2-CAL-B3H60-20261228-01 (derived from RUN10-STAGE2-CAL-RESEED-20261226-01)

Add-only r6 of prep_ops/verify_run10_stage2_cal_g2_r5.py
(SHA-256 0a34b79c4a427f440f38e825ce651a0c777d02d69b2d02e54b869f4b856f1c21).
r4 and r5 are kept untouched.

Changes vs r5 (B-iii H=60s pre-registered hard gates approved by GrokBot 李雅英
2026-12-28 08:08 and 08:51 Asia/Taipei; Lex chose option B 2026-12-28 07:4x and said
"準備好就跑，不要浪費時間" at 08:42 Asia/Taipei):
(a) Phase B2 adds two hard gates, enabled by default and counted in g2_cal_pass:
    - b3h60_conservation: B1_ec coupling_trace_meta.json has
      intervention_mode == "atp_cap_hold_to_adp_pi", intervention_duration_s == 60,
      sampling_order == "intervention_before_updateSA", ledger_conservation_all_ok is True;
      run10_event_ledger.jsonl has exactly 60 kind == "clamp_step" records covering
      frame_time_s 3840..3899 with no gap and no duplicate, every step has
      adenylate_conserved is True and atp_plus_pi_conserved is True, and the adenylate
      sum (M_atp_c + M_adp_c + M_amp_c) and ATP + Pi recomputed independently from each
      step's pre/post snapshots drift by exactly 0; a kind == "clamp_summary" record has
      n_frames_in_window == 60, all_steps_adenylate_conserved is True,
      all_steps_pi_ledger_conserved is True and max_abs_adenylate_drift == 0.
    - b3h60_coupling_activation: halving_frame_sampled is True, recomputed by comparing
      trace ec_raw at time_second = 3839 (the sample taken in the hook that writes counts
      frame 3840) with EC computed from counts_1.csv column t = 3840 (after the cap),
      absolute EC tolerance 1e-6; and in the intervention + MA-tail window
      counts t in [3840, 3960), i.e. trace time_second in [3839, 3959) (120 steps),
      min(f_ec) <= 0.95 and cum(1 - f_ec) >= 2.0.
    g2_cal_pass = (five existing gates all True) AND b3h60_conservation.pass
                 AND b3h60_coupling_activation.pass.
(b) The five existing gates (gate0, atp_ledger_B1, A0_ec_control, B3_dual_factor, params),
    their thresholds, arm selection (including b3_selection) and the report-only
    coupling_diagnostics block are unchanged from r5. Phase B1 is unchanged.
The original r5 notes follow.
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


# ----------------------------------------------------------------------
# r5: report-only coupling diagnostics (never used by any gate).
ATP_EVENT_T_DIAG = 3840.0
HALVING_SAMPLE_EC_TOL = 1e-6


def _counts_columns(arm_dir: Path):
    """Return ({time: column_index}, {species: row}) from counts_1.csv (read-only)."""
    path = arm_dir / "counts_1.csv"
    if not path.is_file():
        return None, None
    with path.open(newline="") as f:
        rows = list(csv.reader(f))
    if not rows:
        return None, None
    cols = {}
    for j, x in enumerate(rows[0]):
        if j == 0:
            continue
        try:
            cols[float(x)] = j
        except ValueError:
            continue
    species = {r[0]: r for r in rows[1:] if r}
    return cols, species


def _ec_from_counts(atp, adp, amp):
    pool = atp + adp + amp
    if pool <= 0:
        return None
    return (atp + 0.5 * adp) / pool


def _ledger_apply_at(arm_dir: Path, t_event: float):
    ledger = arm_dir / "run10_event_ledger.jsonl"
    if not ledger.is_file():
        return None
    for line in ledger.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        try:
            ft = float(e.get("frame_time_s", -1))
        except (TypeError, ValueError):
            continue
        if e.get("kind") == "apply" and ft == t_event:
            return e
    return None


def _fec_stats(pairs):
    """pairs: list of (time_second, f_ec)."""
    vals = [f for _, f in pairs if f is not None]
    if not vals:
        return {"n_steps": 0, "f_ec_min": None, "steps_f_ec_lt_1": 0, "cum_1_minus_f_ec": None,
                "first_t_f_ec_lt_1": None, "last_t_f_ec_lt_1": None}
    lt = [t for t, f in pairs if f is not None and f < 1.0]
    return {
        "n_steps": len(vals),
        "f_ec_min": min(vals),
        "steps_f_ec_lt_1": len(lt),
        "cum_1_minus_f_ec": sum(1.0 - f for f in vals),
        "first_t_f_ec_lt_1": lt[0] if lt else None,
        "last_t_f_ec_lt_1": lt[-1] if lt else None,
    }


def coupling_diagnostics_b1(arm_dir: Path | None):
    """Report-only diagnostics for the B1_ec ATP-halving arm. Never gates."""
    out = {
        "report_only": True,
        "gating": False,
        "note": "report-only diagnostics; not used by any gate or by g2_cal_pass",
        "arm": "B1_ec",
        "arm_dir": str(arm_dir).replace("\\", "/") if arm_dir else None,
        "intervention_t": ATP_EVENT_T_DIAG,
    }
    if arm_dir is None or not Path(arm_dir).is_dir():
        out["missing"] = True
        out["halving_frame_sampled"] = None
        return out
    arm_dir = Path(arm_dir)
    trace = load_trace(arm_dir)
    pairs = []
    by_t = {}
    for r in trace:
        t = _f(r.get("time_second"))
        if t is None:
            continue
        f = _f(r.get("f_ec"))
        pairs.append((t, f))
        by_t[t] = r
    allt = _fec_stats(pairs)
    post = _fec_stats([(t, f) for t, f in pairs if t >= ATP_EVENT_T_DIAG])
    pre = _fec_stats([(t, f) for t, f in pairs if t < ATP_EVENT_T_DIAG])
    out["n_trace_rows"] = len(trace)
    out["f_ec_min"] = allt["f_ec_min"]
    out["steps_f_ec_lt_1"] = allt["steps_f_ec_lt_1"]
    out["cum_1_minus_f_ec"] = allt["cum_1_minus_f_ec"]
    out["pre_intervention_t_lt_3840"] = pre
    out["post_intervention_t_ge_3840"] = {
        "f_ec_min": post["f_ec_min"],
        "steps_f_ec_lt_1": post["steps_f_ec_lt_1"],
        "n_steps": post["n_steps"],
        "cum_1_minus_f_ec": post["cum_1_minus_f_ec"],
        "first_t_f_ec_lt_1": post["first_t_f_ec_lt_1"],
        "last_t_f_ec_lt_1": post["last_t_f_ec_lt_1"],
    }
    post_rows = [by_t[t] for t in sorted(by_t) if t >= ATP_EVENT_T_DIAG]
    ma_post = [_f(r.get("ec_ma60")) for r in post_rows]
    ma_post = [x for x in ma_post if x is not None]
    out["post_intervention_t_ge_3840"]["ec_ma60_min"] = min(ma_post) if ma_post else None

    # Halving-frame sampling check.
    # Alignment observed in the current design: the trace row labelled time_second = T
    # records the EC sampled by updateSA inside the hook that ends at frame T+1.
    # So the sample that could see the post-halving frame counts t=3840 is the trace
    # row labelled time_second = 3839. If that sample equals the post-halving counts
    # EC, the halving frame was sampled; if it equals the pre-halving EC, it was not.
    t_ev = ATP_EVENT_T_DIAG
    detail = {
        "method": ("compare trace ec_raw at time_second=3839 (sample taken in the hook ending at "
                   "frame 3840) with EC computed from counts_1.csv column t=3840 (post-halving) "
                   "and with the pre-halving EC (ledger pre snapshot, else counts column t=3839)"),
        "tolerance_abs_ec": HALVING_SAMPLE_EC_TOL,
    }
    cols, species = _counts_columns(arm_dir)
    ec_counts_post = None
    ec_counts_prev = None
    if cols is not None and all(k in species for k in ("M_atp_c", "M_adp_c", "M_amp_c")):
        def trip(t):
            j = cols.get(t)
            if j is None:
                return None
            return tuple(float(species[k][j]) for k in ("M_atp_c", "M_adp_c", "M_amp_c"))
        post_trip = trip(t_ev)
        prev_trip = trip(t_ev - 1.0)
        if post_trip:
            ec_counts_post = _ec_from_counts(*post_trip)
            detail["counts_t3840"] = {"M_atp_c": post_trip[0], "M_adp_c": post_trip[1], "M_amp_c": post_trip[2],
                                      "ec": ec_counts_post}
            if "M_pi_c" in species:
                detail["counts_t3840"]["M_pi_c"] = float(species["M_pi_c"][cols[t_ev]])
        if prev_trip:
            ec_counts_prev = _ec_from_counts(*prev_trip)
            detail["counts_t3839"] = {"M_atp_c": prev_trip[0], "M_adp_c": prev_trip[1], "M_amp_c": prev_trip[2],
                                      "ec": ec_counts_prev}
    led = _ledger_apply_at(arm_dir, t_ev)
    ec_pre = None
    if led is not None:
        pre_s = led.get("pre") or {}
        post_s = led.get("post") or {}
        amp_post = (detail.get("counts_t3840") or {}).get("M_amp_c")
        detail["ledger_apply"] = {
            "order_in_hook": led.get("order_in_hook"),
            "state_changed": led.get("state_changed"),
            "pre": pre_s,
            "post": post_s,
        }
        try:
            if amp_post is not None:
                ec_pre = _ec_from_counts(float(pre_s["M_atp_c"]), float(pre_s["M_adp_c"]), float(amp_post))
                detail["ledger_apply"]["ec_pre_using_counts_t3840_amp"] = ec_pre
        except (KeyError, TypeError, ValueError):
            ec_pre = None
    if ec_pre is None:
        ec_pre = ec_counts_prev
        detail["pre_halving_ec_source"] = "counts_t3839"
    else:
        detail["pre_halving_ec_source"] = "ledger_pre"

    row_3839 = by_t.get(t_ev - 1.0)
    row_3840 = by_t.get(t_ev)
    sampled_ec = _f(row_3839.get("ec_raw")) if row_3839 else None
    detail["trace_t3839"] = None if row_3839 is None else {
        "call_index": row_3839.get("call_index"), "ec_raw": sampled_ec,
        "ec_ma60": _f(row_3839.get("ec_ma60")), "f_ec": _f(row_3839.get("f_ec"))}
    detail["trace_t3840"] = None if row_3840 is None else {
        "call_index": row_3840.get("call_index"), "ec_raw": _f(row_3840.get("ec_raw")),
        "ec_ma60": _f(row_3840.get("ec_ma60")), "f_ec": _f(row_3840.get("f_ec"))}
    diff_post = None if (sampled_ec is None or ec_counts_post is None) else abs(sampled_ec - ec_counts_post)
    diff_pre = None if (sampled_ec is None or ec_pre is None) else abs(sampled_ec - ec_pre)
    detail["abs_diff_trace_t3839_vs_counts_t3840_ec"] = diff_post
    detail["abs_diff_trace_t3839_vs_pre_halving_ec"] = diff_pre
    if diff_post is None:
        sampled = None
        verdict = "undetermined: missing trace t=3839 or counts t=3840"
    elif diff_post <= HALVING_SAMPLE_EC_TOL:
        sampled = True
        verdict = "trace t=3839 ec_raw equals post-halving counts t=3840 EC: halving frame was sampled"
    elif diff_pre is not None and diff_pre <= HALVING_SAMPLE_EC_TOL:
        sampled = False
        verdict = ("trace t=3839 ec_raw equals the pre-halving EC and differs from post-halving "
                   "counts t=3840 EC: halving frame was NOT sampled by the coupling")
    else:
        sampled = False
        verdict = ("trace t=3839 ec_raw matches neither post-halving counts t=3840 EC nor the "
                   "pre-halving EC: halving frame not confirmed as sampled")
    detail["verdict"] = verdict
    out["halving_frame_sampled"] = sampled
    out["halving_frame_sampling"] = detail
    return out


# ----------------------------------------------------------------------
# r6: B-iii (H=60s ATP cap hold) pre-registered hard gates. Counted in g2_cal_pass (Phase B2).
B3H60_MODE = "atp_cap_hold_to_adp_pi"
B3H60_DURATION_S = 60
B3H60_SAMPLING_ORDER = "intervention_before_updateSA"
B3H60_START = 3840
B3H60_END_EXCL = 3900          # clamp frames 3840..3899
B3H60_WIN_COUNTS_LO = 3840     # counts t in [3840, 3960)
B3H60_WIN_COUNTS_HI = 3960
B3H60_TRACE_OFFSET = -1        # trace row time_second = T records the sample of counts frame T+1
B3H60_FEC_MIN_MAX = 0.95
B3H60_CUM_MIN = 2.0
B3H60_EC_TOL = 1e-6


def _read_jsonl(path: Path):
    out = []
    bad = 0
    if not path.is_file():
        return None, 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            bad += 1
    return out, bad


def _num_or_none(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _snap_sum(snap, keys):
    if not isinstance(snap, dict):
        return None
    vals = []
    for k in keys:
        v = _num_or_none(snap.get(k))
        if v is None:
            return None
        vals.append(v)
    return sum(vals)


def b3h60_conservation_gate(arm_dir):
    g = {
        "gate": "b3h60_conservation",
        "hard_gate": True,
        "registered": "pre-registered B-iii H=60s conservation hard gate (GrokBot 李雅英 2026-12-28 08:08/08:51 Asia/Taipei)",
        "required": {
            "intervention_mode": B3H60_MODE,
            "intervention_duration_s": B3H60_DURATION_S,
            "sampling_order": B3H60_SAMPLING_ORDER,
            "ledger_conservation_all_ok": True,
            "clamp_step_frames": "3840..3899 exactly once each (60)",
            "per_step": "adenylate_conserved is True, atp_plus_pi_conserved is True, recomputed adenylate drift == 0",
            "clamp_summary": ("n_frames_in_window == 60, all_steps_adenylate_conserved is True, "
                              "all_steps_pi_ledger_conserved is True, max_abs_adenylate_drift == 0"),
        },
    }
    checks = {}
    if arm_dir is None or not Path(arm_dir).is_dir():
        g["error"] = "B1_ec missing"
        g["checks"] = checks
        g["pass"] = False
        return g
    arm_dir = Path(arm_dir)
    g["arm_dir"] = str(arm_dir).replace("\\", "/")

    meta_p = arm_dir / "coupling_trace_meta.json"
    meta = None
    if meta_p.is_file():
        try:
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
        except Exception as exc:
            g["meta_error"] = "%s: %s" % (type(exc).__name__, exc)
    if not isinstance(meta, dict):
        meta = {}
        g["meta_missing_or_unreadable"] = True
    mv = {k: meta.get(k) for k in ("intervention_mode", "intervention_duration_s", "sampling_order",
                                   "ledger_conservation_all_ok", "intervention_start_t",
                                   "intervention_end_t", "atp_cap", "n_clamp_steps_recorded")}
    g["meta"] = mv
    checks["meta_intervention_mode_ok"] = mv["intervention_mode"] == B3H60_MODE
    dur = mv["intervention_duration_s"]
    checks["meta_intervention_duration_s_eq_60"] = (
        isinstance(dur, (int, float)) and not isinstance(dur, bool) and float(dur) == float(B3H60_DURATION_S))
    checks["meta_sampling_order_ok"] = mv["sampling_order"] == B3H60_SAMPLING_ORDER
    checks["meta_ledger_conservation_all_ok_is_true"] = mv["ledger_conservation_all_ok"] is True

    recs, bad = _read_jsonl(arm_dir / "run10_event_ledger.jsonl")
    if recs is None:
        g["ledger_missing"] = True
        recs = []
    g["ledger_unparsable_lines"] = bad
    checks["ledger_present_and_parsable"] = (arm_dir / "run10_event_ledger.jsonl").is_file() and bad == 0
    steps = [e for e in recs if isinstance(e, dict) and e.get("kind") == "clamp_step"]
    summaries = [e for e in recs if isinstance(e, dict) and e.get("kind") == "clamp_summary"]
    frames = []
    for e in steps:
        ft = _num_or_none(e.get("frame_time_s"))
        frames.append(None if ft is None else (int(ft) if ft == int(ft) else ft))
    expected = list(range(B3H60_START, B3H60_END_EXCL))
    counts_by_frame = {}
    for fr in frames:
        counts_by_frame[fr] = counts_by_frame.get(fr, 0) + 1
    missing = [f for f in expected if counts_by_frame.get(f, 0) == 0]
    duplicated = sorted([f for f, c in counts_by_frame.items() if c > 1], key=lambda x: (x is None, str(x)))
    outside = sorted([f for f in counts_by_frame if f not in expected], key=lambda x: (x is None, str(x)))
    g["clamp_step"] = {
        "n_records": len(steps),
        "frames_sorted": sorted([f for f in frames if f is not None]),
        "missing_frames": missing,
        "duplicated_frames": duplicated,
        "frames_outside_window": outside,
    }
    checks["clamp_step_count_eq_60"] = len(steps) == B3H60_DURATION_S
    checks["clamp_step_frames_3840_3899_complete_no_dup"] = (
        len(steps) == B3H60_DURATION_S and not missing and not duplicated and not outside)

    n_ad_flag = n_pi_flag = n_ad_re = n_pi_re = 0
    max_ad_drift = 0.0
    max_pi_drift = 0.0
    recompute_fail_frames = []
    flag_fail_frames = []
    stoich_fail_frames = []
    for e, fr in zip(steps, frames):
        pre, post = e.get("pre"), e.get("post")
        ad_pre = _snap_sum(pre, ("M_atp_c", "M_adp_c", "M_amp_c"))
        ad_post = _snap_sum(post, ("M_atp_c", "M_adp_c", "M_amp_c"))
        pi_pre = _snap_sum(pre, ("M_atp_c", "M_pi_c"))
        pi_post = _snap_sum(post, ("M_atp_c", "M_pi_c"))
        if e.get("adenylate_conserved") is True:
            n_ad_flag += 1
        if e.get("atp_plus_pi_conserved") is True:
            n_pi_flag += 1
        if e.get("adenylate_conserved") is not True or e.get("atp_plus_pi_conserved") is not True:
            flag_fail_frames.append(fr)
        ad_ok = ad_pre is not None and ad_post is not None and (ad_post - ad_pre) == 0
        pi_ok = pi_pre is not None and pi_post is not None and (pi_post - pi_pre) == 0
        if ad_pre is not None and ad_post is not None:
            max_ad_drift = max(max_ad_drift, abs(ad_post - ad_pre))
        if pi_pre is not None and pi_post is not None:
            max_pi_drift = max(max_pi_drift, abs(pi_post - pi_pre))
        if ad_ok:
            n_ad_re += 1
        if pi_ok:
            n_pi_re += 1
        if not (ad_ok and pi_ok):
            recompute_fail_frames.append(fr)
        # stoichiometry: ATP drop == ADP gain == Pi gain == delta (reported; counted in pass)
        try:
            delta = _num_or_none(e.get("delta"))
            st_ok = (delta is not None
                     and pre["M_atp_c"] - post["M_atp_c"] == delta
                     and post["M_adp_c"] - pre["M_adp_c"] == delta
                     and post["M_pi_c"] - pre["M_pi_c"] == delta
                     and post.get("M_amp_c") == pre.get("M_amp_c"))
        except (KeyError, TypeError):
            st_ok = False
        if not st_ok:
            stoich_fail_frames.append(fr)
    g["clamp_step"].update({
        "n_adenylate_conserved_flag_true": n_ad_flag,
        "n_atp_plus_pi_conserved_flag_true": n_pi_flag,
        "n_recomputed_adenylate_drift_zero": n_ad_re,
        "n_recomputed_atp_plus_pi_drift_zero": n_pi_re,
        "max_abs_recomputed_adenylate_drift": max_ad_drift if steps else None,
        "max_abs_recomputed_atp_plus_pi_drift": max_pi_drift if steps else None,
        "flag_fail_frames": flag_fail_frames,
        "recompute_fail_frames": recompute_fail_frames,
        "stoichiometry_fail_frames": stoich_fail_frames,
        "recompute_method": ("adenylate = M_atp_c + M_adp_c + M_amp_c and ATP+Pi = M_atp_c + M_pi_c "
                             "recomputed from each clamp_step pre/post snapshot; drift must be exactly 0"),
    })
    n = B3H60_DURATION_S
    checks["all_steps_flags_conserved"] = len(steps) == n and n_ad_flag == n and n_pi_flag == n
    checks["all_steps_recomputed_adenylate_drift_zero"] = len(steps) == n and n_ad_re == n
    checks["all_steps_recomputed_atp_plus_pi_drift_zero"] = len(steps) == n and n_pi_re == n
    checks["all_steps_stoichiometry_ok"] = len(steps) == n and not stoich_fail_frames

    g["clamp_summary"] = {"n_records": len(summaries)}
    if summaries:
        s = summaries[-1]
        sv = {k: s.get(k) for k in ("n_frames_in_window", "n_frames_recorded", "window_frames_complete",
                                    "all_steps_adenylate_conserved", "all_steps_pi_ledger_conserved",
                                    "all_steps_stoichiometry_ok", "max_abs_adenylate_drift",
                                    "ledger_conservation_all_ok", "H", "intervention_mode")}
        g["clamp_summary"].update(sv)
        checks["summary_present"] = True
        checks["summary_n_frames_in_window_eq_60"] = (
            isinstance(sv["n_frames_in_window"], int) and not isinstance(sv["n_frames_in_window"], bool)
            and sv["n_frames_in_window"] == n)
        checks["summary_all_steps_adenylate_conserved_is_true"] = sv["all_steps_adenylate_conserved"] is True
        checks["summary_all_steps_pi_ledger_conserved_is_true"] = sv["all_steps_pi_ledger_conserved"] is True
        md = sv["max_abs_adenylate_drift"]
        checks["summary_max_abs_adenylate_drift_eq_0"] = (
            isinstance(md, (int, float)) and not isinstance(md, bool) and md == 0)
    else:
        checks["summary_present"] = False
        checks["summary_n_frames_in_window_eq_60"] = False
        checks["summary_all_steps_adenylate_conserved_is_true"] = False
        checks["summary_all_steps_pi_ledger_conserved_is_true"] = False
        checks["summary_max_abs_adenylate_drift_eq_0"] = False
    g["checks"] = checks
    g["failed_checks"] = sorted(k for k, v in checks.items() if not v)
    g["pass"] = bool(checks) and all(checks.values())
    return g


def b3h60_coupling_activation_gate(arm_dir):
    g = {
        "gate": "b3h60_coupling_activation",
        "hard_gate": True,
        "registered": "pre-registered B-iii H=60s coupling-activation hard gate (GrokBot 李雅英 2026-12-28 08:08/08:51 Asia/Taipei)",
        "required": {
            "halving_frame_sampled": True,
            "window_counts_t": "[3840, 3960)",
            "min_f_ec_le": B3H60_FEC_MIN_MAX,
            "cum_1_minus_f_ec_ge": B3H60_CUM_MIN,
        },
        "alignment": ("trace row time_second = T is the EC sample taken by updateSA in the hook that writes "
                      "counts frame T+1; so counts t in [3840, 3960) corresponds to trace time_second in "
                      "[3839, 3959), 120 one-second steps"),
    }
    checks = {}
    if arm_dir is None or not Path(arm_dir).is_dir():
        g["error"] = "B1_ec missing"
        g["checks"] = checks
        g["pass"] = False
        return g
    arm_dir = Path(arm_dir)
    g["arm_dir"] = str(arm_dir).replace("\\", "/")
    trace = load_trace(arm_dir)
    by_t = {}
    dup_t = []
    rows = []
    for idx, r in enumerate(trace):
        t = _f(r.get("time_second"))
        if t is None:
            continue
        if t in by_t:
            dup_t.append(t)
        by_t[t] = (idx, r)
        rows.append((idx, t, r))

    # halving_frame_sampled: trace t=3839 ec_raw vs EC from counts column t=3840 (after cap).
    t_ev = float(B3H60_START)
    detail = {
        "method": ("compare trace ec_raw at time_second=3839 with EC = (ATP + 0.5*ADP)/(ATP + ADP + AMP) "
                   "computed from counts_1.csv column t=3840 (after the cap); pre-intervention EC from the "
                   "ledger kind=apply pre snapshot at frame 3840 (AMP from counts t=3840), else counts t=3839"),
        "tolerance_abs_ec": B3H60_EC_TOL,
    }
    cols, species = _counts_columns(arm_dir)
    ec_counts_post = None
    ec_counts_prev = None
    amp_post = None
    if cols is not None and all(k in species for k in ("M_atp_c", "M_adp_c", "M_amp_c")):
        def trip(t):
            j = cols.get(t)
            if j is None:
                return None
            return tuple(float(species[k][j]) for k in ("M_atp_c", "M_adp_c", "M_amp_c"))
        post_trip = trip(t_ev)
        prev_trip = trip(t_ev - 1.0)
        if post_trip:
            ec_counts_post = _ec_from_counts(*post_trip)
            amp_post = post_trip[2]
            detail["counts_t3840"] = {"M_atp_c": post_trip[0], "M_adp_c": post_trip[1], "M_amp_c": post_trip[2],
                                      "ec": ec_counts_post}
        if prev_trip:
            ec_counts_prev = _ec_from_counts(*prev_trip)
            detail["counts_t3839"] = {"M_atp_c": prev_trip[0], "M_adp_c": prev_trip[1], "M_amp_c": prev_trip[2],
                                      "ec": ec_counts_prev}
    ec_pre = None
    led = _ledger_apply_at(arm_dir, t_ev)
    if led is not None and amp_post is not None:
        pre_s = led.get("pre") or {}
        try:
            ec_pre = _ec_from_counts(float(pre_s["M_atp_c"]), float(pre_s["M_adp_c"]), float(amp_post))
            detail["ledger_apply_pre"] = pre_s
            detail["ec_pre_using_counts_t3840_amp"] = ec_pre
            detail["pre_intervention_ec_source"] = "ledger_apply_pre"
        except (KeyError, TypeError, ValueError):
            ec_pre = None
    if ec_pre is None:
        ec_pre = ec_counts_prev
        detail["pre_intervention_ec_source"] = "counts_t3839"
    row_3839 = by_t.get(t_ev - 1.0)
    sampled_ec = _f(row_3839[1].get("ec_raw")) if row_3839 else None
    detail["trace_t3839"] = None if row_3839 is None else {
        "trace_row_index_0based": row_3839[0], "call_index": row_3839[1].get("call_index"),
        "ec_raw": sampled_ec, "ec_ma60": _f(row_3839[1].get("ec_ma60")), "f_ec": _f(row_3839[1].get("f_ec"))}
    diff_post = None if (sampled_ec is None or ec_counts_post is None) else abs(sampled_ec - ec_counts_post)
    diff_pre = None if (sampled_ec is None or ec_pre is None) else abs(sampled_ec - ec_pre)
    detail["abs_diff_trace_t3839_vs_counts_t3840_ec"] = diff_post
    detail["abs_diff_trace_t3839_vs_pre_intervention_ec"] = diff_pre
    if diff_post is None:
        sampled = None
        verdict = "undetermined: missing trace t=3839 or counts t=3840"
    elif diff_post <= B3H60_EC_TOL and (diff_pre is None or diff_pre > B3H60_EC_TOL):
        sampled = True
        verdict = "trace t=3839 ec_raw equals counts t=3840 EC (after intervention): intervention frame was sampled"
    elif diff_post <= B3H60_EC_TOL:
        sampled = False
        verdict = ("trace t=3839 ec_raw is within tolerance of both counts t=3840 EC and the pre-intervention EC: "
                   "cannot confirm the intervention frame was sampled")
    elif diff_pre is not None and diff_pre <= B3H60_EC_TOL:
        sampled = False
        verdict = ("trace t=3839 ec_raw equals the pre-intervention EC and differs from counts t=3840 EC: "
                   "intervention frame was NOT sampled by the coupling")
    else:
        sampled = False
        verdict = "trace t=3839 ec_raw matches neither counts t=3840 EC nor the pre-intervention EC: not confirmed"
    detail["verdict"] = verdict
    g["halving_frame_sampled"] = sampled
    g["halving_frame_sampling"] = detail
    checks["halving_frame_sampled_is_true"] = sampled is True

    # Window: counts t in [3840, 3960) <=> trace time_second in [3839, 3959).
    lo = B3H60_WIN_COUNTS_LO + B3H60_TRACE_OFFSET
    hi = B3H60_WIN_COUNTS_HI + B3H60_TRACE_OFFSET
    win = [(idx, t, r) for idx, t, r in rows if lo <= t < hi]
    expected_t = [float(x) for x in range(lo, hi)]
    got_t = [t for _, t, _ in win]
    fec = [_f(r.get("f_ec")) for _, _, r in win]
    fec_ok = [f for f in fec if f is not None and math.isfinite(f)]
    complete = (sorted(got_t) == expected_t) and not any(lo <= d < hi for d in dup_t)
    fmin = min(fec_ok) if fec_ok else None
    cum = sum(1.0 - f for f in fec_ok) if fec_ok else None
    t_at_min = None
    if fmin is not None:
        t_at_min = next(t for (_, t, _), f in zip(win, fec) if f == fmin)
    g["window"] = {
        "counts_t_range": "[%d, %d)" % (B3H60_WIN_COUNTS_LO, B3H60_WIN_COUNTS_HI),
        "trace_time_second_range": "[%d, %d)" % (lo, hi),
        "expected_steps": len(expected_t),
        "n_steps_found": len(win),
        "window_complete_no_dup": complete,
        "trace_row_index_0based_first": win[0][0] if win else None,
        "trace_row_index_0based_last": win[-1][0] if win else None,
        "trace_time_second_first": win[0][1] if win else None,
        "trace_time_second_last": win[-1][1] if win else None,
        "counts_t_first": (win[0][1] - B3H60_TRACE_OFFSET) if win else None,
        "counts_t_last": (win[-1][1] - B3H60_TRACE_OFFSET) if win else None,
        "call_index_first": win[0][2].get("call_index") if win else None,
        "call_index_last": win[-1][2].get("call_index") if win else None,
        "n_finite_f_ec": len(fec_ok),
        "min_f_ec": fmin,
        "trace_time_second_at_min_f_ec": t_at_min,
        "counts_t_at_min_f_ec": None if t_at_min is None else t_at_min - B3H60_TRACE_OFFSET,
        "steps_f_ec_lt_1": sum(1 for f in fec_ok if f < 1.0),
        "cum_1_minus_f_ec": cum,
    }
    checks["window_120_steps_complete"] = complete and len(fec_ok) == len(expected_t)
    checks["min_f_ec_le_0_95"] = fmin is not None and fmin <= B3H60_FEC_MIN_MAX
    checks["cum_1_minus_f_ec_ge_2_0"] = cum is not None and cum >= B3H60_CUM_MIN
    g["checks"] = checks
    g["failed_checks"] = sorted(k for k, v in checks.items() if not v)
    g["pass"] = bool(checks) and all(checks.values())
    return g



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


def phase_b2(report, k_ec: float, n_ec: float, cal_tag: str | None, a0_dir: str | None = None, b1_dir: str | None = None, b3_dir: str | None = None):
    a0_arm, a0_method, a0_note = resolve_a0_arm("run10_S2cal_A0_ec_7200", cal_tag, a0_dir)
    b1_arm, b1_method, b1_note = resolve_tagged_arm("run10_S2cal_B1_ec_7200", cal_tag, b1_dir)
    # r5: B3_ec_ctp selected like A0/B1 (explicit dir, else cal_tag match; no fallback when tagged).
    b3_arm, b3_method, b3_note = resolve_tagged_arm("run10_S2cal_B3_ec_ctp_7200", cal_tag, b3_dir)
    arms = {
        "B0_off": find_latest_arm("run10_S2cal_B0_off_7200"),
        "B1_ec": b1_arm,
        "A0_ec": a0_arm,
        "B3_ec_ctp": b3_arm,
        "A1_ec": find_latest_arm("run10_S2cal_A1_ec_7200"),
    }
    report["arm_dirs"] = {k: (str(v) if v else None) for k, v in arms.items()}
    report["a0_selection"] = {"method": a0_method, "note": a0_note,
                              "requested_cal_tag": cal_tag, "a0_dir_arg": a0_dir}
    report["b1_selection"] = {"method": b1_method, "note": b1_note,
                              "requested_cal_tag": cal_tag, "b1_dir_arg": b1_dir}
    report["b3_selection"] = {"method": b3_method, "note": b3_note,
                              "requested_cal_tag": cal_tag, "b3_dir_arg": b3_dir}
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
    # r5 additional params checks (can only turn params from pass to fail, never the reverse).
    sel_methods = {"A0_ec": a0_method, "B1_ec": b1_method, "B3_ec_ctp": b3_method}
    explicit_methods = ("dir_explicit", "a0_dir_explicit")
    per_arm = {}
    tags = {}
    for key in ("A0_ec", "B1_ec", "B3_ec_ctp"):
        m = report["arms"].get(key)
        info = {"present": bool(m), "selection_method": sel_methods[key]}
        info["selection_ok"] = sel_methods[key] == "cal_tag_match" or sel_methods[key] in explicit_methods
        if m:
            tag = m.get("cal_tag")
            if isinstance(tag, str):
                tag = tag.strip()
                if len(tag) >= 2 and tag[0] == tag[-1] and tag[0] in ("'", '"'):
                    tag = tag[1:-1]
            tags[key] = tag
            info["cal_tag"] = tag
            info["ec_ref"] = m.get("ec_ref")
            info["ec_ref_eq_0_75"] = (m.get("ec_ref") is not None
                                      and abs(float(m["ec_ref"]) - EC_REF_FIXED) <= 1e-9)
            info["k_ec"] = m.get("k_ec")
            info["n_ec"] = m.get("n_ec")
        else:
            tags[key] = None
            info["cal_tag"] = None
            info["ec_ref_eq_0_75"] = False
        per_arm[key] = info
    if cal_tag:
        for key in per_arm:
            per_arm[key]["cal_tag_ok"] = bool(per_arm[key]["present"]) and tags[key] == cal_tag
        cal_tag_rule = "each of A0_ec/B1_ec/B3_ec_ctp cal_tag == --cal-tag"
    else:
        vals = [tags[k] for k in ("A0_ec", "B1_ec", "B3_ec_ctp")]
        same = (all(per_arm[k]["present"] for k in per_arm)
                and all(v not in (None, "") for v in vals) and len(set(vals)) == 1)
        for key in per_arm:
            per_arm[key]["cal_tag_ok"] = bool(same)
        cal_tag_rule = "no --cal-tag: A0_ec/B1_ec/B3_ec_ctp cal_tag all equal and non-empty"
    cal_tag_all_ok = all(per_arm[k]["cal_tag_ok"] for k in per_arm)
    ec_ref_all_ok = all(per_arm[k]["ec_ref_eq_0_75"] for k in per_arm)
    selection_all_ok = all(per_arm[k]["selection_ok"] for k in per_arm)
    checklist["params"] = {
        "k_ec": k_ec, "n_ec": n_ec, "ec_ref": EC_REF_FIXED, "cal_tag": cal_tag,
        "k_n_match_r4": param_ok,
        "cal_tag_rule": cal_tag_rule,
        "cal_tag_all_ok": cal_tag_all_ok,
        "ec_ref_all_eq_0_75": ec_ref_all_ok,
        "ec_ref_tol": 1e-9,
        "selection_all_cal_tag_or_explicit": selection_all_ok,
        "per_arm": per_arm,
        "pass": bool(param_ok and cal_tag_all_ok and ec_ref_all_ok and selection_all_ok),
    }

    # r5 report-only diagnostics (computed after gates; never read by g2_cal_pass).
    try:
        report["coupling_diagnostics"] = coupling_diagnostics_b1(arms["B1_ec"])
    except Exception as exc:  # diagnostics must never change gate results
        report["coupling_diagnostics"] = {"report_only": True, "gating": False,
                                          "error": "%s: %s" % (type(exc).__name__, exc)}

    # r6: B-iii H=60s pre-registered hard gates (enabled by default, counted in g2_cal_pass).
    try:
        checklist["b3h60_conservation"] = b3h60_conservation_gate(arms["B1_ec"])
    except Exception as exc:
        checklist["b3h60_conservation"] = {"pass": False, "error": "%s: %s" % (type(exc).__name__, exc)}
    try:
        checklist["b3h60_coupling_activation"] = b3h60_coupling_activation_gate(arms["B1_ec"])
    except Exception as exc:
        checklist["b3h60_coupling_activation"] = {"pass": False, "error": "%s: %s" % (type(exc).__name__, exc)}

    report["checklist"] = checklist
    five_pass = all(
        bool((checklist.get(k) or {}).get("pass"))
        for k in ("gate0", "atp_ledger_B1", "A0_ec_control", "B3_dual_factor", "params")
    )
    report["five_existing_gates_pass"] = five_pass
    report["b3h60_hard_gates_enabled"] = True
    report["g2_cal_pass"] = bool(
        five_pass
        and bool((checklist.get("b3h60_conservation") or {}).get("pass"))
        and bool((checklist.get("b3h60_coupling_activation") or {}).get("pass"))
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
    ap.add_argument("--b3-dir", default=None,
                    help="explicit B3_ec_ctp arm dir; else selected by --cal-tag")
    ap.add_argument("--out", default=None)
    ns = ap.parse_args(argv)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "case_id": CASE_ID,
        "signer": SIGNER,
        "phase": ns.phase,
        "written_taipei": "2026-12-28 Asia/Taipei",
        "verifier": "prep_ops/verify_run10_stage2_cal_g2_r6.py",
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
        phase_b2(report, ns.k_ec, ns.n_ec, ns.cal_tag, ns.a0_dir, ns.b1_dir, ns.b3_dir)
        out = Path(ns.out) if ns.out else OUT_DIR / "RUN10_stage2_cal_G2_B2_verify.json"

    report = scrub(report)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("WROTE", out.as_posix(), "sha", sha256_file(out))
    print("G2_CAL_PASS", report["g2_cal_pass"])
    print("CHECKLIST", json.dumps(report.get("checklist"), indent=2, ensure_ascii=False))
    return 0 if report["g2_cal_pass"] else 2


if __name__ == "__main__":
    sys.exit(main())
