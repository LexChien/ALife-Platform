"""World run orchestration: admission, run, resume, seal (Plan 46 §8, Plan 49 §10, §13).

Usage:
  python -m world.run run    --config C --budget B --budget-sha S --run-dir D [--backend X] [--step-sleep-ms 0]
  python -m world.run resume --run-dir D --budget-sha S
Exit codes: 0 PASS-complete, 2 invariant/recovery FAIL, 3 budget FAIL, 4 not admitted.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time

import numpy as np

from . import WORLD_CODE_VERSION
from .budget import BudgetError, admission, load_frozen
from .canonical import canonical_json, sha256_file, sha256_json
from .kernel import InvariantStop, World

TAIPEI = _dt.timezone(_dt.timedelta(hours=8))


def now_taipei() -> str:
    return _dt.datetime.now(TAIPEI).isoformat(timespec="milliseconds")


def code_digest() -> dict:
    here = os.path.dirname(os.path.abspath(__file__))
    files = sorted(glob.glob(os.path.join(here, "*.py")))
    per = {os.path.basename(f): sha256_file(f) for f in files}
    root = os.path.dirname(here)
    head = None
    try:
        head = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True,
                              timeout=10).stdout.strip() or None
    except Exception:
        pass
    return {"world_code_version": WORLD_CODE_VERSION, "files_sha256": per,
            "world_digest": sha256_json(per), "git_head": head,
            "dirty_note": "world/ is untracked (not committed, by Lex rule); world_digest identifies the source"}


class Audit:
    def __init__(self, path: str):
        self.f = open(path, "a", encoding="utf-8")

    def __call__(self, kind: str, **kw) -> None:
        self.f.write(json.dumps({"wall_time_taipei": now_taipei(), "kind": kind, **kw}, default=str) + "\n")
        self.f.flush()


def pct(xs, q):
    return float(np.percentile(np.asarray(xs), q)) if xs else None


def finish(world: World, run_dir: str, audit: Audit, t_wall0: float, extra: dict) -> int:
    seals = {}
    if world.status == "RUNNING":
        world.status = "COMPLETE"
    for tbl in ("events", "ledger"):
        seals[tbl] = world.journal.export_sealed(tbl, os.path.join(run_dir, f"{tbl}.jsonl"))
    last = world.journal.last_commit()
    res = {
        "status": world.status, "stop_reason": world.stop_reason,
        "final_tick": world.clock.tick, "final_committed_tick": last[0] if last else None,
        "final_state_hash": last[1] if last else None, "event_chain": last[2] if last else None,
        "ledger_chain": last[3] if last else None, "last_seq": last[4] if last else None,
        "sealed": seals, "backend": world.env.fingerprint(),
        "ledger": {"max_step_rel_residual": world.ledger.max_step_rel,
                   "max_cum_rel_residual": world.ledger.max_cum_rel, "violations": world.ledger.violations,
                   "rtol": 1e-9, "atol": 0.0},
        "timing_ms_this_process": {"steps": len(world.step_ms), "step_p50": pct(world.step_ms, 50),
                                   "step_p95": pct(world.step_ms, 95), "step_max": max(world.step_ms) if world.step_ms else None,
                                   "step_mean": float(np.mean(world.step_ms)) if world.step_ms else None,
                                   "commit_p50": pct(world.commit_ms, 50), "commit_p95": pct(world.commit_ms, 95),
                                   "commit_max": max(world.commit_ms) if world.commit_ms else None},
        "peaks_this_process": world.budget.peak, "verified_resimulated_commits": world.verified_commits,
        "wall_seconds_this_process": time.perf_counter() - t_wall0, "finished_at_taipei": now_taipei(),
    }
    res.update(extra)
    name = "run_result.json" if not extra.get("resumed") else f"run_result_resume_{int(time.time())}.json"
    with open(os.path.join(run_dir, name), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    world.journal.close()
    audit("finish", status=world.status, result_file=name)
    return {"COMPLETE": 0, "FAIL_BUDGET": 3}.get(world.status, 2)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["run", "resume"])
    ap.add_argument("--config")
    ap.add_argument("--budget")
    ap.add_argument("--budget-sha", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--backend")
    ap.add_argument("--step-sleep-ms", type=float, default=0.0,
                    help="wall pacing only (used to make a kill window); never changes dt or draws")
    ap.add_argument("--crash-at-tick", type=int, help="fault injection: SIGKILL own PID at this tick")
    ap.add_argument("--crash-point", choices=["after_step", "after_ckpt_write"], default="after_step")
    a = ap.parse_args(argv)
    rd = a.run_dir
    if a.mode == "run":
        if os.path.exists(os.path.join(rd, "journal.sqlite")):
            print("run dir already has a journal; use resume", file=sys.stderr)
            return 2
        os.makedirs(rd, exist_ok=True)
        shutil.copyfile(a.config, os.path.join(rd, "config.json"))
        shutil.copyfile(a.budget, os.path.join(rd, "budget.json"))
    audit = Audit(os.path.join(rd, "audit.jsonl"))
    with open(os.path.join(rd, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    if a.backend:
        cfg["backend"] = a.backend
    try:
        bdoc = load_frozen(os.path.join(rd, "budget.json"), a.budget_sha)
    except BudgetError as e:
        audit("budget_refused", error=str(e))
        print(f"REFUSED: {e}", file=sys.stderr)
        return 4
    adm = admission(bdoc["limits"])
    audit("admission", **adm)
    if not adm["admitted"]:
        print(f"NOT ADMITTED: {adm}", file=sys.stderr)
        return 4
    t_wall0 = time.perf_counter()
    world = World(cfg, rd, bdoc, audit=audit)
    if a.crash_at_tick is not None:
        world.crash = (a.crash_at_tick, a.crash_point)
        audit("fault_injection_armed", tick=a.crash_at_tick, point=a.crash_point)
    extra = {"resumed": a.mode == "resume", "admission": adm}
    if a.mode == "run":
        manifest = {"run_dir": os.path.abspath(rd), "created_at_taipei": now_taipei(),
                    "host": socket.gethostname(), "platform": platform.platform(),
                    "python": sys.version, "code": code_digest(), "config_sha256": sha256_file(os.path.join(rd, "config.json")),
                    "config_canonical_sha256": sha256_json(cfg), "budget_frozen_sha256": bdoc["frozen_sha256"],
                    "schema_hash": world.schema_hash, "backend": world.env.fingerprint(),
                    "rng": world.streams.to_dict(), "recovery_mode": cfg["recovery_mode"],
                    "phases_enabled": {str(k): v for k, v in sorted(__import__("world.kernel", fromlist=["x"]).PHASES_ENABLED.items())},
                    "author": "Grok Bot ALife Project - Andreeva", "pid": os.getpid()}
        with open(os.path.join(rd, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=1, sort_keys=True)
        audit("start", pid=os.getpid(), steps=cfg["steps"], backend=world.backend_name)
    target = int(cfg["steps"])
    try:
        if a.mode == "run":
            world.init_fresh()
        else:
            info = world.resume()
            extra["resume_info"] = info
            audit("resume_start", pid=os.getpid(), **info)
        while world.clock.tick < target:
            world.step()
            if a.step_sleep_ms:
                time.sleep(a.step_sleep_ms / 1e3)
        if world.clock.tick % world.commit_interval:
            world.commit(force=True)
    except InvariantStop as e:
        audit("stopped", reason=str(e), status=world.status)
    return finish(world, rd, audit, t_wall0, extra)


if __name__ == "__main__":
    sys.exit(main())
