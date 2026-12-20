"""Three-way strict M4 comparison: 20261128_2120 (before fix), 20261129_0941 (establishment fix),
and the 2026-11-29 parameter-tuned re-run. Gates are recomputed read-only with cell.report.gate_m4 when a
run has no gates.json yet. Author: Grok Bot ALife Project - Andreeva, 2026-11-29 (Asia/Taipei)."""
import json, sys, math
from pathlib import Path
import numpy as np
sys.path.insert(0, ".")
from cell.report import gate_m4
runs = {"before_20261128_2120": sys.argv[1], "fix_20261129_0941": sys.argv[2], "tuned_new": sys.argv[3]}; out = sys.argv[4]
K = ["status", "consecutive_generations_without_collapse", "volume_deviation_max", "n_divisions_dev_gt_10pct",
     "site_offset_max_of_length", "n_sites_outside_centre_10pct", "n_divisions", "fraction_divisions_dev_le_10pct",
     "volume_deviation_p50", "doubling_median_s", "gate_doubling_every_generation_88_112_min", "min_period_median_s",
     "min_period_p10_p90_s", "cells_needing_min_retry", "min_retries_total", "readout_fallbacks",
     "n_min_established_final", "n_min_not_established_final", "n_dev_gt_10pct_among_not_established",
     "n_dev_gt_10pct_among_established", "min_onset_s_median_p90_max", "n_min_no_onset", "min_retry_kinds_counts",
     "min_readout_source_counts", "min_period_signflip_median_s_legacy",
     "secondary_unapproved_phase_sync_volume_deviation_max", "secondary_unapproved_phase_sync_n_dev_gt_10pct",
     "secondary_unapproved_phase_sync_n_missing", "secondary_unapproved_volume_deviation_p95"]
res = {}
for tag, run in runs.items():
    gp = Path(run) / "gates.json"
    g = json.load(open(gp)) if gp.exists() else {}
    m4 = g.get("M4") or gate_m4(Path(run))
    rec = {"run": run, "M4_source": "gates.json" if g.get("M4") else "gate_m4 recompute (read-only)",
           "M4": {k: m4.get(k) for k in K},
           "other_status": {k: (v.get("status") if isinstance(v, dict) else v) for k, v in g.items() if k != "M4"}}
    D = [json.loads(l) for l in open(Path(run) / "m4_divisions.jsonl")]
    if "min_avg_span_s" in D[0]:
        np_ = np.array([d["min_avg_span_s"] / d["min_period_s"] for d in D if d.get("min_established") and d["min_period_s"]
                        and d.get("min_avg_span_s") is not None])
        rec["established_periods_averaged_min_p1_p50"] = [round(float(np_.min()), 2), round(float(np.percentile(np_, 1)), 2), round(float(np.median(np_)), 2)]
    res[tag] = rec
D = [json.loads(l) for l in open(Path(runs["tuned_new"]) / "m4_divisions.jsonl")]
F = ("gen", "slot", "length_um", "site_fraction", "min_established", "min_onset_s", "min_amp95", "min_period_s",
     "min_period_signflip_s", "min_avg_span_s", "min_retry_kinds", "min_retries", "min_readout_source", "site_phase_sync_secondary")
res["tuned_failing_divisions"] = [{k: d.get(k) for k in F} for d in D
                                  if abs(2 * d["volume_left_fraction"] - 1) > 0.10 or abs(d["site_fraction"] - 0.5) > 0.10]
res["tuned_not_established"] = [{k: d.get(k) for k in F} for d in D if not d.get("min_established")][:40]
json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
print(json.dumps(res, indent=1, ensure_ascii=False))
