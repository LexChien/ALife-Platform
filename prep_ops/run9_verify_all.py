#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run 9 A/B paired suite - Mac-only post-run verifier (RUN9-DESIGN-20261219-01).

Signer: GrokBot ALife (Andreeva)
Written: 2026-12-19 Asia/Taipei (+0800)
Status: DRAFT for sign-off by GrokBot 李雅英 and Codex ALife.

Mac only. Reads sealed arm directories copied from the board to the Mac after the suite finishes.
Never runs on the board and never writes into any arm directory; the report goes to --out
(a new file, refused if it already exists).

Pairing:
  Group A (seed 20261207): A1, A2, A3 vs official control Run 8-C
      (run_8C_7200_c20261207_locusnum_fix_20261213_201213_9db4a6e7).
  Group B (seed 20261219): B1, B2, B3 vs Run 9-B0 (new-seed no-event control).
  Historical Run 7 Control is never used as a control (refused if a path names it).

Checks per arm: SEAL_SHA256.txt, loaded_communicate_proof.json (59abfe4a...32126), exit code,
harness_metrics seed/sim_time, intervention ledger.
ATP arms (A1, B1): pre-event pairing gate t=0..3839 s on counts_1/SA_1/Flux_1; early rebound window
t=3840..3850 (focus 3842); final 10-min window t=6601..7200; 60 s trailing MA recovery
(EC abs diff <= 0.08 and ATP rel diff <= 0.30, 60 consecutive points, run7_criteria rules).
Python 3.7 compatible; standard library only.
v2 2026-12-19: every paired comparison checks BOTH sides independently against the expected complete
time grid (Codex ALife 07:21 finding); shared missing timestamps make exact_match/pair_gate_pass False.
v3 2026-12-19 (Codex ALife 07:50 findings):
  1) pair_gate_pass requires paired control integrity (controls[paired_control]["ok"]) in addition to
     arm integrity_ok and exact_match (so B0 seal/proof/metrics/ledger failure fails B1 pair_gate_pass).
  2) check_ledger(atp_halving) enforces halving_consistent (ATP floor-halving and ADP/Pi conservation)
     and single apply record inside ledger["ok"], propagating to integrity_ok and pair_gate_pass.
  3) atp_windows gates early_window_complete, final_10min_window.window_complete, and
     recovery_60s_MA.recovery_evaluable on the full 3-file pair_grid (counts_1, SA_1, Flux_1).
