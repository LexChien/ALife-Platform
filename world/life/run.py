"""Run the life layer v1 and write run outputs (events, metrics, frames, gates).

Usage: python -m world.life.run --out runs/lifecycle_20261130/run_main [--seed 20261130] [--steps N]
Author: Grok Bot ALife Project - Andreeva, 2026-11-30.
"""
from __future__ import annotations

import argparse
import json
import platform
import resource
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from world.life.model import (CAUSES, CELL_RUN, ROOT, LifeWorld, file_sha256, load_cell_samples,
                              load_profile)

TPE = timezone(timedelta(hours=8))


def now_tpe() -> str:
    return datetime.now(TPE).isoformat(timespec="seconds")


def code_hashes() -> dict:
    files = sorted((ROOT / "world/life").glob("*.py")) + sorted((ROOT / "world/life/profiles").glob("*.json"))
    files.append(ROOT / "world/backend.py")
    return {str(f.relative_to(ROOT)): file_sha256(f) for f in files}


def run(out: Path, seed: int, steps=None, profile="life-ref-64", frames=True, quiet=False) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    prof = load_profile(profile)
    steps = int(steps or prof["steps"])
    evf = open(out / "events.jsonl", "w")
    emit = lambda ev: evf.write(json.dumps(ev, separators=(",", ":")) + "\n")
    w = LifeWorld(prof, seed, emit=emit, cell_samples=load_cell_samples())
    cfg = {"profile": prof, "seed": seed, "steps": steps, "created": now_tpe(),
           "author": "Grok Bot ALife Project - Andreeva", "code_sha256": code_hashes(),
           "cell_source": {"path": str(CELL_RUN.relative_to(ROOT)), "sha256": file_sha256(CELL_RUN)},
           "host": platform.node(), "python": sys.version.split()[0], "numpy": np.__version__}
    (out / "config.json").write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
    emit({"t": 0, "sim_s": 0.0, "ev": "life_initialized", "profile": prof["profile"], "seed": seed,
          "organisms_enabled": True})
    w.seed_founders()
    metf = open(out / "metrics.jsonl", "w")
    ci, fi = int(prof["commit_interval"]), int(prof["frame_interval"])
    fr = {"t": [], "off": [0], "id": [], "x": [], "y": [], "st": [], "M": [], "D": [], "S": [], "V": []}
    acc = {"births": 0, "deaths": {c: 0 for c in CAUSES}, "infections": 0, "starving": 0}
    last = dict(w.counts)
    hashes = []
    t0 = time.time()
    for _ in range(steps):
        if frames and w.t % fi == 0:
            fr["t"].append(w.t)
            fr["id"].append(w.A["id"].astype(np.int32)); fr["x"].append(w.A["x"].astype(np.uint8))
            fr["y"].append(w.A["y"].astype(np.uint8)); fr["st"].append(w.state_code())
            fr["M"].append(w.A["M"].astype(np.float32)); fr["D"].append(w.A["D"].astype(np.float32))
            fr["off"].append(fr["off"][-1] + w.n)
            fr["S"].append(w.env.N["S"].astype(np.float32)); fr["V"].append(w.env.N["V"].astype(np.float32))
        st = w.tick()
        acc["starving"] += st["starving"]
        if w.t % ci == 0:
            c = w.counts
            ages = (w.t - w.A["birth_t"]) * w.dt_s
            row = {"t": w.t, "sim_h": w.t * w.dt_s / 3600.0, "alive": w.n,
                   "infected": int((w.A["inf"] == 1).sum()),
                   "births": c["births"] - last["births"],
                   "deaths": {k: c[f"death_{k}"] - last[f"death_{k}"] for k in CAUSES},
                   "infections": c["infections"] - last["infections"],
                   "starving_agent_ticks": acc["starving"],
                   "mean_D": float(w.A["D"].mean()) if w.n else None,
                   "mean_age_h": float(ages.mean() / 3600.0) if w.n else None,
                   "S_total": w.env.total("S"), "V_total": w.env.total("V"),
                   "biomass": float(w.A["M"].sum()), "mat_rel_err_max": w.ledger["max_rel_err"]}
            acc["starving"] = 0
            last = dict(c)
            h = w.state_hash()
            hashes.append({"t": w.t, "state_hash": h})
            emit({"t": w.t, "sim_s": w.t * w.dt_s, "ev": "commit", "state_hash": h, "n_alive": w.n})
            metf.write(json.dumps(row) + "\n")
            if not quiet and w.t % (ci * 24) == 0:
                print(f"t={w.t} h={row['sim_h']:.0f} alive={w.n} inf={row['infected']} births={c['births']} "
                      f"deaths={[c['death_'+k] for k in CAUSES]} wall={time.time()-t0:.1f}s", flush=True)
    wall = time.time() - t0
    evf.close(); metf.close()
    if frames:
        np.savez_compressed(out / "frames.npz", t=np.asarray(fr["t"], np.int32), off=np.asarray(fr["off"], np.int64),
                            id=np.concatenate(fr["id"]), x=np.concatenate(fr["x"]), y=np.concatenate(fr["y"]),
                            st=np.concatenate(fr["st"]), M=np.concatenate(fr["M"]), D=np.concatenate(fr["D"]),
                            S=np.stack(fr["S"]), V=np.stack(fr["V"]))
    ru = resource.getrusage(resource.RUSAGE_SELF)
    rss_mib = ru.ru_maxrss / (1024 * 1024) if sys.platform == "darwin" else ru.ru_maxrss / 1024
    res = {"finished": now_tpe(), "steps": steps, "sim_hours": steps * w.dt_s / 3600.0, "wall_s": round(wall, 3),
           "peak_rss_mib": round(rss_mib, 1), "final_state_hash": w.state_hash(), "final_alive": w.n,
           "counts": w.counts, "next_id": w.next_id, "ledger": w.ledger, "vledger": w.vledger,
           "starve_exposure_ticks": w.starve_exposure_ticks, "starve_hazard_deaths": w.starve_hazard_deaths,
           "commit_hashes": hashes, "host": platform.node()}
    (out / "run_result.json").write_text(json.dumps(res, indent=2) + "\n")
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=20261130)
    ap.add_argument("--steps", type=int, default=None)
    ap.add_argument("--profile", default="life-ref-64")
    ap.add_argument("--no-frames", action="store_true")
    a = ap.parse_args(argv)
    r = run(Path(a.out), a.seed, a.steps, a.profile, frames=not a.no_frames)
    print(json.dumps({k: r[k] for k in ("wall_s", "peak_rss_mib", "final_alive", "counts", "final_state_hash")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
