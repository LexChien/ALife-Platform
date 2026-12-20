"""W0 / D0-core board campaign (Jetson). Author: Grok Bot ALife Project - Andreeva, 2026-11-28.

Sequential, one heavy job at a time. Honors runs/HEAVY_JOB.lock (waits while it exists or a
cell-sim run is alive), creates its own lock and removes it at the end. Every sub-run writes
to runs/world/<campaign>/<sub>/ on the board first. Gates are read from the frozen register
(world/gates/w0_gate_register.json); nothing is loosened here.

  env -u LD_LIBRARY_PATH ~/venvs/cell_sim/bin/python -m world.campaign_w0 [--campaign-dir D]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import os
import shutil
import subprocess
import sys
import time

from .budget import freeze
from .canonical import sha256_file, sha256_json
from .report import compare, latest_result, verify

TAIPEI = _dt.timezone(_dt.timedelta(hours=8))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, "runs", "HEAVY_JOB.lock")
PY = sys.executable
CFG = os.path.join(ROOT, "world", "configs")
COMBOS = [("cpu64", "d0_env_64.json"), ("cuda64", "d0_env_64_cuda.json"),
          ("cpu256", "d0_env_256.json"), ("cuda256", "d0_env_256_cuda.json")]
BACKENDS = ("cpu-numpy-fp64", "cuda-torch-fp64")


def now() -> str:
    return _dt.datetime.now(TAIPEI).isoformat(timespec="seconds")


class Log:
    def __init__(self, path):
        self.f = open(path, "a", encoding="utf-8")

    def __call__(self, msg):
        line = f"[{now()}] {msg}"
        self.f.write(line + "\n")
        self.f.flush()
        print(line, flush=True)


def cell_sim_alive() -> list:
    out = subprocess.run(["pgrep", "-af", "run_cell_m4_m7|cell_sim/bin/python tools/"], capture_output=True, text=True).stdout
    return [l for l in out.splitlines() if "campaign_w0" not in l and l.strip()]


def acquire_lock(log) -> None:
    while True:
        alive = cell_sim_alive()
        if not os.path.exists(LOCK) and not alive:
            try:
                fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                continue
            with os.fdopen(fd, "w") as f:
                f.write("owner: Grok Bot ALife Project - Andreeva\n"
                        f"job: W0/D0-core world campaign (world/campaign_w0.py), PID {os.getpid()}\n"
                        f"started: {now()} Asia/Taipei\n")
            log(f"lock acquired {LOCK}")
            return
        log(f"waiting: lock_exists={os.path.exists(LOCK)} cell_sim_procs={len(alive)}")
        time.sleep(60)


def release_lock(log) -> None:
    try:
        txt = open(LOCK).read()
        if f"PID {os.getpid()}" in txt:
            os.remove(LOCK)
            log("lock released")
    except FileNotFoundError:
        pass


def run_world(log, args, label) -> int:
    t = time.time()
    r = subprocess.run([PY, "-m", "world.run"] + args, cwd=ROOT, capture_output=True, text=True)
    log(f"{label}: rc={r.returncode} wall={time.time()-t:.2f}s {r.stderr.strip()[-300:]}")
    return r.returncode


def budget_sha(path) -> str:
    return json.load(open(path))["frozen_sha256"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--campaign-dir")
    ap.add_argument("--cpu-only", action="store_true", help="dry run of the campaign code path (no CUDA); not a formal result")
    a = ap.parse_args()
    global COMBOS, BACKENDS
    if a.cpu_only:
        COMBOS = [c for c in COMBOS if c[0].startswith("cpu")]
        BACKENDS = ("cpu-numpy-fp64",)
    cd = a.campaign_dir or os.path.join(ROOT, "runs", "world",
                                        _dt.datetime.now(TAIPEI).strftime("%Y%m%d_%H%M") + "_w0_campaign")
    os.makedirs(cd, exist_ok=True)
    log = Log(os.path.join(cd, "campaign.log"))
    log(f"campaign dir {cd}; pid {os.getpid()}")
    reg = json.load(open(os.path.join(ROOT, "world", "gates", "w0_gate_register.json")))
    log(f"gate register frozen_sha256 {reg['frozen_sha256']}")
    acquire_lock(log)
    teg = None
    try:
        try:
            teg = subprocess.Popen(["tegrastats", "--interval", "1000", "--logfile", os.path.join(cd, "tegrastats.log")])
            log(f"tegrastats PID {teg.pid}")
        except Exception as e:
            log(f"tegrastats not started: {e}")
        res = {"campaign_dir": cd, "started_taipei": now(), "gate_register_sha256": reg["frozen_sha256"]}
        # 1. numerics (V03)
        for be in BACKENDS:
            out = os.path.join(cd, f"numerics_{be}.json")
            r = subprocess.run([PY, "-m", "world.numerics", be, out], cwd=ROOT, capture_output=True, text=True)
            log(f"numerics {be}: rc={r.returncode} {r.stderr.strip()[-300:]}")
        # 2. calibration
        cal_b = os.path.join(CFG, "budget_calibration.json")
        for name, cfg in COMBOS:
            run_world(log, ["run", "--config", os.path.join(CFG, cfg), "--budget", cal_b, "--budget-sha",
                            budget_sha(cal_b), "--run-dir", os.path.join(cd, f"cal_{name}")], f"calibration {name}")
        # 3. freeze formal budgets: limit = ceil(1.5 x calibration peak)
        os.makedirs(os.path.join(cd, "budgets"), exist_ok=True)
        formal_b = {}
        for name, cfg in COMBOS:
            r = latest_result(os.path.join(cd, f"cal_{name}"))
            pk = r["peaks_this_process"]
            steps = json.load(open(os.path.join(CFG, cfg)))["steps"]
            doc = freeze({"profile": name, "author": "Grok Bot ALife Project - Andreeva", "frozen_at_taipei": now(),
                          "source": f"CALIBRATION run {os.path.basename(cd)}/cal_{name} (status {r['status']}); rule limit=ceil(1.5 x peak), fixed in the gate register before the run",
                          "calibration_peaks": pk,
                          "limits": {"max_steps": steps, "max_wall_seconds": math.ceil(1.5 * pk["wall_seconds"]),
                                     "max_rss_mib": math.ceil(1.5 * pk["rss_mib"]),
                                     "max_gpu_alloc_mib": math.ceil(1.5 * pk["gpu_alloc_mib"]),
                                     "max_disk_mib": math.ceil(1.5 * pk["disk_mib"])}})
            p = os.path.join(cd, "budgets", f"formal_{name}.json")
            json.dump(doc, open(p, "w"), indent=1, sort_keys=True)
            formal_b[name] = p
            log(f"formal budget {name}: {doc['limits']} sha {doc['frozen_sha256']}")
        # 4. formal runs
        runs = {}
        for name, cfg in COMBOS:
            b = formal_b[name]
            base = ["--budget", b, "--budget-sha", budget_sha(b)]
            for rep in ("A", "B"):
                d = os.path.join(cd, f"{name}_{rep}")
                rc = run_world(log, ["run", "--config", os.path.join(CFG, cfg), "--run-dir", d] + base, f"{name}_{rep}")
                runs[f"{name}_{rep}"] = {"dir": d, "rc": rc}
            if name in ("cpu64", "cuda64"):  # seed2 + crash tests on the 64x64 profile
                seed2 = cfg.replace(".json", "_seed2.json")
                d = os.path.join(cd, f"{name}_C_seed2")
                runs[f"{name}_C"] = {"dir": d, "rc": run_world(log, ["run", "--config", os.path.join(CFG, seed2), "--run-dir", d] + base, f"{name}_C")}
                for tag, tick, point in (("D", 1777, "after_step"), ("E", 2000, "after_ckpt_write")):
                    d = os.path.join(cd, f"{name}_{tag}_crash_{point}")
                    rc1 = run_world(log, ["run", "--config", os.path.join(CFG, cfg), "--run-dir", d,
                                          "--crash-at-tick", str(tick), "--crash-point", point] + base, f"{name}_{tag} crash")
                    if tag == "E":
                        with open(os.path.join(d, "checkpoints", "ckpt_000000009999.npz.tmp"), "w") as f:
                            f.write("planted half-written chunk (fault test)\n")
                    rc2 = run_world(log, ["resume", "--run-dir", d, "--budget-sha", budget_sha(b)], f"{name}_{tag} resume")
                    runs[f"{name}_{tag}"] = {"dir": d, "rc_crash": rc1, "rc": rc2}
        # 5. budget enforcement tests (V11a/b) on cpu64
        tiny = freeze({"profile": "tiny-enforcement-test", "author": "Grok Bot ALife Project - Andreeva",
                       "source": "deliberately too small (test of enforcement, gate D0-V11b)",
                       "limits": {"max_steps": 3650, "max_wall_seconds": 600, "max_rss_mib": 1024,
                                  "max_gpu_alloc_mib": 0, "max_disk_mib": 0.05}})
        tp = os.path.join(cd, "budgets", "tiny_enforcement.json")
        json.dump(tiny, open(tp, "w"), indent=1, sort_keys=True)
        d = os.path.join(cd, "cpu64_T_tiny_budget")
        runs["tiny"] = {"dir": d, "rc": run_world(log, ["run", "--config", os.path.join(CFG, "d0_env_64.json"), "--budget", tp,
                                                       "--budget-sha", tiny["frozen_sha256"], "--run-dir", d], "tiny budget")}
        edited = json.load(open(formal_b["cpu64"]))
        edited["limits"]["max_rss_mib"] += 1
        ep = os.path.join(cd, "budgets", "edited_after_freeze.json")
        json.dump(edited, open(ep, "w"), indent=1, sort_keys=True)
        runs["edited"] = {"rc": run_world(log, ["run", "--config", os.path.join(CFG, "d0_env_64.json"), "--budget", ep,
                                               "--budget-sha", edited["frozen_sha256"], "--run-dir", os.path.join(cd, "cpu64_X_edited_budget")], "edited budget")}
        runs["wrongsha"] = {"rc": run_world(log, ["run", "--config", os.path.join(CFG, "d0_env_64.json"), "--budget", formal_b["cpu64"],
                                                 "--budget-sha", "0" * 64, "--run-dir", os.path.join(cd, "cpu64_Y_wrong_sha")], "wrong sha")}
        res["runs"] = runs
        res["formal_budgets"] = {k: {"path": os.path.relpath(v, ROOT), "sha256": budget_sha(v)} for k, v in formal_b.items()}
        json.dump(res, open(os.path.join(cd, "campaign_runs.json"), "w"), indent=1, sort_keys=True)
        # 6. gates
        gates = evaluate(cd, runs, formal_b, log)
        res["gates"] = gates
        res["finished_taipei"] = now()
        json.dump(res, open(os.path.join(cd, "campaign_result.json"), "w"), indent=1, sort_keys=True)
        log("gates: " + json.dumps({k: v["verdict"] for k, v in gates.items()}))
        return 0
    finally:
        if teg is not None:
            teg.terminate()
            try:
                teg.wait(10)
            except Exception:
                teg.kill()
            log(f"tegrastats PID {teg.pid} stopped")
        release_lock(log)


def evaluate(cd, runs, formal_b, log) -> dict:
    G = {}

    def put(gid, ok, evidence):
        G[gid] = {"verdict": "PASS" if ok else "FAIL", "evidence": evidence}

    formal = [k for k in runs if k.split("_")[0] in ("cpu64", "cuda64", "cpu256", "cuda256")]
    ver = {}
    for k in formal:
        try:
            ver[k] = verify(runs[k]["dir"])
        except Exception as e:
            ver[k] = {"error": str(e), "all_internal_checks_pass": False}
    json.dump(ver, open(os.path.join(cd, "verify_all.json"), "w"), indent=1, sort_keys=True)
    led = {k: v.get("ledger", {}) for k, v in ver.items()}
    put("D0-V02a", all(l.get("violations") == 0 and l.get("max_step_rel_residual", 1) <= 1e-9 for l in led.values()),
        {k: l.get("max_step_rel_residual") for k, l in led.items()})
    put("D0-V02b", all(l.get("max_cum_rel_residual", 1) <= 1e-9 for l in led.values()),
        {k: l.get("max_cum_rel_residual") for k, l in led.items()})
    put("D0-V02c", all(v.get("events", {}).get("types", {}).get("invariant_violation", 0) == 0 and "events" in v for v in ver.values()),
        {k: v.get("events", {}).get("types", {}).get("invariant_violation", 0) for k, v in ver.items()})
    num = {}
    for be in BACKENDS:
        try:
            num[be] = json.load(open(os.path.join(cd, f"numerics_{be}.json")))
        except Exception as e:
            num[be] = {"error": str(e)}
    def nget(be, case, key):
        return num[be].get(case, {}).get(key, float("inf")) if "error" not in num[be] else float("inf")
    v3a = {f"{be}/{c}": nget(be, c, "error_perturbation_L2") for be in num for c in ("diffusion_1d_mode", "diffusion_2d_mode", "diffusion_1d_mode_256")}
    put("D0-V03a", all(x <= 0.01 for x in v3a.values()), v3a)
    v3b = {be: nget(be, "decay_source", "error_max_rel") for be in num}
    put("D0-V03b", all(x <= 0.01 for x in v3b.values()), v3b)
    v3c = {be: nget(be, "dt_halving_and_order", "dt_vs_dt_half_perturbation_L2") for be in num}
    put("D0-V03c", all(x <= 0.01 for x in v3c.values()), v3c)
    v3d = {be: nget(be, "dt_halving_and_order", "operator_order_perturbation_L2") for be in num}
    put("D0-V03d", all(x <= 0.01 for x in v3d.values()), v3d)
    v4a = {}
    names = [c[0] for c in COMBOS]
    small = [c for c in names if c.endswith("64")]
    for c in names:
        try:
            v4a[c] = compare(runs[f"{c}_A"]["dir"], runs[f"{c}_B"]["dir"])["equal"]
        except Exception as e:
            v4a[c] = {"error": str(e)}
    put("D0-V04a", all(isinstance(v, dict) and "error" not in v and all(v.values()) for v in v4a.values()), v4a)
    v4b = {}
    for c in small:
        try:
            v4b[c] = compare(runs[f"{c}_A"]["dir"], runs[f"{c}_C"]["dir"])["none_equal_science"]
        except Exception as e:
            v4b[c] = False
    put("D0-V04b", all(v4b.values()), v4b)
    v4c, v5a, v5b = {}, {}, {}
    for c in small:
        for tag in ("D", "E"):
            k = f"{c}_{tag}"
            try:
                eq = compare(runs[f"{c}_A"]["dir"], runs[k]["dir"])["all_equal"]
                rr = latest_result(runs[k]["dir"])
                v4c[k] = {"equal_to_uninterrupted": eq, "crash_rc": runs[k]["rc_crash"],
                          "verified_resimulated_commits": rr["verified_resimulated_commits"], "resume_info": rr.get("resume_info")}
                v5a[k] = ver[k]["all_internal_checks_pass"]
                if tag == "E":
                    orph = rr.get("resume_info", {}).get("orphan_files_ignored", [])
                    v5b[k] = {"orphans_ignored": orph, "from_checkpoint_tick": rr["resume_info"]["from_checkpoint_tick"]}
            except Exception as e:
                v4c[k] = {"error": str(e)}
                v5a[k] = False
    put("D0-V04c", all(isinstance(v, dict) and v.get("equal_to_uninterrupted") and v.get("crash_rc") == -9
                       and v.get("verified_resimulated_commits", 0) > 0 for v in v4c.values()), v4c)
    put("D0-V05a", all(v5a.values()), v5a)
    put("D0-V05b", all("ckpt_000000009999.npz.tmp" in v["orphans_ignored"] and "ckpt_000000002000.npz" in v["orphans_ignored"]
                       and v["from_checkpoint_tick"] == 1500 for v in v5b.values()) and len(v5b) == len(small), v5b)
    v5c = {}
    for c in small:
        d = runs[f"{c}_A"]["dir"]
        t = ver[f"{c}_A"]["events"]["types"]
        aud = open(os.path.join(d, "audit.jsonl")).read()
        cmds = dict(ver[f"{c}_A"]["journal"]["commands"])
        v5c[c] = {"applied": t.get("command_applied", 0), "rejected": t.get("command_rejected", 0),
                  "scheduled": t.get("command_scheduled", 0), "dup_same_payload_audited": "command_duplicate_same_payload" in aud,
                  "key_reuse_rejected_audited": "command_rejected_key_reuse" in aud, "journal_status": cmds}
    put("D0-V05c", all(v["applied"] == 2 and v["rejected"] == 4 and v["scheduled"] == 2 and v["dup_same_payload_audited"]
                       and v["key_reuse_rejected_audited"] and v["journal_status"].get("k-001") == "applied"
                       and v["journal_status"].get("k-002") == "applied" for v in v5c.values()), v5c)
    put("D0-V11a", runs["edited"]["rc"] == 4 and runs["wrongsha"]["rc"] == 4,
        {"edited_budget_rc": runs["edited"]["rc"], "wrong_sha_rc": runs["wrongsha"]["rc"]})
    try:
        tr = latest_result(runs["tiny"]["dir"])
        tiny_ok = runs["tiny"]["rc"] == 3 and tr["status"] == "FAIL_BUDGET" and \
            '"budget_exceeded"' in open(os.path.join(runs["tiny"]["dir"], "events.jsonl")).read()
        tev = {"rc": runs["tiny"]["rc"], "status": tr["status"], "stop_reason": tr["stop_reason"], "final_committed_tick": tr["final_committed_tick"]}
    except Exception as e:
        tiny_ok, tev = False, {"error": str(e)}
    put("D0-V11b", tiny_ok, tev)
    v11c = {}
    for k in formal:
        try:
            rr = latest_result(runs[k]["dir"])
            lim = json.load(open(formal_b[k.split("_")[0]]))["limits"]
            pk = rr["peaks_this_process"]
            v11c[k] = {"status": rr["status"], "rss_mib": pk["rss_mib"], "gpu_alloc_mib": pk["gpu_alloc_mib"],
                       "disk_mib": pk["disk_mib"], "wall_s": pk["wall_seconds"], "limits": lim,
                       "step_ms_p50": rr["timing_ms_this_process"]["step_p50"], "step_ms_p95": rr["timing_ms_this_process"]["step_p95"],
                       "commit_ms_p95": rr["timing_ms_this_process"]["commit_p95"]}
        except Exception as e:
            v11c[k] = {"error": str(e), "status": "ERROR"}
    put("D0-V11c", all(v["status"] == "COMPLETE" for v in v11c.values()), v11c)
    return G


if __name__ == "__main__":
    sys.exit(main())
