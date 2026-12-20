"""Read-only comparison of M4 between the reference run and the re-run (strict Plan 44 section 7 criteria).

Writes runs/cellfix_20261128/m4_compare.json. Does not write into either run directory.
Author: Grok Bot ALife Project - Andreeva, 2026-11-28 (Asia/Taipei).
"""
import json, math, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from cell.report import gate_m4, _read

def outliers(run):
    divs = _read(run / "m4_divisions.jsonl")
    out = []
    for d in divs:
        f = d["volume_left_fraction"]; dev = abs(2 * f - 1)
        if dev > 0.10:
            out.append({k: d.get(k) for k in ("gen", "slot", "length_um", "site_fraction", "site_argmin",
                                               "readout_fallback", "min_retries", "min_period_s", "was_ready")}
                       | {"volume_deviation": round(dev, 6)})
    by_gen = {}
    for o in out:
        by_gen[o["gen"]] = by_gen.get(o["gen"], 0) + 1
    fb = sum(1 for o in out if o["readout_fallback"])
    per = [o["min_period_s"] for o in out if o["min_period_s"] is not None and math.isfinite(o["min_period_s"])]
    return {"n": len(out), "by_generation": by_gen, "with_readout_fallback": fb,
            "with_min_retries": sum(1 for o in out if (o["min_retries"] or 0) > 0),
            "period_s_of_outliers_min_max": [min(per), max(per)] if per else None,
            "worst_10": sorted(out, key=lambda o: -o["volume_deviation"])[:10]}

keys = ("n_divisions", "n_lineages", "consecutive_generations_without_collapse", "volume_deviation_max",
        "n_divisions_dev_gt_10pct", "fraction_divisions_dev_le_10pct", "site_offset_max_of_length",
        "n_sites_outside_centre_10pct", "fraction_sites_within_centre_10pct", "volume_deviation_p50",
        "secondary_unapproved_volume_deviation_p95", "secondary_unapproved_site_offset_p95_of_length",
        "doubling_median_s", "doubling_median_by_generation_s", "min_period_median_s", "cells_needing_min_retry",
        "readout_fallbacks", "max_closure", "adenylate_ledger_residual_max", "salvage_adenylate_imported_mean_final",
        "salvage_atp_spent_mean_final", "p2_self_made_lipid_fraction_final",
        "gate_generations", "gate_volume_deviation_every_division_le_10pct",
        "gate_site_within_centre_10pct_every_division", "gate_doubling_every_generation_88_112_min",
        "status_plan44_original_criteria", "status")
res = {}
for name in sys.argv[1:]:
    run = ROOT / name
    g = gate_m4(run)
    res[name] = {"m4_strict": {k: g.get(k) for k in keys}, "outliers_dev_gt_10pct": outliers(run)}
(ROOT / "runs/cellfix_20261128/m4_compare.json").write_text(json.dumps(res, indent=1, default=float))
print(json.dumps({k: v["m4_strict"] for k, v in res.items()}, indent=1, default=float))
