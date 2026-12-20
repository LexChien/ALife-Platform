"""Run the life v1 validation set: main run, same-seed repeat, calibration, gates, plan check.

Usage: python -m world.life.validate --out runs/lifecycle_20261130/run_main [--xplat-hash HASH]
Author: Grok Bot ALife Project - Andreeva, 2026-11-30.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from world.life import gates as G
from world.life.run import now_tpe, run


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=20261130)
    ap.add_argument("--xplat-hash", default=None)
    ap.add_argument("--skip-run", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out)
    t0 = time.time()
    if not a.skip_run:
        run(out, a.seed)
    rep = out.parent / (out.name + "_repeat")
    if not a.skip_run or not (rep / "run_result.json").exists():
        run(rep, a.seed, frames=False, quiet=True)
    rep_hash = json.loads((rep / "run_result.json").read_text())["final_state_hash"]
    cal = G.calibration()
    an = G.analyse(out)
    gates = G.gates(out, cal, an, repeat_hash=rep_hash, xplat_hash=a.xplat_hash)
    pc = G.plan_check(out, cal, an)
    (out / "calibration.json").write_text(json.dumps(cal, indent=2) + "\n")
    (out / "analysis.json").write_text(json.dumps(an, indent=2, ensure_ascii=False) + "\n")
    (out / "gates.json").write_text(json.dumps({"generated": now_tpe(), "gates": gates}, indent=2, ensure_ascii=False) + "\n")
    (out / "plan_check.json").write_text(json.dumps(pc, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: v["status"] for k, v in gates.items()}))
    print("validate wall", round(time.time() - t0, 1), "s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
