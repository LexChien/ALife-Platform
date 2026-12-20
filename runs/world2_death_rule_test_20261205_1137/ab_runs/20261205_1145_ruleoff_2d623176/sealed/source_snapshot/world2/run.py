"""Single board writer for the world2 engineering candidate.

The observer never imports this module. Biological claims remain UNASSESSED;
the environment is a numerical reference, uncoupled from CAL relative biomass.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import resource
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime

import numpy as np

from .codec import dumps, state_hash
from .contracts import load_config, validate_config
from .environment import initialize_fields, advance_fields
from .journal import Journal
from .life import initialize_organisms, advance_life, BudgetExceeded
from .lock import HeavyJobLock
from .projection import Projection, json_bytes, sha_file, save_checkpoint, seal_run, utc_now, write_new, sync_directory

PROJECT = Path(__file__).resolve().parents[1]
HASH_SCHEMA = "world2.canonical.le.v1"
TOTALS = ("daughter_births", "divisions", "division_parent_retired", "biological_deaths", "outflow")


def resources(root):
    memory = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        if key in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
            memory[key + "_bytes"] = int(value.split()[0]) * 1024
    rss = None
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            rss = int(line.split()[1]) * 1024
    return dict(memory, rss_bytes=rss, peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
                disk_free_bytes=shutil.disk_usage(root).free)


def resource_violation(usage, budgets, run_bytes=0):
    checks = (("rss_limit_bytes", usage["rss_bytes"], "rss_limit"),
              ("disk_limit_bytes", run_bytes, "run_disk_limit"))
    for key, measured, reason in checks:
        if measured > budgets[key]:
            return reason
    if usage["MemAvailable_bytes"] < budgets["min_mem_available_bytes"]:
        return "available_memory_floor"
    if usage["disk_free_bytes"] < budgets["min_disk_free_bytes"]:
        return "free_disk_floor"
    return None


def allocation_floor_violation(config, usage):
    # A deterministic lower bound for field/state/staging buffers, not an RSS
    # prediction. Reject impossible grids before allocating the first ndarray.
    minimum_buffers = config["grid"]["w"] * config["grid"]["h"] * len(config["fields"]) * 8 * 4
    if usage["rss_bytes"] + minimum_buffers > config["budgets"]["rss_limit_bytes"]:
        return "initial_array_allocation_floor"
    if minimum_buffers > usage["MemAvailable_bytes"] - config["budgets"]["min_mem_available_bytes"]:
        return "initial_available_memory_floor"
    return None


def _git(*args):
    result = subprocess.run(["git", *args], cwd=PROJECT, capture_output=True, text=True, check=True)
    return result.stdout.strip()


def freeze_sources(root, config):
    """Freeze every directly used local module/test, including untracked files."""
    files = sorted((PROJECT / "world2").glob("*.py"))
    files += sorted((PROJECT / "tests").glob("test_world2_core*.py"))
    hashes = {}
    for source in files:
        relative = source.relative_to(PROJECT).as_posix()
        data = source.read_bytes()
        hashes[relative] = hashlib.sha256(data).hexdigest()
        write_new(root / "source_snapshot" / relative, data)
    write_new(root / "source_snapshot/config.json", json_bytes(config))
    return hashes


def verify_sources(manifest):
    for relative, digest in manifest["source_hashes"].items():
        path = PROJECT / relative
        if not path.is_file() or sha_file(path) != digest:
            raise ValueError(f"resume source mismatch: {relative}; use frozen version before resuming")


def new_run_id(tag):
    if not tag or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789_" for c in tag):
        raise ValueError("tag must be lowercase ASCII letters, numbers or underscores")
    return datetime.now().strftime("%Y%m%d_%H%M_") + tag + "_" + secrets.token_hex(4)


class WorldRun:
    def __init__(self, root, config, run_id, *, mode="engineering_candidate"):
        self.root, self.config, self.run_id, self.mode = Path(root), config, run_id, mode
        self.journal = None
        self.projection = None
        self.state = None
        self.last_commit_monotonic = time.monotonic()
        self.last_usage = resources(self.root)
        self.run_bytes = 0

    @classmethod
    def create(cls, config, *, root=None, tag="live", mode="engineering_candidate", run_id=None):
        config = validate_config(config)
        if not tag or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789_" for c in tag):
            raise ValueError("tag must be lowercase ASCII letters, numbers or underscores")
        parent = Path(root) if root is not None else PROJECT / "runs/world2"
        parent.mkdir(parents=True, exist_ok=True)
        run_id = run_id or new_run_id(tag)
        if not re.fullmatch(r"\d{8}_\d{4}_[a-z0-9_]+_[0-9a-f]{8}", run_id):
            raise ValueError("invalid explicit run identity")
        directory = parent / run_id
        directory.mkdir(exist_ok=False)
        sync_directory(parent)
        self = cls(directory, config, run_id, mode=mode)
        reason = (resource_violation(self.last_usage, config["budgets"])
                  or allocation_floor_violation(config, self.last_usage))
        if reason:
            write_new(directory / "ADMISSION_REJECTED.json", json_bytes({
                "reason": reason, "resources": self.last_usage, "at_utc": utc_now()}))
            raise RuntimeError(f"resource admission rejected: {reason}")
        hashes = freeze_sources(directory, config)
        table_bytes = (PROJECT / config["parameter_gap_table"]).read_bytes()
        if hashlib.sha256(table_bytes).hexdigest() != config["parameter_gap_table_sha256"]:
            raise ValueError("parameter source table changed before source freeze")
        write_new(directory / "source_snapshot/parameter_source_gap.json", table_bytes)
        manifest = {
            "schema_version": "world2.v1", "run_id": run_id, "profile_id": config["profile_id"],
            "model_scope": "JCVI-syn3A saturating CAL growth + engineering binary division; uncoupled environment",
            "scientific_status": "UNASSESSED", "coupling_status": "uncoupled_saturating",
            "enabled_processes": config["enabled_processes"], "seed": config["seed"],
            "created_at_utc": utc_now(), "host": platform.node(), "platform": platform.platform(),
            "python": sys.version, "numpy": np.__version__, "backend": "numpy_cpu_float64",
            "git_head": _git("rev-parse", "HEAD"), "git_dirty_tracked": _git("status", "--porcelain=v1", "-uno"),
            "source_hashes": hashes, "source_digest": state_hash(hashes),
            "config": config, "config_hash": state_hash(config), "hash_schema_version": HASH_SCHEMA,
            "parameter_source_table": json.loads(table_bytes),
            "parameter_source_table_sha256": hashlib.sha256(table_bytes).hexdigest(),
            "recovery_mode": "state_delta", "recovery_detail": "complete latest scientific state and RNG in every SQLite transaction; complete NPZ checkpoints",
            "cadence": {"tick_seconds": config["tick_seconds"], "projection_hz": config["projection_hz"],
                        "mode": mode, "display_fps": "NOT_MEASURED"},
            "budgets": config["budgets"], "admission_resources": self.last_usage,
            "resource_acceptance": "EXPLORATORY; Plan49 proposed 20% RAM reserve not certified",
            "geometry": "not_mechanistic", "calibration": {"doubling_time_s": 6300,
                "source": "Breuer 2019 Fig14 population DNA fluorescence", "classification": "CAL",
                "tolerance": None, "validation_status": "UNASSESSED"},
            "units": {"time": "s", "mass": "relative_biomass", "coordinates": "ENG_grid_cell",
                      "environment_spacing": "ENG_reference_m_not_cell_diameter"},
        }
        manifest["started_utc"] = manifest["created_at_utc"]
        numerical_report = PROJECT / "runs/world2_validation/20261205_numeric_candidate_01/validation.json"
        if numerical_report.is_file():
            numerical = json.loads(numerical_report.read_text())
            source_match = all(hashes.get("world2/" + name) == digest
                               for name, digest in numerical["code_sha256"].items())
            manifest["engineering_evidence"] = {"numeric_report": str(numerical_report.relative_to(PROJECT)),
                "sha256": sha_file(numerical_report), "source_match": source_match,
                "status": numerical["status"] if source_match else "STALE_NOT_APPLICABLE",
                "scope": "CPU FP64 environmental V03a-d only; not whole world or biology"}
        write_new(directory / "manifest.json", json_bytes(manifest))
        self.log("Created engineering candidate; scientific acceptance OPEN. / 建立工程候選；科學驗收未完成。")
        seeds = np.random.SeedSequence(config["seed"]).spawn(2)
        env_rng, life_rng = [np.random.default_rng(seed) for seed in seeds]
        life = initialize_organisms(config["life"], life_rng)
        scientific = {"schema_version": "world2.science.v1", "model_version": "world2.0.1",
            "config_hash": state_hash(config), "source_digest": manifest["source_digest"],
            "tick": 0, "sim_time_s": 0.0,
            "phase": "committed_boundary", "fields": initialize_fields(config["grid"], config["fields"], env_rng),
            "life": life, "rng": {"environment": env_rng.bit_generator.state, "life": life_rng.bit_generator.state},
            "environment_ledger": {},
            "pending_commands": [], "applied_commands": [], "command_receipts": [],
        }
        scientific["environment_ledger"] = {name: {"initial_total": float(field.sum(dtype=np.float64)),
            "boundary_in_total": 0.0, "boundary_out_total": 0.0, "unit": config["fields"][name]["unit"]}
            for name, field in scientific["fields"].items()}
        events = [{"type": "founder", "id": org["id"], "parent_id": None,
                   "lineage_id": org["lineage_id"], "cause": "seeded_initial_condition",
                   "payload": {"classification": "ENG", "initial_age_s": org["age_s"],
                               "initial_mass": org["mass"], "mass_unit": org["mass_unit"]}}
                  for org in life["organisms"]]
        try:
            self.journal = Journal(directory / "journal.sqlite3")
            self.projection = Projection(directory, run_id)
            self._commit(scientific, events, "RUNNING", "initial_commit")
        except BaseException:
            self.close()
            raise
        return self

    @classmethod
    def resume(cls, directory):
        directory = Path(directory).resolve()
        manifest = json.loads((directory / "manifest.json").read_text())
        verify_sources(manifest)
        config = validate_config(manifest["config"])
        self = cls(directory, config, manifest["run_id"], mode=manifest["cadence"]["mode"])
        violation = (resource_violation(self.last_usage, config["budgets"])
                     or allocation_floor_violation(config, self.last_usage))
        if violation:
            raise RuntimeError(f"resume admission rejected: {violation}")
        self.journal = Journal(directory / "journal.sqlite3")
        try:
            state = self.journal.head()
            if not state or state_hash(state["scientific"]) != state["state_hash"]:
                raise ValueError("journal head hash mismatch; FAIL, no resimulation")
            if state["status"] in ("STOPPED", "FAILED") or (directory / "sealed/SEALED_MANIFEST.json").exists():
                raise ValueError("terminal/sealed run cannot resume; create a new run")
            if state["scientific"]["config_hash"] != manifest["config_hash"] or state["scientific"]["source_digest"] != manifest["source_digest"]:
                raise ValueError("committed state and immutable manifest disagree")
            self.state = state
            self.projection = Projection(directory, self.run_id, recovery=True)
            self.projection.publish(state["snapshot"], self.journal.iter_records("metrics"), self.journal.iter_records("events"))
            self.log("Recovered exact committed SQLite head; preserved old projections. / 從已提交權威狀態恢復；保留原投影。")
        except BaseException:
            self.close()
            raise
        return self

    def log(self, message):
        with (self.root / "run.log").open("a", encoding="utf-8") as stream:
            stream.write(f"{utc_now()} {message}\n")
            stream.flush()
            os.fsync(stream.fileno())

    def _snapshot(self, scientific, seq, last_event, digest, status, reason, wall):
        cfg, life = self.config, scientific["life"]
        processes = copy.deepcopy(life["process_status"])
        processes["environment_transport"] = {"enabled": True, "classification": "ENG",
            "source": "paired-face FP64 Euler numerical reference; fixed16 substeps",
            "measurement_status": "ENGINEERING_CANDIDATE_NOT_NUTRIENT_GROWTH_MODEL"}
        return {"schema_version": "world2.v1", "run_id": self.run_id, "profile_id": cfg["profile_id"],
            "model_scope": "seeded saturating CAL growth; engineered division; uncoupled numeric environment",
            "enabled_processes": cfg["enabled_processes"], "coupling_status": cfg["coupling_status"],
            "scientific_status": "UNASSESSED", "commit_seq": seq, "seq": seq,
            "last_event_seq": last_event, "tick": scientific["tick"], "sim_time_s": scientific["sim_time_s"],
            "tick_seconds": cfg["tick_seconds"], "status": status, "reason": reason, "wall_time": wall,
            "state_hash": digest, "hash_schema_version": HASH_SCHEMA,
            "grid": dict(cfg["grid"], fields={name: array.tolist() for name, array in scientific["fields"].items()},
                         field_units={name: spec["unit"] for name, spec in cfg["fields"].items()},
                         projection={"downsample_factor": 1, "array_order": "y,x"}),
            "coordinate_system": {"unit": "grid_cell", "classification": "ENG", "purpose": "layout_only"},
            "organisms": copy.deepcopy(life["organisms"]), "counts": copy.deepcopy(life["counts"]), "process_status": processes,
            "budgets": dict(cfg["budgets"], usage=self.last_usage, run_bytes_sampled=self.run_bytes),
            "population_cap": cfg["budgets"]["population_cap"],
            "geometry": "not_mechanistic", "diameter_nm": None,
            "ledger": {"environment": copy.deepcopy(scientific["environment_ledger"]),
                       "biomass": copy.deepcopy(life["biomass_ledger"])}}

    def _commit(self, scientific, raw_events, status, reason):
        previous = self.state
        seq = previous["commit_seq"] + 1 if previous else 0
        last_event = previous["last_event_seq"] if previous else 0
        events = []
        for raw in raw_events:
            last_event += 1
            offset = raw.get("payload", {}).get("offset_s")
            event_time = (previous["scientific"]["sim_time_s"] + offset
                          if previous and offset is not None else scientific["sim_time_s"])
            events.append(dict(raw, schema_version="world2.v1", run_id=self.run_id,
                event_seq=last_event, commit_seq=seq, tick=scientific["tick"],
                sim_time_s=event_time))
        wall, digest = utc_now(), state_hash(scientific)
        snapshot = self._snapshot(scientific, seq, last_event, digest, status, reason, wall)
        now = time.monotonic()
        metric = {key: snapshot[key] for key in ("schema_version", "run_id", "commit_seq", "tick", "sim_time_s", "wall_time", "state_hash", "process_status")}
        metric.update(scientific["life"]["counts"])
        for prefix in TOTALS + (("simulated_deaths",) if "simulated_deaths_total" in metric else ()):
            old = previous["scientific"]["life"]["counts"][prefix + "_total"] if previous else 0
            metric[prefix + "_delta"] = metric[prefix + "_total"] - old
        metric.update(steps_per_s=(1 / (now - self.last_commit_monotonic) if previous and
                      scientific["tick"] > previous["scientific"]["tick"] else None),
                      commit_ms=None, commit_ms_status="POSTCOMMIT_AUDIT_ONLY",
                      status=status, reason=reason)
        state = {"commit_seq": seq, "last_event_seq": last_event, "state_hash": digest,
                 "scientific": scientific, "status": status, "reason": reason, "snapshot": snapshot}
        if seq == 0:
            save_checkpoint(self.root, state)
        begin = time.monotonic()
        self.journal.commit(state, events, metric)
        # Treat journal commit as the point of no return, even if publication fails.
        self.state = state
        commit_ms = (time.monotonic() - begin) * 1000
        self.projection.publish(snapshot, [metric], events)
        with (self.root / "commit_telemetry.jsonl").open("ab") as stream:
            stream.write(json_bytes({"commit_seq": seq, "sqlite_commit_ms": commit_ms,
                "wall_time": utc_now(), "resource_usage": self.last_usage}))
            stream.flush()
            os.fsync(stream.fileno())
        self.last_commit_monotonic = now
        if seq and seq % self.config["checkpoint_every_commits"] == 0:
            save_checkpoint(self.root, state)
        return copy.deepcopy(snapshot)

    def step(self):
        if self.state["status"] != "RUNNING":
            raise RuntimeError("run is not RUNNING")
        self.last_usage = resources(self.root)
        if self.state["commit_seq"] % 60 == 0:
            self.run_bytes = sum(path.stat().st_size for path in self.root.rglob("*") if path.is_file())
        reason = resource_violation(self.last_usage, self.config["budgets"], self.run_bytes)
        if reason:
            return self.stop(reason)
        before = self.state["scientific"]
        scientific = copy.deepcopy(before)
        cfg, dt = self.config, self.config["tick_seconds"]
        rng = np.random.default_rng()
        rng.bit_generator.state = copy.deepcopy(before["rng"]["life"])
        try:
            scientific["life"], events, _ = advance_life(before["life"], dt, cfg["life"], rng)
            scientific["fields"], report = advance_fields(before["fields"], cfg["grid"], cfg["fields"], dt, cfg["environment_substeps"])
        except BudgetExceeded:
            return self.stop("population_cap")
        scientific["rng"]["life"] = rng.bit_generator.state
        scientific["tick"] += 1
        scientific["sim_time_s"] = scientific["tick"] * dt
        if scientific["tick"] >= 2**63:
            return self.stop("clock_int64_limit")
        for name, ledger in report["fields"].items():
            account = scientific["environment_ledger"][name]
            account["boundary_in_total"] += ledger["boundary_in"]
            account["boundary_out_total"] += ledger["boundary_out"]
            after = float(scientific["fields"][name].sum(dtype=np.float64))
            expected = account["initial_total"] + account["boundary_in_total"] - account["boundary_out_total"]
            if abs(after - expected) > 1e-9 * max(abs(expected), abs(after), 1):
                raise ArithmeticError("accumulated environmental ledger failed")
        return self._commit(scientific, events, "RUNNING", None)

    def stop(self, reason="requested_stop", *, failed=False):
        snapshot = self._commit(copy.deepcopy(self.state["scientific"]), [], "FAILED" if failed else "STOPPED", reason)
        write_new(self.root / "STOPPED", json_bytes({key: snapshot[key] for key in (
            "schema_version", "run_id", "status", "reason", "commit_seq", "last_event_seq", "state_hash", "wall_time")}))
        self.log(f"{snapshot['status']} {reason}; committed boundary preserved. / 已保留完整提交邊界。")
        return snapshot

    def seal(self):
        if self.state["status"] not in ("STOPPED", "FAILED", "PAUSED"):
            raise RuntimeError("seal requires a quiescent terminal/paused boundary")
        return seal_run(self.root, self.state, self.journal, self.projection)

    def close(self):
        try:
            if self.projection:
                self.projection.close()
        finally:
            if self.journal:
                self.journal.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(PROJECT / "configs/world2/syn3a_sat_cal_v1.json"))
    parser.add_argument("--resume")
    parser.add_argument("--tag", default="live")
    parser.add_argument("--ticks", type=int)
    parser.add_argument("--wall-seconds", type=float)
    parser.add_argument("--period-s", type=float, default=1.0)
    parser.add_argument("--runs-root", help="parent directory for the new run (default runs/world2)")
    parser.add_argument("--artificial-death-test-rule-hazard-per-s", type=float, default=None,
                        help="OPT-IN, default OFF: enable the ARTIFICIAL_TEST_RULE simulated-death rule "
                             "(not biology) with this per-second hazard; new runs only")
    args = parser.parse_args(argv)
    if args.artificial_death_test_rule_hazard_per_s is not None and args.resume:
        parser.error("the artificial death rule is frozen at creation; it cannot be set with --resume")
    if platform.system() != "Linux" or platform.machine() not in ("aarch64", "arm64"):
        parser.error("world2 execution is restricted to the board (Linux ARM64)")
    if (not math.isfinite(args.period_s) or not 0 <= args.period_s <= 60
            or args.ticks is not None and args.ticks < 0
            or args.wall_seconds is not None and (not math.isfinite(args.wall_seconds) or args.wall_seconds <= 0)):
        parser.error("period must be 0..60 s; nonnegative ticks and positive finite duration required")
    stopped = [False]
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stopped.__setitem__(0, True))
    job = None
    run_id = Path(args.resume).resolve().name if args.resume else new_run_id(args.tag)
    lock = HeavyJobLock(PROJECT / "runs/HEAVY_JOB.lock", run_id)
    lock.acquire()
    started = time.monotonic()
    try:
        if args.resume:
            job = WorldRun.resume(args.resume)
        else:
            run_config = load_config(args.config)
            if args.artificial_death_test_rule_hazard_per_s is not None:
                run_config["life"]["artificial_death"] = {
                    "enabled": True, "label": "ARTIFICIAL_TEST_RULE",
                    "hazard_per_s": args.artificial_death_test_rule_hazard_per_s}
            job = WorldRun.create(run_config, tag=args.tag, run_id=run_id,
                root=args.runs_root,
                mode="paced_live_candidate" if args.period_s >= 1 else "unpaced_engineering_test")
        print(json.dumps({"run_id": job.run_id, "path": str(job.root), "pid": os.getpid()}), flush=True)
        initial_tick = job.state["scientific"]["tick"]
        deadline = time.monotonic()
        while job.state["status"] == "RUNNING":
            if stopped[0]:
                job.stop("signal_requested_stop")
            elif args.ticks is not None and job.state["scientific"]["tick"] - initial_tick >= args.ticks:
                job.stop("requested_tick_limit")
            elif args.wall_seconds is not None and time.monotonic() - started >= args.wall_seconds:
                job.stop("requested_wall_duration")
            else:
                job.step()
            deadline += args.period_s
            if job.state["status"] == "RUNNING" and deadline > time.monotonic():
                time.sleep(deadline - time.monotonic())
        job.seal()
        print(json.dumps({"status": job.state["status"], "reason": job.state["reason"],
                          "commit_seq": job.state["commit_seq"], "state_hash": job.state["state_hash"]}), flush=True)
        return 1 if job.state["status"] == "FAILED" else 0
    except Exception as error:
        if job:
            # Preserve the original failure even if reliable storage itself is
            # unavailable. Never advance or reconstruct an uncommitted step.
            failure = {"at_utc": utc_now(), "error_type": type(error).__name__,
                       "error": str(error), "last_committed_seq": job.state["commit_seq"] if job.state else None}
            try:
                write_new(job.root / f"FAILURE_{secrets.token_hex(8)}.json", json_bytes(failure))
                if job.state and job.state["status"] == "RUNNING":
                    job.stop(f"{type(error).__name__}: {error}", failed=True)
                    job.seal()
            except Exception as preservation_error:
                print(f"Failure preserved at committed head; publication unavailable: {preservation_error}", file=sys.stderr, flush=True)
        raise
    finally:
        try:
            if job:
                job.close()
        finally:
            lock.release()


if __name__ == "__main__":
    raise SystemExit(main())
