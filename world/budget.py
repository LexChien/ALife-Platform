"""Frozen resource budgets, admission and enforcement (Plan 49 §13, gate V11).

A budget file is frozen before a formal run: its canonical body hash is stored in
`frozen_sha256` and must also be passed on the command line. Any edit after
freezing makes the runner refuse to start. Limits are checked at every commit
boundary; exceeding one stops the run at that committed boundary with a
`budget_exceeded` scientific event and status FAIL_BUDGET (no silent continue).
"""
from __future__ import annotations

import json
import os
import resource
import sys
import time
from typing import Dict, Optional

from .canonical import sha256_json

LIMIT_KEYS = ("max_steps", "max_wall_seconds", "max_rss_mib", "max_gpu_alloc_mib", "max_disk_mib")


class BudgetError(RuntimeError):
    pass


def body_of(doc: dict) -> dict:
    return {k: v for k, v in doc.items() if k != "frozen_sha256"}


def freeze(doc: dict) -> dict:
    out = body_of(doc)
    out["frozen_sha256"] = sha256_json(out)
    return out


def load_frozen(path: str, expected_sha: Optional[str]) -> dict:
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    actual = sha256_json(body_of(doc))
    if doc.get("frozen_sha256") != actual:
        raise BudgetError("budget file edited after freezing (hash mismatch)")
    if expected_sha is not None and expected_sha != actual:
        raise BudgetError("budget hash differs from the hash given at launch")
    return doc


def rss_peak_mib() -> float:
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/self/status") as f:
                for line in f:
                    if line.startswith("VmHWM:"):
                        return int(line.split()[1]) / 1024.0
        except OSError:
            pass
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2 ** 20  # macOS: bytes


def dir_mib(path: str) -> float:
    total = 0
    for root, _d, files in os.walk(path):
        for fn in files:
            try:
                total += os.path.getsize(os.path.join(root, fn))
            except OSError:
                pass
    return total / 2 ** 20


def mem_info_mib() -> Optional[Dict[str, float]]:
    if not sys.platform.startswith("linux"):
        return None
    out = {}
    with open("/proc/meminfo") as f:
        for line in f:
            k, v = line.split(":", 1)
            out[k] = int(v.split()[0]) / 1024.0
    return {"MemTotal": out["MemTotal"], "MemAvailable": out["MemAvailable"]}


def admission(limits: dict) -> dict:
    """Plan 49 §13: reserve max(1 GiB, 20% total RAM); refuse rather than lean on swap."""
    mi = mem_info_mib()
    if mi is None:
        return {"checked": False, "reason": "non-Linux host: /proc/meminfo unavailable", "admitted": True}
    reserve = max(1024.0, 0.2 * mi["MemTotal"])
    need = float(limits["max_rss_mib"]) + float(limits.get("max_gpu_alloc_mib", 0.0))
    admitted = mi["MemAvailable"] - reserve >= need
    return {"checked": True, "MemTotal_mib": mi["MemTotal"], "MemAvailable_mib": mi["MemAvailable"],
            "reserve_mib": reserve, "need_mib": need, "admitted": admitted}


class BudgetMonitor:
    def __init__(self, doc: dict, run_dir: str):
        self.limits = doc["limits"]
        self.run_dir = run_dir
        self.t0 = time.perf_counter()
        self.peak = {"rss_mib": 0.0, "gpu_alloc_mib": 0.0, "disk_mib": 0.0, "wall_seconds": 0.0}

    def check(self, steps_done: int, gpu_peak_mib: float) -> Optional[dict]:
        p = self.peak
        p["rss_mib"] = max(p["rss_mib"], rss_peak_mib())
        p["gpu_alloc_mib"] = max(p["gpu_alloc_mib"], gpu_peak_mib)
        p["disk_mib"] = max(p["disk_mib"], dir_mib(self.run_dir))
        p["wall_seconds"] = time.perf_counter() - self.t0
        L = self.limits
        checks = (("max_steps", steps_done), ("max_wall_seconds", p["wall_seconds"]),
                  ("max_rss_mib", p["rss_mib"]), ("max_gpu_alloc_mib", p["gpu_alloc_mib"]),
                  ("max_disk_mib", p["disk_mib"]))
        for key, val in checks:
            if key in L and val > L[key]:
                return {"limit": key, "limit_value": L[key], "measured": val}
        return None
