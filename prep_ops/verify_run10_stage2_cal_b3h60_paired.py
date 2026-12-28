#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run 10 Stage 2 B-iii H=60s paired control verification: B1_ec(H=60s) vs B1_off(H=60s).

Signer: GrokBot ALife (Andreeva)
Written: 2026-12-28 Asia/Taipei
Case: RUN10-STAGE2-CAL-B3H60-20261228-01

Independent add-only paired verifier (approved by GrokBot 李雅英 2026-12-28 14:46 Asia/Taipei
to be built on the Mac while B1_off(H=60s) runs on the board).
prep_ops/verify_run10_stage2_cal_g2_r6.py and all earlier verifiers/runners are kept untouched.

Purpose: decompose the pure EC coupling effect B1_ec(H=60s) - B1_off(H=60s), because comparing
B1_ec(H=60s) directly with the un-clamped B0_off mixes in the rebound caused by the 60 s cap hold
itself.

Gates (paired_pass = all three True):
  - b1_off_conservation: B1_off coupling_trace_meta.json has
    intervention_mode == "atp_cap_hold_to_adp_pi", intervention_duration_s == 60,
    ledger_conservation_all_ok is True; run10_event_ledger.jsonl has exactly 60 kind == "clamp_step"
    records covering frame_time_s 3840..3899 with no gap and no duplicate; every step has
    adenylate_conserved is True and atp_plus_pi_conserved is True, the adenylate sum
    (M_atp_c + M_adp_c + M_amp_c) and ATP + Pi (M_atp_c + M_pi_c) recomputed independently from
    each step's pre/post snapshots drift by exactly 0, ATP drop == ADP gain == Pi gain == delta
    and M_amp_c unchanged; the kind == "clamp_summary" record has n_frames_in_window == 60,
    all_steps_adenylate_conserved is True, all_steps_pi_ledger_conserved is True and
    max_abs_adenylate_drift == 0.
  - b1_off_uncoupled: B1_off loaded_communicate_proof.json has sha256_match is True and
    coupling_enable / coupling_use_ec / coupling_use_ctp / coupling_use_pi all False;
    coupling_trace_meta.json has n_trace_rows == 0, f_ec_min is None, f_ec_max is None.
  - paired_design_match: both arms seed == 20261219 (every seed source found agrees),
    both intervention_mode == "atp_cap_hold_to_adp_pi", both intervention_duration_s == 60,
    both atp_cap equal (and equal to the clamp_summary atp_cap where present). The t=3839
    pre-intervention M_atp_c and SA_lipid of both arms are recorded with their equality.
  - b1_ec_conservation: the same conservation checks applied to B1_ec, attached for confirmation.

Decomposition (reported as measured, no threshold is applied):
  - window [3840, 3960): SA_lipid at t=3839, 3899, 3959 and dSA_window = SA_lipid(3959) - SA_lipid(3839)
    for both arms, difference ec - off and pct relative to B1_off.
  - key times t = 3839, 3840, 3870, 3899, 3900, 3910, 3929, 3960, 4000, 4200, 5000, 6000, 7200:
    SA_lipid, M_atp_c, M_adp_c, M_pi_c, EC (EC = (M_atp_c + 0.5*M_adp_c)/(M_atp_c + M_adp_c + M_amp_c)
    from counts_1.csv) for both arms and ec - off.
  - end t=7200: SA_lipid, SA_nm2, SA_ptn, M_atp_c, M_pi_c, M_ctp_c, t_cap, t_2xSA,
    cum_delta(3840..3899) for both arms, difference ec - off (absolute and relative pct).
  t_cap = first index where SA_nm2 >= 4*pi*(2.52e-7 m in nm)^2; t_2xSA = first index where
  SA_lipid >= 2*SA_lipid(0) (same definitions as r6 arm_metrics).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from pathlib import Path

SIGNER = "GrokBot ALife (Andreeva)"
WRITTEN = "2026-12-28 Asia/Taipei"
CASE_ID = "RUN10-STAGE2-CAL-B3H60-20261228-01"
VERIFIER = "prep_ops/verify_run10_stage2_cal_b3h60_paired.py"

DEFAULT_B1_EC_DIR = "runs/wcm_run10_stage2_cal/run10_S2cal_B1_ec_7200_20261228_085250"