"""
from __future__ import print_function

import argparse
import csv
import datetime
import hashlib
import json
import os
import sys
from pathlib import Path


def _alife_load_dotenv():
    """Load KEY=VALUE lines from the repo-root .env (local, untracked) without overriding existing variables."""
    env_file = Path(__file__).resolve().parent.parent / ".env"
    try:
        lines = env_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


_alife_load_dotenv()

CASE_ID = "RUN9-DESIGN-20261219-01"
SIGNER = "GrokBot ALife (Andreeva)"
COMM8C_SHA = "59abfe4a38ce4869c1f034b5e3ba122dff10a801bf5955a3493241e175532126"
RUN8C_NAME = "run_8C_7200_c20261207_locusnum_fix_20261213_201213_9db4a6e7"
RUN8C_SHA = {
    "counts_1.csv": "3a70e1ea9dfd43be2a8919b336f34dda886befbb27c0bad227a2a72ee71b870e",
    "SA_1.csv": "1f0ea9a1d8de491bf66532529daf4778e38c255346c11fc9b8a27285c9be5ba3",
    "Flux_1.csv": "c7882352deaf4f8a5019ff4eafac8086596be8e1e9db251fc8abeebb4c606f4d",
}
RUN7_CONTROL_MARK = "run_7_pair_c20261207_e20261235_control"
DEFAULT_PROJECT = Path(os.environ.get("ALIFE_MAC_ROOT") or Path(__file__).resolve().parent.parent)
DEFAULT_RUN8C = DEFAULT_PROJECT / "log/2026-12-19/observe_fill_stage_0025/root/runs/wcm_run8C_7200" / RUN8C_NAME

ARMS = {
    "A1": ("run9_A1_atp_halving_7200", 20261207, "atp_halving", "8C"),
    "A2": ("run9_A2_pi_clamp_7200", 20261207, "pi_clamp", "8C"),
    "A3": ("run9_A3_ctps2_kcat_7200", 20261207, "ctps2_kcat", "8C"),
    "B0": ("run9_B0_control_7200", 20261219, "none", None),
    "B1": ("run9_B1_atp_halving_7200", 20261219, "atp_halving", "B0"),
    "B2": ("run9_B2_pi_clamp_7200", 20261219, "pi_clamp", "B0"),
    "B3": ("run9_B3_ctps2_kcat_7200", 20261219, "ctps2_kcat", "B0"),
}
FILES3 = ("counts_1.csv", "SA_1.csv", "Flux_1.csv")
NA = 6.022e23
TAIPEI_TZ = datetime.timezone(datetime.timedelta(hours=8))


def sha256_file(path):
    h = hashlib.sha256()
    with open(str(path), "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def refuse_run7(path):
    if RUN7_CONTROL_MARK in str(path):
        raise SystemExit("REFUSED: %s is the historical Run 7 Control, which is isolated from Run 9." % path)


def verify_seal(arm_dir):
    seal = Path(arm_dir) / "SEAL_SHA256.txt"
    if not seal.is_file():
        return {"ok": False, "reason": "SEAL_SHA256.txt missing"}
    bad, n = [], 0
    listed = set()
    for line in seal.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, rel = line.split("  ", 1)
        listed.add(rel)
        n += 1
        p = Path(arm_dir) / rel
        if not p.is_file():
            bad.append({"file": rel, "reason": "missing"})
        elif sha256_file(p) != digest:
            bad.append({"file": rel, "reason": "sha mismatch"})
    extra = []
    for root, dirs, files in os.walk(str(arm_dir)):
        for f in files:
            rel = (Path(root) / f).relative_to(arm_dir).as_posix()
            if rel != "SEAL_SHA256.txt" and rel not in listed:
                extra.append(rel)
    return {"ok": not bad and not extra, "entries": n, "bad": bad, "unsealed_extra_files": sorted(extra)}


def check_proof(arm_dir, arm_id):
    p = Path(arm_dir) / "loaded_communicate_proof.json"
    if not p.is_file():
        return {"ok": False, "reason": "loaded_communicate_proof.json missing"}
    d = json.loads(p.read_text(encoding="utf-8"))
    ok = (d.get("sha256") == COMM8C_SHA and d.get("sha256_match") is True and d.get("has_locusNum_fix") is True
          and str(d.get("realpath", "")).endswith("communicate_run8C.py") and d.get("arm_id") == arm_id)
    return {"ok": ok, "sha256": d.get("sha256"), "realpath": d.get("realpath"), "arm_id": d.get("arm_id"),
            "PYTHONHASHSEED": d.get("PYTHONHASHSEED")}


def check_metrics(arm_dir, seed):
    out = {}
    mp = Path(arm_dir) / "harness_metrics.json"
    if mp.is_file():
        m = json.loads(mp.read_text(encoding="utf-8"))
        out.update(seed=m.get("seed"), sim_time_s=m.get("sim_time_s"), returncode=m.get("returncode"),
                   aborted_by_harness=m.get("aborted_by_harness"), wall_s=m.get("wall_s"),
                   peak_tree_rss_MiB=m.get("peak_tree_rss_MiB"))
    ep = Path(arm_dir) / "runner_exitcode.txt"
    out["runner_exitcode"] = ep.read_text(encoding="utf-8").strip() if ep.is_file() else None
    out["ok"] = (out.get("seed") == seed and float(out.get("sim_time_s") or 0) == 7200.0
                 and out.get("returncode") == 0 and out.get("aborted_by_harness") is None
                 and out["runner_exitcode"] == "0")
    return out


class Wide(object):
    """Wide CSV: first column row name, header 'Time',<t>...; values keyed by integer second."""

    def __init__(self, path):
        self.path = Path(path)
        self.times = []
        self.rows = {}
        self.raw = {}
        self.header0 = None
        self.header_times = []      # raw header timestamps as floats, in file order (duplicates kept)
        self.bad_header_cells = []
        self.dup_row_names = []
        self.bad_row_lengths = []   # rows whose cell count differs from the header
        with open(str(path), "r", newline="") as fh:
            rd = csv.reader(fh)
            header = next(rd)
            self.header0 = header[0] if header else None
            for x in header[1:]:
                try:
                    self.header_times.append(float(x))
                except ValueError:
                    self.bad_header_cells.append(x)
            self.times = [int(round(v)) for v in self.header_times]
            seen = set()
            for row in rd:
                if not row:
                    continue
                name = row[0]
                if name in seen:
                    self.dup_row_names.append(name)
                seen.add(name)
                if len(row) != len(header):
                    self.bad_row_lengths.append(name)
                vals, raws = {}, {}
                for t, v in zip(self.times, row[1:]):
                    raws[t] = v
                    try:
                        vals[t] = float(v)
                    except ValueError:
                        vals[t] = None
                self.rows[name] = vals
                self.raw[name] = raws

    def get(self, name, t):
        return self.rows.get(name, {}).get(t)


def load_run(d):
    return dict((f, Wide(Path(d) / f)) for f in FILES3)


# Expected time grids verified on the real Run 8-C CSVs (Mac, 2026-12-19 07:23 Asia/Taipei):
#   counts_1.csv: header 'Time', t = 0..7200 step 1 -> 7201 time columns, 6898 data rows
#   SA_1.csv:     header 'Time', t = 0..7200 step 1 -> 7201 time columns, 5 data rows
#   Flux_1.csv:   header 'Time', t = 1..7200 step 1 -> 7200 time columns, 175 data rows
EXPECTED_GRID = {
    "counts_1.csv": {"start": 0, "end": 7200, "step": 1, "n_times": 7201, "n_rows": 6898},
    "SA_1.csv": {"start": 0, "end": 7200, "step": 1, "n_times": 7201, "n_rows": 5},
    "Flux_1.csv": {"start": 1, "end": 7200, "step": 1, "n_times": 7200, "n_rows": 175},
}


def expected_times(fname):
    g = EXPECTED_GRID[fname]
    return list(range(g["start"], g["end"] + 1, g["step"]))


def grid_check(w, fname):
    """Check one side against the expected COMPLETE time grid of the file."""
    g = EXPECTED_GRID[fname]
    exp = expected_times(fname)
    exp_set = set(exp)
    ints = []
    non_integer = []
    for v in w.header_times:
        if float(v).is_integer():
            ints.append(int(v))
        else:
            non_integer.append(v)
    present = set(ints)
    counts = {}
    for t in ints:
        counts[t] = counts.get(t, 0) + 1
    missing = [t for t in exp if t not in present]
    dups = sorted(t for t, c in counts.items() if c > 1)
    unexpected = sorted(t for t in present if t not in exp_set)
    n_rows = len(w.raw)
    ok = (w.header0 == "Time" and not missing and not dups and not unexpected and not non_integer
          and not w.bad_header_cells and len(w.header_times) == g["n_times"] and n_rows == g["n_rows"]
          and not w.dup_row_names and not w.bad_row_lengths)
    return {"header0": w.header0, "n_time_columns": len(w.header_times), "expected_n_time_columns": g["n_times"],
            "n_rows": n_rows, "expected_n_rows": g["n_rows"], "missing_times": missing,
            "duplicate_times": dups, "unexpected_times": unexpected, "non_integer_times": non_integer,
            "bad_header_cells": list(w.bad_header_cells), "duplicate_row_names": list(w.dup_row_names),
            "bad_row_lengths": list(w.bad_row_lengths), "grid_ok": bool(ok)}


def pair_grid(arm_run, ctl_run, t_from=None, t_to=None):
    """Grid completeness of BOTH sides for all three files. Each side is checked independently against
    the expected grid; a timestamp missing on BOTH sides is still reported (shared_missing_times)."""
    out = {}
    complete = True
    for f in FILES3:
        ca, cb = grid_check(ctl_run[f], f), grid_check(arm_run[f], f)
        cm, am = set(ca["missing_times"]), set(cb["missing_times"])
        if t_from is not None:
            cm = set(t for t in cm if t_from <= t <= t_to)
            am = set(t for t in am if t_from <= t <= t_to)
        fok = ca["grid_ok"] and cb["grid_ok"]
        complete = complete and fok
        out[f] = {"control_missing_times": sorted(cm), "arm_missing_times": sorted(am),
                  "shared_missing_times": sorted(cm & am),
                  "control_duplicate_times": ca["duplicate_times"], "arm_duplicate_times": cb["duplicate_times"],
                  "control_grid": ca, "arm_grid": cb, "time_grid_complete": bool(fok)}
    out["time_grid_complete"] = bool(complete)
    return out


def compare_window(a, b, t_from, t_to):
    """Cell-by-cell raw-text comparison of all three files for t in [t_from, t_to].
    v2: identical/exact_match can be True only if BOTH sides have the complete expected time grid."""
    res = {}
    all_ok = True
    grid = pair_grid(a, b)
    for f in FILES3:
        diffs, missing, compared = 0, 0, 0
        first = None
        names = sorted(set(a[f].raw.keys()) | set(b[f].raw.keys()))
        if set(a[f].raw.keys()) != set(b[f].raw.keys()):
            first = {"reason": "row names differ"}
        exp_win = [t for t in expected_times(f) if t_from <= t <= t_to]
        for t in exp_win:
            for nm in names:
                x = a[f].raw.get(nm, {}).get(t)
                y = b[f].raw.get(nm, {}).get(t)
                if x is None or y is None:
                    missing += 1
                    if first is None:
                        first = {"row": nm, "t": t, "arm": x, "control": y}
                    continue
                compared += 1
                if x != y:
                    diffs += 1
                    if first is None:
                        first = {"row": nm, "t": t, "arm": x, "control": y}
        gok = grid[f]["time_grid_complete"]
        ok = (diffs == 0 and missing == 0 and not (first and "reason" in first) and (compared > 0 or not exp_win) and gok)  # Flux_1.csv has no t=0
        all_ok = all_ok and ok
        res[f] = {"cells_compared": compared, "cells_different": diffs, "cells_missing": missing,
                  "first_difference": first, "expected_points_in_window": len(exp_win),
                  "control_missing_times": grid[f]["control_missing_times"],
                  "arm_missing_times": grid[f]["arm_missing_times"],
                  "shared_missing_times": grid[f]["shared_missing_times"],
                  "control_duplicate_times": grid[f]["control_duplicate_times"],
                  "arm_duplicate_times": grid[f]["arm_duplicate_times"],
                  "time_grid_complete": gok, "identical": ok, "exact_match": ok}
    grid_ok = grid["time_grid_complete"]
    res["time_grid_complete"] = grid_ok
    res["identical"] = bool(all_ok and grid_ok)
    res["exact_match"] = bool(all_ok and grid_ok)
    res["window"] = "t=%d..%d" % (t_from, t_to)
    res["verdict"] = "EXACT_MATCH" if res["exact_match"] else ("TIME_GRID_INCOMPLETE" if not grid_ok else "DIFFERENT")
    return res


def ec_series(counts):
    atp, adp, amp = counts.rows["M_atp_c"], counts.rows["M_adp_c"], counts.rows["M_amp_c"]
    out = {}
    for t in counts.times:
        den = atp[t] + adp[t] + amp[t]
        out[t] = (atp[t] + 0.5 * adp[t]) / den if den else None
    return out


def trailing_mean(series, t, w=60):
    if t < w - 1:
        return None
    vals = [series.get(k) for k in range(t - w + 1, t + 1)]
    if any(v is None for v in vals):
        return None
    return sum(vals) / float(w)


def atp_windows(arm, ctl):
    a_atp = arm["counts_1.csv"].rows["M_atp_c"]
    c_atp = ctl["counts_1.csv"].rows["M_atp_c"]
    early = []
    for t in range(3840, 3851):
        av, cv = a_atp.get(t), c_atp.get(t)
        rel = (av - cv) / cv * 100.0 if (av is not None and cv) else None
        early.append({"t": t, "arm_atp": av, "control_atp": cv, "rel_diff_pct": None if rel is None else round(rel, 4)})
    focus = [e for e in early if e["t"] == 3842][0]
    n_below, rels, n = 0, [], 0
    for t in range(6601, 7201):
        av, cv = a_atp.get(t), c_atp.get(t)
        if av is None or not cv:
            continue
        n += 1
        if av < cv:
            n_below += 1
        rels.append((av - cv) / cv * 100.0)
    final = {"window": "t=6601..7200", "points": n, "points_below_control": n_below,
             "fraction_below_control": (n_below / float(n)) if n else None,
             "mean_rel_diff_pct": (sum(rels) / len(rels)) if rels else None,
             "registered_run7_pattern": "600/600 below control, mean about -17.16% (historical Run 7, reference only)"}
    # recovery: run7 optimal_range paired 60 s trailing means, from t=3840 onward
    a_ec, c_ec = ec_series(arm["counts_1.csv"]), ec_series(ctl["counts_1.csv"])
    run, first_ok, recovered_at, n_ok, n_eval = 0, None, None, 0, 0
    for t in range(3840, 7201):
        ea, ec_, aa, ac = trailing_mean(a_ec, t), trailing_mean(c_ec, t), trailing_mean(a_atp, t), trailing_mean(c_atp, t)
        if None in (ea, ec_, aa, ac) or ac == 0:
            run = 0
            continue
        n_eval += 1
        ok = abs(ea - ec_) <= 0.08 and abs(aa - ac) / abs(ac) <= 0.30
        if ok:
            n_ok += 1
            run += 1
            if run >= 60 and recovered_at is None:
                first_ok = t - 59
                recovered_at = t
        else:
            run = 0
    rec = {"rule": "60 s trailing inclusive MA; |EC_arm-EC_ctl| <= 0.08 AND |ATP_arm-ATP_ctl|/ATP_ctl <= 0.30; "
                   "60 consecutive points (run7_criteria confirm_consecutive_points=60)",
           "points_evaluated": n_eval, "points_within_range": n_ok,
           "first_confirmed_window_start_s": first_ok, "confirmed_at_s": recovered_at,
           "recovered": recovered_at is not None}
    early_grid = pair_grid(arm, ctl, 3840, 3850)
    final_grid = pair_grid(arm, ctl, 6601, 7200)
    full_grid = pair_grid(arm, ctl)
    all_files_grid_ok = bool(full_grid["time_grid_complete"])
    early_complete = bool(early_grid["time_grid_complete"] and all(
        e["arm_atp"] is not None and e["control_atp"] is not None for e in early))
    final_complete = bool(final_grid["time_grid_complete"] and n == 600)
    final["points_expected"] = 600
    final["time_grid"] = final_grid
    final["time_grid_complete"] = bool(final_grid["time_grid_complete"])
    final["window_complete"] = bool(final_complete)
    if not final_complete:
        final["note"] = "TIME_GRID_INCOMPLETE: statistics are not valid for judgement"
    rec["time_grid_complete"] = all_files_grid_ok
    rec["recovery_evaluable"] = bool(all_files_grid_ok)
    if not rec["recovery_evaluable"]:
        rec["note"] = "TIME_GRID_INCOMPLETE: recovery judgement is not valid"
    return {"time_grid_full_run": full_grid,
            "time_grid_complete": all_files_grid_ok,
            "early_window_time_grid": early_grid,
            "early_window_complete": bool(early_complete),
            "early_rebound_window_t3840_3850": early,
            "focus_t3842": focus,
            "focus_t3842_above_control": (focus["rel_diff_pct"] is not None and focus["rel_diff_pct"] > 0),
            "final_10min_window": final, "recovery_60s_MA": rec}


def series_stats(arm_vals, ctl_vals, times):
    rels, below = [], 0
    for t in times:
        a, c = arm_vals.get(t), ctl_vals.get(t)
        if a is None or not c:
            continue
        rels.append((a - c) / c * 100.0)
        if a < c:
            below += 1
    if not rels:
        return None
    return {"points": len(rels), "mean_rel_diff_pct": round(sum(rels) / len(rels), 4),
            "min_rel_diff_pct": round(min(rels), 4), "max_rel_diff_pct": round(max(rels), 4),
            "fraction_below_control": round(below / float(len(rels)), 4)}


def conc_mM(run, row, t):
    v = run["counts_1.csv"].get(row, t)
    vol = run["SA_1.csv"].get("volume_L", t)
    if v is None or not vol:
        return None
    return v * 1000.0 / (NA * vol)


def intervention_compare(kind, arm, ctl):
    times = list(range(0, 7201))
    out = {"window": "t=0..7200"}
    g = pair_grid(arm, ctl)
    out["time_grid"] = g
    out["time_grid_complete"] = g["time_grid_complete"]
    out["window_complete"] = g["time_grid_complete"]
    if not g["time_grid_complete"]:
        out["note"] = "TIME_GRID_INCOMPLETE: statistics are not valid for judgement"
    for row in ("M_atp_c", "M_adp_c", "M_amp_c", "M_pi_c", "M_utp_c", "M_ctp_c"):
        out[row] = series_stats(arm["counts_1.csv"].rows.get(row, {}), ctl["counts_1.csv"].rows.get(row, {}), times)
    a_ec, c_ec = ec_series(arm["counts_1.csv"]), ec_series(ctl["counts_1.csv"])
    diffs = [abs(trailing_mean(a_ec, t) - trailing_mean(c_ec, t)) for t in range(59, 7201)
             if trailing_mean(a_ec, t) is not None and trailing_mean(c_ec, t) is not None]
    out["energy_charge_60sMA_abs_diff"] = {"max": max(diffs) if diffs else None,
                                          "mean": (sum(diffs) / len(diffs)) if diffs else None,
                                          "points_above_0.08": sum(1 for d in diffs if d > 0.08)}
    va, vc = arm["SA_1.csv"].rows.get("volume_L", {}), ctl["SA_1.csv"].rows.get("volume_L", {})
    if va.get(0) and vc.get(0) and va.get(7200) is not None and vc.get(7200) is not None:
        out["growth_volume_ratio_t7200_over_t0"] = {"arm": va[7200] / va[0], "control": vc[7200] / vc[0]}
    if kind == "pi_clamp":
        pis = [conc_mM(arm, "M_pi_c", t) for t in range(0, 7201)]
        pis = [p for p in pis if p is not None]
        pic = [conc_mM(ctl, "M_pi_c", t) for t in range(0, 7201)]
        pic = [p for p in pic if p is not None]
        out["operation_check_pi_mM"] = {"arm_min": min(pis), "arm_max": max(pis), "arm_mean": sum(pis) / len(pis),
                                        "control_min": min(pic), "control_max": max(pic),
                                        "run8A_M1_band_reference": [16.93, 18.71]}
        out["F_GAPD"] = series_stats(arm["Flux_1.csv"].rows.get("F_GAPD", {}), ctl["Flux_1.csv"].rows.get("F_GAPD", {}),
                                     list(range(100, 1001)))
    if kind == "ctps2_kcat":
        def ctp_ma(run, t):
            s = dict((k, conc_mM(run, "M_ctp_c", k)) for k in range(t - 59, t + 1))
            return trailing_mean(s, t)
        out["operation_check_CTP_60sMA_mM_t2000"] = {"arm": ctp_ma(arm, 2000), "control": ctp_ma(ctl, 2000),
                                                    "run8B_P2_reference": "support <= 2.5 mM, refute >= 3.8 mM (vs Run 7 control, 2400 s design)"}
        out["F_CTPS2"] = series_stats(arm["Flux_1.csv"].rows.get("F_CTPS2", {}), ctl["Flux_1.csv"].rows.get("F_CTPS2", {}),
                                      list(range(1, 7201)))
    return out


def _as_int_value(val):
    if isinstance(val, bool) or val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return int(f) if f.is_integer() else None


def check_ledger(arm_dir, kind):
    p = Path(arm_dir) / "run9_event_ledger.jsonl"
    if not p.is_file():
        return {"ok": False, "reason": "run9_event_ledger.jsonl missing"}
    try:
        recs = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    except ValueError:
        return {"ok": False, "reason": "run9_event_ledger.jsonl invalid json"}
    applies = [r for r in recs if r.get("kind") == "apply"]
    out = {"apply_records": len(applies)}
    if kind == "none":
        out["ok"] = len(applies) == 0
    elif kind == "atp_halving":
        ev = [r for r in applies if r.get("effect_name") == "atp_half_to_adp_pi"]
        time_ok = False
        if len(ev) == 1:
            try:
                time_ok = abs(float(ev[0].get("frame_time_s", -1)) - 3840.0) < 0.5
            except (TypeError, ValueError):
                time_ok = False
        halving_ok = False
        if ev:
            out["event"] = {"frame_time_s": ev[0].get("frame_time_s"), "pre": ev[0].get("pre"),
                            "post": ev[0].get("post"), "order_in_hook": ev[0].get("order_in_hook")}
            pre, post = ev[0].get("pre"), ev[0].get("post")
            if isinstance(pre, dict) and isinstance(post, dict) and "M_atp_c" in pre and "M_atp_c" in post:
                atp_pre = _as_int_value(pre.get("M_atp_c"))
                atp_post = _as_int_value(post.get("M_atp_c"))
                if atp_pre is not None and atp_post is not None and atp_pre >= 0:
                    expected_keep = atp_pre // 2
                    removed = atp_pre - expected_keep
                    halving_ok = (atp_post == expected_keep)
                    if halving_ok and ("M_adp_c" in pre or "M_adp_c" in post):
                        adp_pre = _as_int_value(pre.get("M_adp_c"))
                        adp_post = _as_int_value(post.get("M_adp_c"))
                        halving_ok = (adp_pre is not None and adp_post is not None
                                      and adp_post == adp_pre + removed)
                    if halving_ok and ("M_pi_c" in pre or "M_pi_c" in post):
                        pi_pre = _as_int_value(pre.get("M_pi_c"))
                        pi_post = _as_int_value(post.get("M_pi_c"))
                        halving_ok = (pi_pre is not None and pi_post is not None
                                      and pi_post == pi_pre + removed)
        out["halving_consistent"] = bool(halving_ok)
        out["ok"] = bool(len(applies) == 1 and len(ev) == 1 and time_ok and halving_ok)
    elif kind == "pi_clamp":
        out["ok"] = len(applies) >= 7200
    elif kind == "ctps2_kcat":
        rp = Path(arm_dir) / "run9_ctps2_param_record.json"
        out["ok"] = len(applies) == 1 and rp.is_file()
        if rp.is_file():
            r = json.loads(rp.read_text(encoding="utf-8"))
            out["ctps2_record"] = {"scale": r.get("scale"), "pre": r.get("pre"), "post": r.get("post"),
                                   "ratio": r.get("ratio"),
                                   "only_expected_two_cells_changed": r.get("only_expected_two_cells_changed")}
            out["ok"] = out["ok"] and r.get("only_expected_two_cells_changed") is True
    return out


def find_arm_dir(suite_dir, arm_id, override):
    if override:
        return Path(override)
    prefix = ARMS[arm_id][0]
    cands = sorted(p for p in Path(suite_dir).glob(prefix + "_*") if p.is_dir())
    if len(cands) > 1:
        raise SystemExit("More than one directory for %s: %s (use --%s to select)" % (arm_id, [str(c) for c in cands], arm_id.lower()))
    return cands[0] if cands else None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run 9 suite Mac-only verifier")
    ap.add_argument("--suite-dir", required=True, help="Mac copy of runs/wcm_run9_suite")
    ap.add_argument("--run8c-dir", default=str(DEFAULT_RUN8C))
    for a in sorted(ARMS.keys()):
        ap.add_argument("--" + a.lower(), default=None, help="explicit directory for arm %s" % a)
    ap.add_argument("--out", required=True, help="new JSON report path (must not exist)")
    ns = ap.parse_args(argv)

    run8c = Path(ns.run8c_dir)
    refuse_run7(run8c)
    if RUN8C_NAME not in str(run8c):
        raise SystemExit("REFUSED: --run8c-dir is not the official Run 8-C control %s" % RUN8C_NAME)
    out_path = Path(ns.out)
    if out_path.exists():
        raise SystemExit("REFUSED: %s exists; reports are add-only." % out_path)

    report = {"case_id": CASE_ID, "signer": SIGNER,
              "generated_taipei": datetime.datetime.now(TAIPEI_TZ).strftime("%Y-%m-%dT%H:%M:%S+08:00"),
              "official_control_group_A": str(run8c), "isolation": "Historical Run 7 Control not used.",
              "controls": {}, "arms": {}}

    ctl_runs = {}
    r8 = {"path": str(run8c), "sha256": {}}
    ok8 = True
    for f in FILES3:
        got = sha256_file(run8c / f)
        r8["sha256"][f] = {"got": got, "expected": RUN8C_SHA[f], "match": got == RUN8C_SHA[f]}
        ok8 = ok8 and got == RUN8C_SHA[f]
    r8["ok"] = ok8
    report["controls"]["Run 8-C"] = r8
    if ok8:
        ctl_runs["8C"] = load_run(run8c)

    dirs = {}
    for a in ARMS:
        d = find_arm_dir(ns.suite_dir, a, getattr(ns, a.lower()))
        if d is not None:
            refuse_run7(d)
        dirs[a] = d

    if dirs["B0"] is not None:
        b0 = {"path": str(dirs["B0"]), "seal": verify_seal(dirs["B0"]), "proof": check_proof(dirs["B0"], "B0"),
              "metrics": check_metrics(dirs["B0"], 20261219), "ledger": check_ledger(dirs["B0"], "none")}
        b0["ok"] = b0["seal"]["ok"] and b0["proof"]["ok"] and b0["metrics"]["ok"] and b0["ledger"]["ok"]
        report["controls"]["Run 9-B0"] = b0
        if all((dirs["B0"] / f).is_file() for f in FILES3):
            ctl_runs["B0"] = load_run(dirs["B0"])
            if "8C" in ctl_runs:
                cmp_b0 = compare_window(ctl_runs["B0"], ctl_runs["8C"], 0, 7200)
                b0["descriptive_vs_Run8C_full_counts_identical"] = cmp_b0["exact_match"]
                b0["descriptive_vs_Run8C_full"] = cmp_b0

    for a in ("A1", "A2", "A3", "B1", "B2", "B3"):
        d = dirs[a]
        if d is None:
            report["arms"][a] = {"status": "not found"}
            continue
        prefix, seed, kind, ctl_key = ARMS[a]
        ctl_name = "Run 8-C" if ctl_key == "8C" else "Run 9-B0"
        ctl_ok = bool(report["controls"].get(ctl_name, {}).get("ok"))
        res = {"path": str(d), "seed": seed, "intervention": kind,
               "paired_control": ctl_name,
               "control_integrity_ok": ctl_ok,
               "seal": verify_seal(d), "proof": check_proof(d, a), "metrics": check_metrics(d, seed),
               "ledger": check_ledger(d, kind)}
        res["integrity_ok"] = res["seal"]["ok"] and res["proof"]["ok"] and res["metrics"]["ok"] and res["ledger"]["ok"]
        ctl = ctl_runs.get(ctl_key)
        if ctl is None or not all((d / f).is_file() for f in FILES3):
            res["comparison"] = "control or arm CSV missing"
        else:
            arm = load_run(d)
            if kind == "atp_halving":
                gate = compare_window(arm, ctl, 0, 3839)
                gate["control_integrity_ok"] = ctl_ok
                gate["arm_integrity_ok"] = bool(res["integrity_ok"])
                gate["pair_gate_pass"] = bool(gate["exact_match"] and res["integrity_ok"] and ctl_ok)
                res["pre_event_pairing_gate_t0_3839"] = gate
                # Flux starts at 1.0; compare_window counts missing only where a row lacks the time in either file.
                res["atp_windows"] = atp_windows(arm, ctl)
            else:
                res["full_run_vs_control"] = intervention_compare(kind, arm, ctl)
                if kind == "pi_clamp" or kind == "ctps2_kcat":
                    res["t0_initial_state_identical"] = compare_window(arm, ctl, 0, 0)
        report["arms"][a] = res

    with open(str(out_path), "x", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, sort_keys=True, indent=2)
        fh.write("\n")
    print(json.dumps({"report": str(out_path), "sha256": sha256_file(out_path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
