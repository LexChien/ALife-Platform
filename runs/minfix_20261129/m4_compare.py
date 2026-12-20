"""Compare strict M4 (and M5/M7/P8/P7 status) between the 2026-11-28 run and the 2026-11-29 Min-establishment run.
Author: Grok Bot ALife Project - Andreeva, 2026-11-29 (Asia/Taipei)."""
import json, sys, math
import numpy as np
old, new, out = sys.argv[1], sys.argv[2], sys.argv[3]
K = ["status", "status_plan44_original_criteria", "consecutive_generations_without_collapse", "volume_deviation_max",
     "n_divisions_dev_gt_10pct", "site_offset_max_of_length", "n_sites_outside_centre_10pct", "n_divisions",
     "fraction_divisions_dev_le_10pct", "volume_deviation_p50", "doubling_median_s", "min_period_median_s",
     "min_period_p10_p90_s", "cells_needing_min_retry", "min_retries_total", "readout_fallbacks",
     "gate_generations", "gate_volume_deviation_every_division_le_10pct", "gate_site_within_centre_10pct_every_division",
     "gate_doubling_every_generation_88_112_min", "n_min_established_final", "n_min_not_established_final",
     "n_dev_gt_10pct_among_not_established", "n_dev_gt_10pct_among_established", "min_onset_s_median_p90_max",
     "n_min_no_onset", "min_retry_kinds_counts", "min_readout_source_counts", "min_period_signflip_median_s_legacy",
     "secondary_unapproved_phase_sync_volume_deviation_max", "secondary_unapproved_phase_sync_n_dev_gt_10pct",
     "secondary_unapproved_phase_sync_n_missing", "secondary_unapproved_volume_deviation_p95"]
res = {}
for tag, run in (("before_20261128_2120", old), ("after", new)):
    g = json.load(open(run + "/gates.json"))
    m4 = g.get("M4", {})
    res[tag] = {"run": run, "M4": {k: m4.get(k) for k in K},
                "other_status": {k: (v.get("status") if isinstance(v, dict) else v) for k, v in g.items() if k != "M4"}}
D = [json.loads(l) for l in open(new + "/m4_divisions.jsonl")]
bad = [d for d in D if abs(2 * d["volume_left_fraction"] - 1) > 0.10]
res["after_failing_divisions"] = [{k: d.get(k) for k in ("gen", "slot", "length_um", "site_fraction", "min_established",
    "min_onset_s", "min_amp95", "min_period_s", "min_period_signflip_s", "min_avg_span_s", "min_retry_kinds",
    "min_readout_source", "site_phase_sync_secondary")} for d in bad]
json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
print(json.dumps(res, indent=1, ensure_ascii=False))