MODE = "atp_cap_hold_to_adp_pi"
DURATION_S = 60
SEED_EXPECTED = 20261219
START = 3840
END_EXCL = 3900            # clamp frames 3840..3899
PRE_T = 3839
WIN_POINTS = (3839, 3899, 3959)
KEY_TIMES = (3839, 3840, 3870, 3899, 3900, 3910, 3929, 3960, 4000, 4200, 5000, 6000, 7200)
END_T = 7200
RADIUS_2V = 2.52e-7
SA_CAP_NM2 = 4.0 * math.pi * ((RADIUS_2V * 1e9) ** 2)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json(path: Path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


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
    if isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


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


def _dur_eq(v, target):
    return _is_num(v) and float(v) == float(target)


# ----------------------------------------------------------------------
# table loaders (read-only)
def _row_table(path: Path):
    """Row-oriented CSV (first column = name, header row 'Time'). Returns (times, {name: [values]})."""
    if not path.is_file():
        return None, None
    with path.open(newline="") as f:
        rows = list(csv.reader(f))
    if not rows:
        return None, None
    times = []
    for x in rows[0][1:]:
        try:
            times.append(float(x))
        except ValueError:
            times.append(None)
    table = {}
    for r in rows[1:]:
        if r and r[0] not in table:
            table[r[0]] = r[1:]
    return times, table


def _series_at(times, table, name, t):
    if times is None or table is None or name not in table:
        return None
    vals = table[name]
    for j, tt in enumerate(times):
        if tt is not None and tt == float(t):
            if j < len(vals):
                return _num_or_none(vals[j])
            return None
    return None


def _series_index(times, table, name, idx):
    if table is None or name not in table:
        return None
    vals = table[name]
    return _num_or_none(vals[idx]) if idx < len(vals) else None


def _first_ge_index(table, name, thr):
    if table is None or name not in table:
        return None
    for i, x in enumerate(table[name]):
        v = _num_or_none(x)
        if v is not None and v >= thr:
            return i
    return None


class Arm:
    def __init__(self, arm_dir):
        self.dir = Path(arm_dir) if arm_dir else None
        self.exists = self.dir is not None and self.dir.is_dir()
        if self.exists:
            self.meta = _load_json(self.dir / "coupling_trace_meta.json")
            self.proof = _load_json(self.dir / "loaded_communicate_proof.json")
            self.label = _load_json(self.dir / "RUN10_ARM_LABEL.json")
            self.harness = _load_json(self.dir / "harness_metrics.json")
            self.ledger, self.ledger_bad = _read_jsonl(self.dir / "run10_event_ledger.jsonl")
            self.sa_times, self.sa = _row_table(self.dir / "SA_1.csv")
            self.c_times, self.counts = _row_table(self.dir / "counts_1.csv")
        else:
            self.meta = self.proof = self.label = self.harness = None
            self.ledger, self.ledger_bad = None, 0
            self.sa_times = self.sa = self.c_times = self.counts = None
        self.meta = self.meta if isinstance(self.meta, dict) else {}
        self.proof = self.proof if isinstance(self.proof, dict) else {}
        self.label = self.label if isinstance(self.label, dict) else {}
        self.harness = self.harness if isinstance(self.harness, dict) else {}
        self.recs = [e for e in (self.ledger or []) if isinstance(e, dict)]

    def path_str(self):
        return None if self.dir is None else str(self.dir).replace("\\", "/")

    def sa_at(self, name, t):
        return _series_at(self.sa_times, self.sa, name, t)

    def count_at(self, name, t):
        return _series_at(self.c_times, self.counts, name, t)

    def ec_at(self, t):
        atp = self.count_at("M_atp_c", t)
        adp = self.count_at("M_adp_c", t)
        amp = self.count_at("M_amp_c", t)
        if atp is None or adp is None or amp is None:
            return None
        pool = atp + adp + amp
        if pool <= 0:
            return None
        return (atp + 0.5 * adp) / pool

    def t_cap(self):
        return _first_ge_index(self.sa, "SA_nm2", SA_CAP_NM2)

    def t_2xsa(self):
        s0 = _series_index(self.sa_times, self.sa, "SA_lipid", 0)
        if s0 is None:
            return None
        return _first_ge_index(self.sa, "SA_lipid", 2.0 * s0)

    def clamp_steps(self):
        return [e for e in self.recs if e.get("kind") == "clamp_step"]

    def clamp_summaries(self):
        return [e for e in self.recs if e.get("kind") == "clamp_summary"]

    def cum_delta(self):
        steps = self.clamp_steps()
        if not steps:
            return None
        tot = 0.0
        for e in steps:
            d = _num_or_none(e.get("delta"))
            if d is None:
                return None
            tot += d
        return int(tot) if tot == int(tot) else tot

    def seeds(self):
        out = {}
        for name, obj in (("RUN10_ARM_LABEL.json", self.label),
                          ("loaded_communicate_proof.json", self.proof),
                          ("harness_metrics.json", self.harness)):
            if "seed" in obj:
                out[name] = obj.get("seed")
        for e in self.recs:
            if e.get("kind") == "ledger_open" and "seed" in e:
                out["run10_event_ledger.jsonl:ledger_open"] = e.get("seed")
                break
        if "seed" in self.meta:
            out["coupling_trace_meta.json"] = self.meta.get("seed")
        return out

    def atp_caps(self):
        out = {"coupling_trace_meta.json": self.meta.get("atp_cap")}
        summ = self.clamp_summaries()
        if summ:
            out["clamp_summary"] = summ[-1].get("atp_cap")
        steps = self.clamp_steps()
        caps = sorted({e.get("atp_cap") for e in steps if "atp_cap" in e}, key=str)
        if caps:
            out["clamp_step_distinct"] = caps
        return out


# ----------------------------------------------------------------------
def conservation_gate(arm: Arm, gate_name: str, arm_label: str):
    g = {
        "gate": gate_name,
        "arm": arm_label,
        "required": {
            "intervention_mode": MODE,
            "intervention_duration_s": DURATION_S,
            "ledger_conservation_all_ok": True,
            "clamp_step_frames": "3840..3899 exactly once each (60)",
            "per_step": ("adenylate_conserved is True, atp_plus_pi_conserved is True, recomputed adenylate "
                         "drift == 0, recomputed ATP+Pi drift == 0, ATP drop == ADP gain == Pi gain == delta, "
                         "M_amp_c unchanged"),
            "clamp_summary": ("n_frames_in_window == 60, all_steps_adenylate_conserved is True, "
                              "all_steps_pi_ledger_conserved is True, max_abs_adenylate_drift == 0"),
        },
    }
    checks = {}
    if not arm.exists:
        g["error"] = "%s dir missing" % arm_label
        g["checks"] = checks
        g["pass"] = False
        return g
    g["arm_dir"] = arm.path_str()
    meta = arm.meta
    mv = {k: meta.get(k) for k in ("arm_id", "intervention_mode", "intervention_duration_s",
                                   "ledger_conservation_all_ok", "intervention_start_t",
                                   "intervention_end_t", "atp_cap", "atp_cap_basis_pre",
                                   "n_clamp_steps_recorded", "sampling_order")}
    g["meta"] = mv
    checks["meta_present"] = bool(meta)
    checks["meta_intervention_mode_ok"] = mv["intervention_mode"] == MODE
    checks["meta_intervention_duration_s_eq_60"] = _dur_eq(mv["intervention_duration_s"], DURATION_S)
    checks["meta_ledger_conservation_all_ok_is_true"] = mv["ledger_conservation_all_ok"] is True

    ledger_path = arm.dir / "run10_event_ledger.jsonl"
    g["ledger_unparsable_lines"] = arm.ledger_bad
    checks["ledger_present_and_parsable"] = ledger_path.is_file() and arm.ledger is not None and arm.ledger_bad == 0

    steps = arm.clamp_steps()
    summaries = arm.clamp_summaries()
    frames = []
    for e in steps:
        ft = _num_or_none(e.get("frame_time_s"))
        frames.append(None if ft is None else (int(ft) if ft == int(ft) else ft))
    expected = list(range(START, END_EXCL))
    by_frame = {}
    for fr in frames:
        by_frame[fr] = by_frame.get(fr, 0) + 1
    missing = [f for f in expected if by_frame.get(f, 0) == 0]
    duplicated = sorted([f for f, c in by_frame.items() if c > 1], key=lambda x: (x is None, str(x)))
    outside = sorted([f for f in by_frame if f not in expected], key=lambda x: (x is None, str(x)))
    n = DURATION_S
    g["clamp_step"] = {
        "n_records": len(steps),
        "missing_frames": missing,
        "duplicated_frames": duplicated,
        "frames_outside_window": outside,
    }
    checks["clamp_step_count_eq_60"] = len(steps) == n
    checks["clamp_step_frames_3840_3899_complete_no_dup"] = (
        len(steps) == n and not missing and not duplicated and not outside)

    n_ad_flag = n_pi_flag = n_ad_re = n_pi_re = 0
    max_ad = 0.0
    max_pi = 0.0
    flag_fail, recompute_fail, stoich_fail = [], [], []
    cum = 0.0
    cum_ok = True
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
            flag_fail.append(fr)
        ad_ok = ad_pre is not None and ad_post is not None and (ad_post - ad_pre) == 0
        pi_ok = pi_pre is not None and pi_post is not None and (pi_post - pi_pre) == 0
        if ad_pre is not None and ad_post is not None:
            max_ad = max(max_ad, abs(ad_post - ad_pre))
        if pi_pre is not None and pi_post is not None:
            max_pi = max(max_pi, abs(pi_post - pi_pre))
        n_ad_re += 1 if ad_ok else 0
        n_pi_re += 1 if pi_ok else 0
        if not (ad_ok and pi_ok):
            recompute_fail.append(fr)
        try:
            delta = _num_or_none(e.get("delta"))
            st_ok = (delta is not None
                     and pre["M_atp_c"] - post["M_atp_c"] == delta
                     and post["M_adp_c"] - pre["M_adp_c"] == delta
                     and post["M_pi_c"] - pre["M_pi_c"] == delta
                     and post.get("M_amp_c") == pre.get("M_amp_c")
                     and pre.get("M_amp_c") is not None)
        except (KeyError, TypeError):
            st_ok = False
        if not st_ok:
            stoich_fail.append(fr)
        d = _num_or_none(e.get("delta"))
        if d is None:
            cum_ok = False
        else:
            cum += d
    g["clamp_step"].update({
        "n_adenylate_conserved_flag_true": n_ad_flag,
        "n_atp_plus_pi_conserved_flag_true": n_pi_flag,
        "n_recomputed_adenylate_drift_zero": n_ad_re,
        "n_recomputed_atp_plus_pi_drift_zero": n_pi_re,
        "max_abs_recomputed_adenylate_drift": max_ad if steps else None,
        "max_abs_recomputed_atp_plus_pi_drift": max_pi if steps else None,
        "flag_fail_frames": flag_fail,
        "recompute_fail_frames": recompute_fail,
        "stoichiometry_fail_frames": stoich_fail,
        "cum_delta_sum_of_steps": (int(cum) if cum == int(cum) else cum) if (steps and cum_ok) else None,
        "recompute_method": ("adenylate = M_atp_c + M_adp_c + M_amp_c and ATP+Pi = M_atp_c + M_pi_c "
                             "recomputed from each clamp_step pre/post snapshot; drift must be exactly 0"),
    })
    checks["all_steps_flags_conserved"] = len(steps) == n and n_ad_flag == n and n_pi_flag == n
    checks["all_steps_recomputed_adenylate_drift_zero"] = len(steps) == n and n_ad_re == n
    checks["all_steps_recomputed_atp_plus_pi_drift_zero"] = len(steps) == n and n_pi_re == n
    checks["all_steps_stoichiometry_ok"] = len(steps) == n and not stoich_fail

    g["clamp_summary"] = {"n_records": len(summaries)}
    if summaries:
        s = summaries[-1]
        sv = {k: s.get(k) for k in ("arm_id", "n_frames_in_window", "n_frames_recorded", "window_frames_complete",
                                    "all_steps_adenylate_conserved", "all_steps_pi_ledger_conserved",
                                    "all_steps_stoichiometry_ok", "max_abs_adenylate_drift",
                                    "ledger_conservation_all_ok", "H", "intervention_mode", "atp_cap",
                                    "cum_delta", "start_frame", "end_frame")}
        g["clamp_summary"].update(sv)
        checks["summary_present"] = True
        checks["summary_n_frames_in_window_eq_60"] = (
            isinstance(sv["n_frames_in_window"], int) and not isinstance(sv["n_frames_in_window"], bool)
            and sv["n_frames_in_window"] == n)
        checks["summary_all_steps_adenylate_conserved_is_true"] = sv["all_steps_adenylate_conserved"] is True
        checks["summary_all_steps_pi_ledger_conserved_is_true"] = sv["all_steps_pi_ledger_conserved"] is True
        md = sv["max_abs_adenylate_drift"]
        checks["summary_max_abs_adenylate_drift_eq_0"] = _is_num(md) and md == 0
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


def uncoupled_gate(arm: Arm):
    g = {
        "gate": "b1_off_uncoupled",
        "arm": "B1_off",
        "required": {
            "loaded_communicate_proof.json": ("sha256_match is True, coupling_enable is False, "
                                              "coupling_use_ec is False, coupling_use_ctp is False, "
                                              "coupling_use_pi is False"),
            "coupling_trace_meta.json": "n_trace_rows == 0, f_ec_min is None, f_ec_max is None",
        },
    }
    checks = {}
    if not arm.exists:
        g["error"] = "B1_off dir missing"
        g["checks"] = checks
        g["pass"] = False
        return g
    g["arm_dir"] = arm.path_str()
    p = arm.proof
    pv = {k: p.get(k) for k in ("arm_id", "sha256_match", "coupling_enable", "coupling_use_ec",
                                "coupling_use_ctp", "coupling_use_pi")}
    g["loaded_communicate_proof"] = pv
    checks["proof_present"] = bool(p)
    checks["proof_sha256_match_is_true"] = pv["sha256_match"] is True
    for k in ("coupling_enable", "coupling_use_ec", "coupling_use_ctp", "coupling_use_pi"):
        checks["proof_%s_is_false" % k] = pv[k] is False
    m = arm.meta
    mv = {k: m.get(k) for k in ("arm_id", "coupling_enable", "coupling_use_ec", "coupling_use_ctp",
                                "coupling_use_pi", "n_trace_rows", "f_ec_min", "f_ec_max")}
    g["coupling_trace_meta"] = mv
    checks["meta_present"] = bool(m)
    ntr = mv["n_trace_rows"]
    checks["meta_n_trace_rows_eq_0"] = isinstance(ntr, int) and not isinstance(ntr, bool) and ntr == 0
    checks["meta_f_ec_min_is_none"] = "f_ec_min" in m and m.get("f_ec_min") is None
    checks["meta_f_ec_max_is_none"] = "f_ec_max" in m and m.get("f_ec_max") is None
    # recorded only (not gated): meta coupling switches and trace csv data rows
    trace_csv = arm.dir / "coupling_trace.csv"
    if trace_csv.is_file():
        with trace_csv.open(newline="") as f:
            rows = [r for r in csv.reader(f) if r]
        g["coupling_trace_csv_data_rows_recorded"] = max(len(rows) - 1, 0) if rows else 0
    else:
        g["coupling_trace_csv_data_rows_recorded"] = None
    g["checks"] = checks
    g["failed_checks"] = sorted(k for k, v in checks.items() if not v)
    g["pass"] = bool(checks) and all(checks.values())
    return g


def _seed_int(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, str) and v.strip().isdigit():
        return int(v.strip())
    return None


def design_gate(ec: Arm, off: Arm):
    g = {
        "gate": "paired_design_match",
        "required": {
            "seed": "both arms seed == %d in every seed source found" % SEED_EXPECTED,
            "intervention_mode": "both arms == %s" % MODE,
            "intervention_duration_s": "both arms == %d" % DURATION_S,
            "atp_cap": "both arms equal (meta), and consistent with clamp_summary atp_cap",
        },
    }
    checks = {}
    if not ec.exists or not off.exists:
        g["error"] = "arm dir missing (B1_ec exists=%s, B1_off exists=%s)" % (ec.exists, off.exists)
        g["checks"] = checks
        g["pass"] = False
        return g
    info = {}
    for name, arm in (("B1_ec", ec), ("B1_off", off)):
        seeds = arm.seeds()
        caps = arm.atp_caps()
        info[name] = {
            "arm_dir": arm.path_str(),
            "arm_id_label": arm.label.get("arm_id"),
            "arm_id_meta": arm.meta.get("arm_id"),
            "seeds": seeds,
            "intervention_mode": arm.meta.get("intervention_mode"),
            "intervention_duration_s": arm.meta.get("intervention_duration_s"),
            "atp_cap": caps,
            "atp_cap_basis_pre": arm.meta.get("atp_cap_basis_pre"),
            "cal_tag": arm.meta.get("cal_tag"),
        }
        checks["%s_seed_sources_found" % name] = len(seeds) > 0
        checks["%s_seed_eq_%d" % (name, SEED_EXPECTED)] = (
            len(seeds) > 0 and all(_seed_int(v) == SEED_EXPECTED for v in seeds.values()))
        checks["%s_intervention_mode_ok" % name] = arm.meta.get("intervention_mode") == MODE
        checks["%s_intervention_duration_s_eq_60" % name] = _dur_eq(arm.meta.get("intervention_duration_s"), DURATION_S)
    g["arms"] = info
    cap_ec = ec.meta.get("atp_cap")
    cap_off = off.meta.get("atp_cap")
    checks["atp_cap_both_present"] = _is_num(cap_ec) and _is_num(cap_off)
    checks["atp_cap_equal"] = _is_num(cap_ec) and _is_num(cap_off) and cap_ec == cap_off
    for name, arm, cap in (("B1_ec", ec, cap_ec), ("B1_off", off, cap_off)):
        summ = arm.clamp_summaries()
        scap = summ[-1].get("atp_cap") if summ else None
        info[name]["atp_cap_summary_matches_meta"] = (scap is not None and scap == cap)
    checks["atp_cap_summary_matches_meta_both"] = (info["B1_ec"]["atp_cap_summary_matches_meta"]
                                                  and info["B1_off"]["atp_cap_summary_matches_meta"])
    pre = {}
    for key, getter in (("M_atp_c", lambda a: a.count_at("M_atp_c", PRE_T)),
                        ("SA_lipid", lambda a: a.sa_at("SA_lipid", PRE_T))):
        a = getter(ec)
        b = getter(off)
        pre[key] = {
            "t": PRE_T,
            "B1_ec": a,
            "B1_off": b,
            "equal": (a is not None and b is not None and a == b),
            "diff_ec_minus_off": (a - b) if (a is not None and b is not None) else None,
        }
    pre["atp_cap"] = {"B1_ec": cap_ec, "B1_off": cap_off,
                      "equal": bool(checks["atp_cap_equal"])}
    pre["note"] = "recorded pre-intervention (t=3839) consistency; equality is reported, not gated"
    g["pre_intervention_consistency"] = pre
    g["checks"] = checks
    g["failed_checks"] = sorted(k for k, v in checks.items() if not v)
    g["pass"] = bool(checks) and all(checks.values())
    return g


# ----------------------------------------------------------------------
def _pair(a, b):
    d = (a - b) if (_is_num(a) and _is_num(b)) else None
    pct = None
    if d is not None and b != 0:
        pct = d / b * 100.0
    return {"B1_ec": a, "B1_off": b, "diff_ec_minus_off": d, "pct_vs_B1_off": pct}


def decomposition(ec: Arm, off: Arm):
    out = {
        "definition": "pure EC coupling effect = B1_ec(H=60s) - B1_off(H=60s); pct = diff / B1_off * 100",
        "threshold_applied": False,
    }
    win = {"window": "[3840, 3960) intervention + MA tail", "SA_lipid": {}}
    for t in WIN_POINTS:
        win["SA_lipid"]["t%d" % t] = _pair(ec.sa_at("SA_lipid", t), off.sa_at("SA_lipid", t))
    def dwin(a):
        x = a.sa_at("SA_lipid", 3959)
        y = a.sa_at("SA_lipid", 3839)
        return (x - y) if (x is not None and y is not None) else None
    win["dSA_window_SA3959_minus_SA3839"] = _pair(dwin(ec), dwin(off))
    out["window"] = win

    kt = []
    for t in KEY_TIMES:
        row = {"t": t}
        row["SA_lipid"] = _pair(ec.sa_at("SA_lipid", t), off.sa_at("SA_lipid", t))
        for sp in ("M_atp_c", "M_adp_c", "M_pi_c"):
            row[sp] = _pair(ec.count_at(sp, t), off.count_at(sp, t))
        row["EC"] = _pair(ec.ec_at(t), off.ec_at(t))
        kt.append(row)
    out["key_times"] = kt

    end = {"t": END_T}
    for name in ("SA_lipid", "SA_nm2", "SA_ptn"):
        end[name] = _pair(ec.sa_at(name, END_T), off.sa_at(name, END_T))
    for sp in ("M_atp_c", "M_pi_c", "M_ctp_c"):
        end[sp] = _pair(ec.count_at(sp, END_T), off.count_at(sp, END_T))
    end["t_cap"] = _pair(ec.t_cap(), off.t_cap())
    end["t_2xSA"] = _pair(ec.t_2xsa(), off.t_2xsa())
    cd = {}
    for name, arm in (("B1_ec", ec), ("B1_off", off)):
        summ = arm.clamp_summaries()
        cd[name] = {"sum_of_clamp_step_delta": arm.cum_delta(),
                    "clamp_summary_cum_delta": summ[-1].get("cum_delta") if summ else None}
    pair_cd = _pair(cd["B1_ec"]["sum_of_clamp_step_delta"], cd["B1_off"]["sum_of_clamp_step_delta"])
    pair_cd["sources"] = cd
    end["cum_delta_3840_3899"] = pair_cd
    out["end_t7200"] = end
    return out


def scrub(obj):
    if isinstance(obj, dict):
        return {k: scrub(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [scrub(x) for x in obj]
    if isinstance(obj, str):
        users = "/" + "Users" + "/"
        home = "/" + "home" + "/"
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
                while b < len(s) and (not s[b].isspace()) and s[b] not in "\"'":
                    b += 1
                parts.append("[ABS_PATH]")
                idx = b
            s = "".join(parts)
        return s
    return obj


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run 10 Stage 2 B-iii H=60s paired B1_ec vs B1_off verifier")
    ap.add_argument("--b1-ec-dir", default=DEFAULT_B1_EC_DIR,
                    help="B1_ec(H=60s) arm dir (default: %(default)s)")
    ap.add_argument("--b1-off-dir", required=True, help="B1_off(H=60s) arm dir (required)")
    ap.add_argument("--out", default=None, help="JSON output path (refuses to overwrite an existing file)")
    ns = ap.parse_args(argv)

    ec = Arm(ns.b1_ec_dir)
    off = Arm(ns.b1_off_dir)
    g_off_cons = conservation_gate(off, "b1_off_conservation", "B1_off")
    g_off_unc = uncoupled_gate(off)
    g_design = design_gate(ec, off)
    g_ec_cons = conservation_gate(ec, "b1_ec_conservation", "B1_ec")
    paired_pass = bool(g_off_cons.get("pass") and g_off_unc.get("pass") and g_design.get("pass"))

    report = {
        "case_id": CASE_ID,
        "signer": SIGNER,
        "written_taipei": WRITTEN,
        "verifier": VERIFIER,
        "inputs": {"b1_ec_dir": ec.path_str(), "b1_off_dir": off.path_str()},
        "gates": {
            "b1_off_conservation": g_off_cons,
            "b1_off_uncoupled": g_off_unc,
            "paired_design_match": g_design,
            "b1_ec_conservation": g_ec_cons,
        },
        "checklist": {
            "b1_off_conservation": bool(g_off_cons.get("pass")),
            "b1_off_uncoupled": bool(g_off_unc.get("pass")),
            "paired_design_match": bool(g_design.get("pass")),
            "b1_ec_conservation": bool(g_ec_cons.get("pass")),
        },
        "paired_pass": paired_pass,
        "paired_pass_definition": ("b1_off_conservation AND b1_off_uncoupled AND paired_design_match; "
                                   "b1_ec_conservation attached for confirmation"),
        "decomposition_B1_ec_minus_B1_off": decomposition(ec, off) if (ec.exists and off.exists) else None,
    }
    report = scrub(report)
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if ns.out:
        out = Path(ns.out)
        if out.exists():
            sys.stderr.write("REFUSE: --out already exists (add-only): %s\n" % out.as_posix())
            return 3
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "x", encoding="utf-8") as f:
            f.write(text)
        print("WROTE", out.as_posix(), "sha", sha256_file(out))
    else:
        sys.stdout.write(text)
    print("PAIRED_PASS", report["paired_pass"])
    print("CHECKLIST", json.dumps(report["checklist"], ensure_ascii=False))
    return 0 if paired_pass else 2


if __name__ == "__main__":
    sys.exit(main())
