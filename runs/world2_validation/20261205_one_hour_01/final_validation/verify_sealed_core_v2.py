#!/usr/bin/env python3
"""Independent read-only sealed world2 engineering data-integrity audit.

No simulation, Journal construction, fitting, biological acceptance or active
run access. Only an explicitly supplied quiescent sealed export is read.
"""
from __future__ import annotations

import argparse
import collections
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import sqlite3
import sys

sys.dont_write_bytecode = True
BASE_SHA = "3343baef311c91dc922a39af1b744957c3a0c0a5630021903d91721de01f45db"
BASE_PATH = Path(__file__).resolve().parents[1] / "calibration_analysis.py"
PROJECT = Path(__file__).resolve().parents[4]
EXPECTED_SOURCES = {"world2/" + name + ".py" for name in (
    "__init__", "codec", "contracts", "environment", "journal", "life", "lock",
    "numerics", "projection", "run")}
EXPECTED_SOURCES |= {"tests/test_world2_core_" + name + ".py" for name in (
    "codec", "contracts", "journal", "life", "numerics", "projection", "runner")}
TOTALS = ("founders", "daughter_births", "divisions", "division_parent_retired",
          "biological_deaths", "outflow")
DELTAS = TOTALS[1:]
TYPE_TOTAL = {"founder": "founders", "daughter_birth": "daughter_births",
              "division": "divisions", "division_parent_retired": "division_parent_retired"}
RELATIVE_LEDGER_TOLERANCE = 2e-12
ENVIRONMENT_PROCESS = {"enabled": True, "classification": "ENG",
    "source": "paired-face FP64 Euler numerical reference; fixed16 substeps",
    "measurement_status": "ENGINEERING_CANDIDATE_NOT_NUTRIENT_GROWTH_MODEL"}


def _load_base():
    if BASE_PATH.is_symlink() or hashlib.sha256(BASE_PATH.read_bytes()).hexdigest() != BASE_SHA:
        raise ValueError("pinned calibration-analysis helper source changed")
    spec = importlib.util.spec_from_file_location("world2_integrity_pinned_helpers", BASE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = _load_base()
Error = base.AnalysisError


def require(condition, message):
    if not condition:
        raise Error(message)


def equal(left, right, label):
    require(base.canonical(left) == base.canonical(right), f"mismatch: {label}")


def source_verification(root, manifest, verified, project):
    hashes = manifest.get("source_hashes")
    require(isinstance(hashes, dict) and set(hashes) == EXPECTED_SOURCES,
            "manifest must freeze exactly the supported 17 source/test files")
    for relative, digest in sorted(hashes.items()):
        frozen = "source_snapshot/" + relative
        require(frozen in verified and verified[frozen] == digest,
                f"manifest/sealed frozen source mismatch: {relative}")
        current = base.safe_file(project, relative)
        require(base.sha_file(current) == digest, f"current/frozen source mismatch: {relative}")
    require(hashlib.sha256(base.canonical(hashes)).hexdigest() == manifest.get("source_digest"),
            "manifest source_digest does not cover all source hashes")
    config_path = "source_snapshot/config.json"
    gap_path = "source_snapshot/parameter_source_gap.json"
    require(config_path in verified and gap_path in verified, "missing frozen config/parameter table")
    equal(base.parse_json(base.safe_file(root, config_path).read_bytes(), config_path),
          manifest["config"], "frozen config / manifest config")
    gap = base.safe_file(root, gap_path)
    require(base.sha_file(gap) == manifest.get("parameter_source_table_sha256"),
            "frozen parameter table SHA mismatch")
    equal(base.parse_json(gap.read_bytes(), gap_path), manifest.get("parameter_source_table"),
          "frozen parameter table / manifest content")
    return {"file_count": len(hashes), "current_manifest_frozen_match": True,
            "source_digest": manifest["source_digest"]}


def load_verified_codec(project):
    # Called only AFTER all current sources match the sealed source manifest.
    # Load this pure codec directly; never import run, Journal or simulation.
    spec = importlib.util.spec_from_file_location("world2_integrity_verified_codec", project / "world2/codec.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def expected_normalized_life_config(config):
    """Mirror only frozen life._config's two representation conversions.

    Keep every other key/value exact. Do not globally normalize numbers, sort
    scientific lists or call any life/simulation API.
    """
    require(isinstance(config, dict), "manifest life config must be an object")
    expected = dict(config)
    expected["doubling_time_s"] = base.finite(config.get("doubling_time_s"), "manifest life doubling_time_s")
    processes = config.get("enabled_processes")
    require(isinstance(processes, list) and all(isinstance(name, str) for name in processes),
            "manifest enabled_processes must be a list of strings")
    expected["enabled_processes"] = sorted(processes)
    return expected


class Accounts:
    """Keep identity history and one commit's pending partitions, no state history."""
    def __init__(self):
        self.totals = dict.fromkeys(TOTALS, 0)
        self.identities = {}
        self.living = set()
        self.partitions = {}
        self.type_counts = collections.Counter()
        self.last_time = -math.inf
        self.initial_masses = []
        self.max_offset_error_s = 0.0

    def birth_id(self, ident):
        require(ident == f"org-{len(self.identities) + 1:012d}",
                "individual ID reused, skipped or noncanonical")
        require(ident not in self.identities, "individual identity reused")

    def apply(self, event, metric, previous, tick_seconds):
        kind, ident = event.get("type"), event.get("id")
        require(kind in TYPE_TOTAL, f"unsupported or disabled event type: {kind}")
        require(isinstance(ident, str) and ident, "event lacks individual identity")
        require(event.get("schema_version") == "world2.v1", "event schema mismatch")
        require(event.get("commit_seq") == metric["commit_seq"] and event.get("tick") == metric["tick"],
                "event/metric commit or tick mismatch")
        for key in ("parent_id", "lineage_id", "cause", "payload"):
            require(key in event, f"event lacks {key}")
        payload = event["payload"]
        require(isinstance(payload, dict), "event payload must be an object")
        when = base.finite(event.get("sim_time_s"), "event.sim_time_s")
        require(self.last_time <= when <= metric["sim_time_s"] and when >= 0,
                "event time regresses or lies beyond committed clock")
        self.last_time = when
        require(metric["status"] == "RUNNING", "terminal commit contains life events")
        if kind == "founder":
            require(metric["commit_seq"] == 0 and when == 0 and previous is None,
                    "founder event outside initial boundary")
            require(event["parent_id"] is None and event["lineage_id"] == ident,
                    "founder lineage/parent mismatch")
            require(event["cause"] == "seeded_initial_condition", "unknown founder cause")
            self.birth_id(ident)
            mass = base.finite(payload.get("initial_mass"), "founder.initial_mass")
            age = base.finite(payload.get("initial_age_s"), "founder.initial_age_s")
            require(mass > 0 and age >= 0 and payload.get("mass_unit") == "relative_biomass",
                    "invalid founder mass/age/unit")
            self.initial_masses.append(mass)
            self.identities[ident] = {"parent_id": None, "lineage_id": ident,
                                      "gen": 0, "birth_mass": 1.0, "initial_age_s": age}
            self.living.add(ident)
        else:
            require(previous is not None, "life transition before initial commit")
            offset = base.finite(payload.get("offset_s"), "event.offset_s")
            require(0 <= offset <= tick_seconds, "event offset outside macrostep")
            expected_time = previous["sim_time_s"] + offset
            self.max_offset_error_s = max(self.max_offset_error_s, abs(when - expected_time))
            require(when == expected_time, "event absolute time differs from start + offset")
            if kind == "daughter_birth":
                parent = event["parent_id"]
                require(parent in self.partitions, "daughter lacks exact parent division")
                part = self.partitions[parent]
                require(part["retired"] and ident in part["daughter_ids"] and ident not in part["born"],
                        "daughter absent from parent partition or duplicated/before retirement")
                require(part["commit"] == event["commit_seq"] and part["time"] == when,
                        "daughter not born at exact parent division boundary")
                require(event["lineage_id"] == self.identities[parent]["lineage_id"], "daughter lineage mismatch")
                require(event["cause"] == "binary_division", "unknown daughter cause")
                self.birth_id(ident)
                mass = base.finite(payload.get("birth_mass"), "daughter.birth_mass")
                index = part["daughter_ids"].index(ident)
                require(mass == part["daughter_masses"][index] and payload.get("mass_unit") == "relative_biomass",
                        "daughter mass differs from exact parent allocation")
                self.identities[ident] = {"parent_id": parent, "lineage_id": event["lineage_id"],
                    "gen": self.identities[parent]["gen"] + 1, "birth_mass": mass, "initial_age_s": 0.0}
                self.living.add(ident)
                part["born"].add(ident)
            else:
                require(ident in self.living, "event on unknown or already retired identity")
                known = self.identities[ident]
                require(event["parent_id"] == known["parent_id"] and event["lineage_id"] == known["lineage_id"],
                        "parent event identity metadata differs from birth")
                if kind == "division":
                    require(ident not in self.partitions and not known.get("divided"), "duplicate parent division")
                    require(event["cause"] == "engineering_binary_partition", "unknown division cause")
                    daughters = payload.get("daughter_ids")
                    masses = payload.get("daughter_masses")
                    require(isinstance(daughters, list) and len(daughters) == 2 and len(set(daughters)) == 2,
                            "division must name exactly two unique daughters")
                    require(all(isinstance(child, str) and child not in self.identities for child in daughters),
                            "partition reuses a known daughter identity")
                    require(isinstance(masses, list) and len(masses) == 2, "partition requires two masses")
                    masses = [base.finite(value, "partition.mass") for value in masses]
                    parent_mass = base.finite(payload.get("parent_mass"), "partition.parent_mass")
                    require(parent_mass > 0 and all(value > 0 for value in masses), "nonpositive partition mass")
                    require(parent_mass >= 2 * known["birth_mass"] and masses[0] == parent_mass / 2 and
                            masses[1] == parent_mass - masses[0] and math.fsum(masses) == parent_mass and
                            payload.get("partition_residual") == 0 and payload.get("mass_unit") == "relative_biomass",
                            "binary partition does not conserve exact relative biomass")
                    known["divided"] = True
                    self.partitions[ident] = {"commit": event["commit_seq"], "time": when,
                        "daughter_ids": daughters, "daughter_masses": masses, "retired": False, "born": set()}
                else:
                    require(ident in self.partitions, "retirement without exact division")
                    part = self.partitions[ident]
                    require(not part["retired"] and part["time"] == when and part["commit"] == event["commit_seq"],
                            "retirement does not match exact parent division")
                    require(event["cause"] == "retired_by_division" and payload.get("biological_death") is False,
                            "division retirement incorrectly marked as biological death")
                    part["retired"] = True
                    self.living.remove(ident)
        self.totals[TYPE_TOTAL[kind]] += 1
        self.type_counts[kind] += 1

    def end_commit(self):
        for part in self.partitions.values():
            require(part["retired"] and part["born"] == set(part["daughter_ids"]),
                    "incomplete parent retirement or two-daughter division at commit boundary")
        self.partitions.clear()


def validate_metric(metric, previous, accounts, config, head):
    seq = base.integer(metric.get("commit_seq"), "metric.commit_seq")
    tick = base.integer(metric.get("tick"), "metric.tick")
    when = base.finite(metric.get("sim_time_s"), "metric.sim_time_s")
    require(metric.get("schema_version") == "world2.v1" and when == tick * config["tick_seconds"],
            "metric schema or clock mismatch")
    require(isinstance(metric.get("state_hash"), str) and len(metric["state_hash"]) == 64,
            "invalid metric state hash")
    status = metric.get("status")
    require(status in ("RUNNING", "STOPPED", "FAILED", "PAUSED"), "unknown metric status")
    if previous is None:
        require(seq == 0 and tick == 0 and when == 0 and status == "RUNNING", "invalid initial commit")
    elif status == "RUNNING":
        require(previous["status"] == "RUNNING" and tick == previous["tick"] + 1,
                "RUNNING clock does not advance exactly one tick")
    else:
        require(seq == head and previous["status"] == "RUNNING" and tick == previous["tick"] and
                metric["state_hash"] == previous["state_hash"], "terminal boundary changed scientific state")
    for prefix in TOTALS:
        key = prefix + "_total"
        value = base.integer(metric.get(key), key)
        require(value == accounts.totals[prefix], f"metric total differs from accumulated events: {key}")
        if previous:
            require(value >= previous[key], f"cumulative total regressed: {key}")
    require(metric["founders_total"] == config["life"]["founders"], "founder account differs from config")
    require({key for key in metric if key.endswith("_delta")} == {prefix + "_delta" for prefix in DELTAS},
            "unknown or missing metric delta field")
    for prefix in DELTAS:
        expected = metric[prefix + "_total"] - (previous[prefix + "_total"] if previous else 0)
        require(base.integer(metric[prefix + "_delta"], prefix + "_delta") == expected,
                f"delta is not current minus previous cumulative total: {prefix}")
    alive = base.integer(metric.get("alive"), "metric.alive")
    growing = base.integer(metric.get("growing"), "metric.growing")
    arrested = base.integer(metric.get("arrested"), "metric.arrested")
    require(alive == metric["founders_total"] + metric["daughter_births_total"] -
            metric["division_parent_retired_total"] - metric["biological_deaths_total"] - metric["outflow_total"],
            "population identity account does not close")
    require(alive == len(accounts.living) and growing + arrested == alive, "living/state count identity mismatch")
    require(metric["daughter_births_total"] == 2 * metric["divisions_total"] and
            metric["division_parent_retired_total"] == metric["divisions_total"], "binary division totals disagree")
    require(metric["biological_deaths_total"] == metric["outflow_total"] == 0, "disabled death/outflow has nonzero count")
    processes = metric.get("process_status", {})
    for name, expected in (("biological_death", "GAP_DISABLED"), ("outflow", "ENG_DISABLED")):
        process = processes.get(name, {})
        require(process.get("enabled") is False and process.get("measurement_status") == expected,
                f"disabled {name} falsely presented as measured")
    if previous:
        equal(processes, previous["process_status"], "process status changed within immutable run")


def compare_latest(state, snapshot, last_metric, manifest, seal, accounts, codec):
    require(isinstance(state, dict) and state.get("commit_seq") == seal["commit_seq"] and
            state.get("last_event_seq") == seal["last_event_seq"] and state.get("state_hash") == seal["state_hash"],
            "SQLite latest-state metadata disagrees with seal")
    equal(state.get("snapshot"), snapshot, "SQLite full snapshot / sealed state projection")
    for key in ("status", "reason"):
        equal(state.get(key), snapshot.get(key), f"SQLite state / snapshot {key}")
    science = state.get("scientific")
    require(isinstance(science, dict) and codec.state_hash(science) == seal["state_hash"],
            "complete latest scientific state including RNG fails recomputed hash")
    require(science.get("config_hash") == manifest["config_hash"] and
            science.get("source_digest") == manifest["source_digest"], "scientific provenance hash mismatch")
    require(science.get("schema_version") == "world2.science.v1" and science.get("phase") == "committed_boundary",
            "latest scientific schema or transaction phase mismatch")
    require(isinstance(science.get("rng"), dict) and set(science["rng"]) == {"environment", "life"},
            "latest scientific state lacks complete named RNG states")
    for key in ("tick", "sim_time_s"):
        equal(science.get(key), snapshot.get(key), f"scientific / snapshot {key}")
    for key in ("schema_version", "run_id", "commit_seq", "tick", "sim_time_s", "wall_time", "state_hash",
                "status", "reason", "process_status"):
        equal(last_metric.get(key), snapshot.get(key), f"final metric / snapshot {key}")
    life = science.get("life", {})
    equal(life.get("counts"), life.get("counters"), "life counts / counters")
    equal(life.get("counts"), snapshot.get("counts"), "scientific / snapshot counts")
    equal(life.get("life_config"), expected_normalized_life_config(manifest["config"]["life"]),
          "scientific life config / frozen manifest normalization")
    require(isinstance(life.get("process_status"), dict), "missing authoritative life process status")
    for name, classification, measured in (("calibrated_growth", "CAL", "CALIBRATED_NOT_VALIDATED"),
            ("binary_division", "ENG", "ENGINEERING_RULE_NOT_BIOLOGICAL_VALIDATION")):
        process = life["process_status"].get(name, {})
        require(process.get("enabled") is True and process.get("classification") == classification and
                process.get("measurement_status") == measured, f"CAL/ENG process boundary violated: {name}")
    expected_processes = dict(life["process_status"], environment_transport=ENVIRONMENT_PROCESS)
    equal(snapshot.get("process_status"), expected_processes, "snapshot / authoritative scientific process status")
    for key, value in snapshot["counts"].items():
        equal(last_metric.get(key), value, f"final metric / snapshot {key}")
    equal(life.get("organisms"), snapshot.get("organisms"), "scientific / snapshot organisms")
    organisms = life.get("organisms")
    require(isinstance(organisms, list), "missing latest organism roster")
    ids = [org.get("id") for org in organisms]
    require(len(ids) == len(set(ids)) and set(ids) == accounts.living, "final roster differs from event identity ledger")
    require(life.get("next_id") == len(accounts.identities) + 1, "final next_id reuses or skips identity")
    require(all(org.get("growth_state") in ("growing", "arrested") for org in organisms), "unknown organism growth state")
    growing = sum(org["growth_state"] == "growing" for org in organisms)
    require(life["counts"].get("growing") == growing and life["counts"].get("arrested") == len(organisms) - growing,
            "growing/arrested counts disagree with complete organism roster")
    masses = []
    for org in organisms:
        known = accounts.identities[org["id"]]
        for key in ("parent_id", "lineage_id", "gen", "birth_mass"):
            equal(org.get(key), known[key], f"final organism / observed birth {key}")
        mass = base.finite(org.get("mass"), "organism.mass")
        require(mass > 0 and org.get("mass_unit") == "relative_biomass", "invalid final organism mass/unit")
        masses.append(mass)
    ledger = life.get("biomass_ledger", {})
    equal(snapshot.get("ledger", {}).get("biomass"), ledger, "snapshot / scientific biomass ledger")
    equal(snapshot.get("ledger", {}).get("environment"), science.get("environment_ledger"),
          "snapshot / scientific environment ledger")
    initial = math.fsum(accounts.initial_masses)
    require(ledger.get("initial_biomass") == initial and ledger.get("mass_unit") == "relative_biomass",
            "founder initial biomass differs from ledger")
    external = base.finite(ledger.get("external_biomass_input_total"), "external CAL biomass input")
    require(external >= 0, "negative external biomass input")
    total = math.fsum(masses)
    residual = total - (initial + external)
    require(abs(residual) <= RELATIVE_LEDGER_TOLERANCE * max(abs(total), abs(initial + external), 1),
            "accumulated final biomass ledger does not close")
    cfg = manifest["config"]
    require(isinstance(science.get("fields"), dict) and set(science["fields"]) == set(cfg["fields"]),
            "scientific field names differ from frozen config")
    for name, array in science["fields"].items():
        require(isinstance(array, codec.np.ndarray) and array.shape == (cfg["grid"]["h"], cfg["grid"]["w"]) and
                array.dtype == codec.np.dtype("float64"), f"scientific field shape/dtype differs from frozen config: {name}")
    expected_grid = dict(cfg["grid"], fields={name: array.tolist() for name, array in science["fields"].items()},
                         field_units={name: spec["unit"] for name, spec in cfg["fields"].items()},
                         projection={"downsample_factor": 1, "array_order": "y,x"})
    equal(snapshot.get("grid"), expected_grid, "final snapshot fields / complete scientific arrays")
    environment_residuals = {}
    for name, array in science["fields"].items():
        account = science["environment_ledger"][name]
        observed = float(array.sum(dtype="float64"))
        expected = account["initial_total"] + account["boundary_in_total"] - account["boundary_out_total"]
        environment_residuals[name] = observed - expected
        require(abs(observed - expected) <= 1e-9 * max(abs(observed), abs(expected), 1),
                f"final environment ledger does not close: {name}")
    return {"recomputed_complete_scientific_state_hash": seal["state_hash"], "includes_rng": True,
            "biomass_residual": residual, "biomass_relative_tolerance": RELATIVE_LEDGER_TOLERANCE,
            "environment_residuals": environment_residuals, "environment_relative_tolerance": 1e-9}


def verify(root, project=PROJECT):
    seal_manifest_sha = base.sha_file(base.safe_file(root, "SEALED_MANIFEST.json"))
    verifier_source_sha = base.sha_file(Path(__file__).resolve())
    seal, manifest, snapshot, index, verified = base.verify_seal(root)
    # A complete sealed export cannot silently contain an unlisted file or WAL.
    inventory = set()
    for path in root.rglob("*"):
        require(not path.is_symlink(), "symlink in sealed inventory")
        if path.is_file():
            inventory.add(path.relative_to(root).as_posix())
    require(inventory == set(verified) | {"SEALED_MANIFEST.json"}, "unlisted or missing sealed file")
    require("journal.sqlite3" in verified, "sealed SQLite authority missing")
    require(snapshot.get("hash_schema_version") == manifest.get("hash_schema_version") == "world2.canonical.le.v1",
            "unsupported scientific hash schema")
    source_report = source_verification(root, manifest, verified, project)
    codec = load_verified_codec(project)
    for kind in ("metrics", "events"):
        for segment in index.get(kind + "_segments", []):
            require(segment.get("visible_bytes") == base.safe_file(root, segment.get("path")).stat().st_size,
                    "complete sealed segment contains bytes outside visibility watermark")
    diagnostics = {}
    metrics = base.indexed_rows(root, index, verified, "metrics", diagnostics)
    events = base.indexed_rows(root, index, verified, "events", diagnostics)
    next_event = next(events, None)
    dbpath = base.safe_file(root, "journal.sqlite3")
    connection = sqlite3.connect(dbpath.as_uri() + "?mode=ro&immutable=1", uri=True,
                                 isolation_level=None, timeout=0)
    accounts, previous, metric_count, event_count = Accounts(), None, 0, 0
    try:
        connection.execute("PRAGMA query_only=ON")
        integrity = connection.execute("PRAGMA integrity_check").fetchall()
        require(integrity == [("ok",)], f"SQLite integrity_check failed: {integrity}")
        require(connection.execute("PRAGMA foreign_key_check").fetchone() is None, "SQLite foreign key failure")
        dbmetrics = connection.execute("SELECT seq,state_hash,metric_json FROM commits ORDER BY seq")
        dbevents = connection.execute("SELECT event_seq,commit_seq,body_json FROM events ORDER BY event_seq")
        for metric in metrics:
            seq = metric["commit_seq"]
            require(seq == metric_count, "metric commit sequence does not start at zero and remain contiguous")
            dbmetric = dbmetrics.fetchone()
            require(dbmetric is not None and dbmetric[0] == seq and dbmetric[1] == metric.get("state_hash"),
                    "SQLite / projection commit metadata mismatch")
            equal(base.parse_json(dbmetric[2], "SQLite metric_json"), metric, "SQLite / projection full metric row")
            while next_event is not None and next_event["commit_seq"] == seq:
                dbevent = dbevents.fetchone()
                require(dbevent is not None and dbevent[:2] == (next_event["event_seq"], seq),
                        "SQLite / projection event metadata mismatch")
                equal(base.parse_json(dbevent[2], "SQLite body_json"), next_event, "SQLite / projection full event row")
                require(next_event["event_seq"] == event_count + 1, "event sequence incomplete")
                accounts.apply(next_event, metric, previous, manifest["config"]["tick_seconds"])
                event_count += 1
                next_event = next(events, None)
            require(next_event is None or next_event["commit_seq"] > seq, "event skipped its metric commit")
            accounts.end_commit()
            validate_metric(metric, previous, accounts, manifest["config"], seal["commit_seq"])
            previous, metric_count = metric, metric_count + 1
        require(previous is not None and previous["status"] in ("STOPPED", "FAILED", "PAUSED"),
                "sealed export lacks a quiescent terminal/paused metric")
        require(next_event is None and dbmetrics.fetchone() is None and dbevents.fetchone() is None,
                "unmatched SQLite or projected history remains")
        require(metric_count == seal["commit_seq"] + 1 and event_count == seal["last_event_seq"],
                "history does not reach exact sealed watermarks")
        require(all(stat["incomplete_visible_tail_bytes_ignored"] == 0 for stat in diagnostics.values()),
                "incomplete visible JSONL tail in complete sealed export")
        rows = connection.execute("SELECT singleton,commit_seq,body FROM latest_state").fetchall()
        require(len(rows) == 1 and rows[0][:2] == (1, seal["commit_seq"]), "SQLite latest-state head mismatch")
        state = codec.loads(bytes(rows[0][2]))
        latest = compare_latest(state, snapshot, previous, manifest, seal, accounts, codec)
        checkpoints = [relative for relative in verified if relative.startswith("checkpoints/") and relative.endswith(".npz")]
        require(len(checkpoints) == 1, "sealed export must contain one final complete checkpoint")
        checkpoint = checkpoints[0]
        metadata_path = checkpoint[:-4] + ".json"
        require(metadata_path in verified, "missing final checkpoint metadata")
        metadata = base.parse_json(base.safe_file(root, metadata_path).read_bytes(), metadata_path)
        require(metadata.get("schema_version") == "world2.checkpoint.v1" and metadata.get("path") == checkpoint and
                metadata.get("sha256") == verified[checkpoint] and metadata.get("commit_seq") == seal["commit_seq"] and
                metadata.get("last_event_seq") == seal["last_event_seq"] and metadata.get("state_hash") == seal["state_hash"],
                "final checkpoint metadata mismatch")
        require(codec.dumps(codec.load_checkpoint_npz(base.safe_file(root, checkpoint))) == codec.dumps(state),
                "complete final NPZ checkpoint differs from SQLite latest state")
    finally:
        connection.close()
    if snapshot["status"] in ("STOPPED", "FAILED"):
        require("STOPPED" in verified, "terminal marker absent from sealed export")
    if "STOPPED" in verified:
        marker = base.parse_json(base.safe_file(root, "STOPPED").read_bytes(), "STOPPED")
        for key in ("schema_version", "run_id", "status", "reason", "commit_seq", "last_event_seq", "state_hash", "wall_time"):
            equal(marker.get(key), snapshot.get(key), f"terminal marker / sealed snapshot {key}")
    # Recheck seal contents and current-code identity after all reads, preventing
    # a changed input/source during the audit from receiving a PASS.
    for relative, digest in verified.items():
        require(base.sha_file(base.safe_file(root, relative)) == digest, f"sealed file changed during audit: {relative}")
    require(base.sha_file(base.safe_file(root, "SEALED_MANIFEST.json")) == seal_manifest_sha,
            "SEALED_MANIFEST changed during audit")
    require({path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()} == inventory,
            "sealed inventory changed during audit")
    source_verification(root, manifest, verified, project)
    require(base.sha_file(BASE_PATH) == BASE_SHA, "helper changed during audit")
    require(base.sha_file(Path(__file__).resolve()) == verifier_source_sha, "verifier changed during audit")
    return {"schema_version": "world2.sealed_core_integrity.v1", "status": "PASS",
        "scope": "ENGINEERING_DATA_INTEGRITY_ONLY", "scientific_status": "UNASSESSED",
        "biological_validation": False, "calibration_agreement_is_validation": False,
        "run_id": seal["run_id"], "commit_seq": seal["commit_seq"], "last_event_seq": event_count,
        "state_hash": seal["state_hash"], "tick": snapshot["tick"], "sim_time_s": snapshot["sim_time_s"],
        "run_status": snapshot["status"], "stop_reason": snapshot["reason"],
        "created_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "verifier_source_sha256": verifier_source_sha, "helper_source_sha256": BASE_SHA,
        "sealed_manifest_sha256": seal_manifest_sha,
        "verifier_revision": "v2_targeted_frozen_life_config_representation",
        "life_config_comparison": "Only manifest doubling_time_s -> float and enabled_processes -> sorted list, as frozen life._config; all other values exact canonical comparison",
        "sealed_file_count": len(verified), "source_verification": source_report,
        "sqlite": {"uri_mode": "ro&immutable=1", "query_only": True, "integrity_check": "ok",
                   "foreign_key_check": "ok", "metrics_rows_equal_projection": metric_count,
                   "events_rows_equal_projection": event_count, "writes_or_Journal_instantiation": False},
        "streams": diagnostics, "final_counts": snapshot["counts"],
        "event_type_counts": dict(accounts.type_counts), "unique_individual_ids": len(accounts.identities),
        "event_offset_max_error_s": accounts.max_offset_error_s,
        "checks": {name: "PASS" for name in (
            "all_sealed_file_sha256", "current_manifest_frozen_17_source_hashes", "manifest_config_gap_table",
            "run_index_snapshot_marker_watermarks", "contiguous_metrics_and_events", "every_total_and_delta_from_events",
            "living_and_binary_partition_identities", "unique_birth_ids_lineage_and_exact_two_daughters",
            "retirement_is_not_death", "event_clock_and_within_step_offsets", "sqlite_integrity_and_projection_rows",
            "latest_full_scientific_hash_including_rng", "final_snapshot_fields_counts_clock",
            "final_npz_equals_sqlite_complete_state", "final_biomass_and_environment_ledgers", "unchanged_inputs_after_audit")},
        "latest_state": latest,
        "limitations": ["Engineering data integrity only; CAL 105 min is an input, not independent biological validation.",
            "Does not certify one-hour duration, observer invariance, FPS, resource headroom or biological mechanisms.",
            "Only latest full scientific state is recomputed; prior commit hashes are cross-checked between SQLite and projections, not reconstructed from complete historical states."]}


def write_reports(output, report):
    output.mkdir(parents=True, exist_ok=True)
    paths = [output / "integrity_report.json", output / "integrity_report.md"]
    require(not any(os.path.lexists(path) for path in paths), "exclusive reports already exist")
    prose = ("# 封存核心資料完整性／Sealed core data integrity\n\n"
        f"狀態／Status: {report['status']}; scope: ENGINEERING_DATA_INTEGRITY_ONLY.\n\n"
        "ZH：只驗證封存工程資料與帳務一致性；不構成生物學驗證，也不認證時長、觀測者、FPS 或資源餘裕。"
        "105 分鐘仍為 CAL 輸入；scientific_status=UNASSESSED。\n\n"
        "EN: This verifies sealed engineering data and accounting consistency only. It does not certify biological validity, "
        "duration, observer invariance, FPS or resource headroom. The 105-minute value remains a CAL input.\n\n")
    if report["status"] == "PASS":
        prose += (f"Run: {report['run_id']}; commit {report['commit_seq']}; tick {report['tick']}; "
            f"sim_time_s={report['sim_time_s']}; events={report['last_event_seq']}.\n\n"
            f"State hash: `{report['state_hash']}`.\n\n"
            f"逐檔／Per-file SHA: {report['sealed_file_count']}; frozen/current sources: 17; "
            "SQLite read-only immutable integrity_check=ok. Every projected metric/event row matches SQLite.\n\n"
            "全歷史計數、增量、出生 ID、父代退役與兩子代、實際事件時刻均互證。最新完整科學狀態（含 RNG）重算 hash，"
            "最終快照欄位、計數、時鐘與 NPZ 全狀態一致。\n\n"
            "Historical counts, deltas, birth identities, parent retirement and exact two-daughter partitions, and actual event times "
            "were cross-checked. The complete latest scientific hash includes RNG; final fields/counts/clock and full NPZ state agree.\n\n"
            "先前 commit hash 僅在 SQLite 與投影間互證；沒有完整歷史科學狀態可逐筆重算。"
            "Prior hashes are cross-checked across SQLite/projection; historical full states are not reconstructed.\n")
    else:
        prose += "驗證錯誤／Verification error: " + report.get("error", "unknown") + "\n"
    payloads = [json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False).encode() + b"\n", prose.encode()]
    reserved = []
    try:
        for path in paths:
            reserved.append((path, os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)))
    except BaseException:
        for path, fd in reserved:
            os.close(fd)
            path.unlink()
        raise
    for (_, fd), data in zip(reserved, payloads):
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    descriptor = os.open(output, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return paths


def self_test():
    """Synthetic only; no run, simulator or SQLite journal object is opened."""
    import copy
    import tempfile
    import unittest

    def event(kind, ident, parent=None):
        payload = {"offset_s": 2.5}
        if kind == "founder":
            payload = {"initial_mass": 1.0, "initial_age_s": 0.0, "mass_unit": "relative_biomass"}
        elif kind == "division":
            payload.update(parent_mass=2.0, daughter_ids=["org-000000000002", "org-000000000003"],
                           daughter_masses=[1.0, 1.0], partition_residual=0.0, mass_unit="relative_biomass")
        elif kind == "division_parent_retired":
            payload["biological_death"] = False
        elif kind == "daughter_birth":
            payload.update(birth_mass=1.0, mass_unit="relative_biomass")
        return {"schema_version": "world2.v1", "type": kind, "id": ident, "parent_id": parent,
            "lineage_id": "org-000000000001", "cause": {"founder": "seeded_initial_condition",
                "division": "engineering_binary_partition", "division_parent_retired": "retired_by_division",
                "daughter_birth": "binary_division"}.get(kind, "unknown"), "payload": payload,
            "commit_seq": 0 if kind == "founder" else 1, "tick": 0 if kind == "founder" else 1,
            "sim_time_s": 0.0 if kind == "founder" else 2.5}

    def metric(seq, totals):
        row = {prefix + "_total": totals.get(prefix, 0) for prefix in TOTALS}
        row.update(schema_version="world2.v1", commit_seq=seq, tick=seq, sim_time_s=seq * 10.,
            state_hash="a" * 64, status="RUNNING", alive=1 + totals.get("divisions", 0),
            growing=1 + totals.get("divisions", 0), arrested=0,
            process_status={"biological_death": {"enabled": False, "measurement_status": "GAP_DISABLED"},
                            "outflow": {"enabled": False, "measurement_status": "ENG_DISABLED"}})
        row.update({prefix + "_delta": totals.get(prefix, 0) for prefix in DELTAS})
        return row

    class Synthetic(unittest.TestCase):
        def fixture(self, root):
            """Manually authored toy export; never calls any simulator API."""
            config = base.parse_json((PROJECT / "configs/world2/syn3a_sat_cal_v1.json").read_bytes(), "synthetic config")
            config["grid"].update(w=1, h=1)
            config["life"]["grid"].update(w=1, h=1)
            config["life"].update(founders=1, founder_phase_mode="zero")
            manifest = {"run_id": "synthetic", "profile_id": "syn3a_sat_cal_v1", "coupling_status": "uncoupled_saturating",
                "scientific_status": "UNASSESSED", "config": config, "hash_schema_version": "world2.canonical.le.v1"}
            manifest["config_hash"] = hashlib.sha256(base.canonical(config)).hexdigest()
            hashes, verified = {}, {}
            def put(relative, payload):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(payload)
                return path
            for relative in sorted(EXPECTED_SOURCES):
                payload = (PROJECT / relative).read_bytes()
                hashes[relative] = hashlib.sha256(payload).hexdigest()
                put("source_snapshot/" + relative, payload)
                verified["source_snapshot/" + relative] = hashes[relative]
            manifest["source_hashes"] = hashes
            manifest["source_digest"] = hashlib.sha256(base.canonical(hashes)).hexdigest()
            put("source_snapshot/config.json", base.canonical(config))
            verified["source_snapshot/config.json"] = base.sha_file(root / "source_snapshot/config.json")
            gap = (PROJECT / config["parameter_gap_table"]).read_bytes()
            put("source_snapshot/parameter_source_gap.json", gap)
            verified["source_snapshot/parameter_source_gap.json"] = hashlib.sha256(gap).hexdigest()
            manifest["parameter_source_table_sha256"] = hashlib.sha256(gap).hexdigest()
            manifest["parameter_source_table"] = base.parse_json(gap, "synthetic source table")
            source_verification(root, manifest, verified, PROJECT)
            codec = load_verified_codec(PROJECT)
            counts = {prefix + "_total": int(prefix == "founders") for prefix in TOTALS}
            counts.update(alive=1, growing=1, arrested=0)
            org = {"id": "org-000000000001", "parent_id": None, "lineage_id": "org-000000000001",
                "gen": 0, "mass": 1.0, "birth_mass": 1.0, "mass_unit": "relative_biomass",
                "age_s": 0.0, "x": .5, "y": .5, "growth_state": "growing"}
            ledger = {"initial_biomass": 1.0, "external_biomass_input_total": 0.0, "mass_unit": "relative_biomass"}
            processes = metric(0, {"founders": 1})["process_status"]
            processes.update(calibrated_growth={"enabled": True, "classification": "CAL", "measurement_status": "CALIBRATED_NOT_VALIDATED"},
                             binary_division={"enabled": True, "classification": "ENG", "measurement_status": "ENGINEERING_RULE_NOT_BIOLOGICAL_VALIDATION"})
            projected_processes = dict(processes, environment_transport=ENVIRONMENT_PROCESS)
            environment = {"resource_reference": {"initial_total": 1.0, "boundary_in_total": 0.0,
                "boundary_out_total": 0.0, "unit": config["fields"]["resource_reference"]["unit"]}}
            science = {"schema_version": "world2.science.v1", "phase": "committed_boundary", "tick": 0,
                "sim_time_s": 0.0, "config_hash": manifest["config_hash"], "source_digest": manifest["source_digest"],
                "fields": {"resource_reference": codec.np.array([[1.0]], dtype="float64")},
                "rng": {"environment": {"synthetic": True}, "life": {"synthetic": True}},
                "environment_ledger": environment,
                "life": {"counts": counts, "counters": copy.deepcopy(counts), "life_config": expected_normalized_life_config(config["life"]),
                    "organisms": [org], "next_id": 2, "biomass_ledger": ledger, "process_status": processes}}
            digest = codec.state_hash(science)
            snapshot = {"schema_version": "world2.v1", "run_id": "synthetic", "profile_id": "syn3a_sat_cal_v1",
                "coupling_status": "uncoupled_saturating", "scientific_status": "UNASSESSED", "commit_seq": 1,
                "seq": 1, "last_event_seq": 1, "tick": 0, "sim_time_s": 0.0, "tick_seconds": 10,
                "state_hash": digest, "hash_schema_version": "world2.canonical.le.v1", "status": "STOPPED",
                "reason": "synthetic_only", "wall_time": "2026-12-05T00:00:00Z", "counts": counts,
                "process_status": projected_processes, "organisms": [org], "ledger": {"environment": environment, "biomass": ledger},
                "grid": dict(config["grid"], fields={"resource_reference": [[1.0]]},
                    field_units={"resource_reference": config["fields"]["resource_reference"]["unit"]},
                    projection={"downsample_factor": 1, "array_order": "y,x"})}
            state = {"commit_seq": 1, "last_event_seq": 1, "state_hash": digest, "scientific": science,
                "status": "STOPPED", "reason": "synthetic_only", "snapshot": snapshot}
            m0 = metric(0, {"founders": 1})
            m0.update(run_id="synthetic", state_hash=digest, wall_time=snapshot["wall_time"], reason="initial_commit",
                      process_status=projected_processes)
            m1 = copy.deepcopy(m0)
            m1.update(commit_seq=1, status="STOPPED", reason="synthetic_only")
            founder = event("founder", org["id"])
            founder.update(run_id="synthetic", event_seq=1)
            put("manifest.json", base.canonical(manifest))
            put("state/latest.json", base.canonical(snapshot))
            put("STOPPED", base.canonical({key: snapshot[key] for key in (
                "schema_version", "run_id", "status", "reason", "commit_seq", "last_event_seq", "state_hash", "wall_time")}))
            index = {"schema_version": "world2.v1", "run_id": "synthetic", "committed_through_commit_seq": 1,
                     "last_event_seq": 1}
            for kind, rows in (("metrics", [m0, m1]), ("events", [founder])):
                relative = "projection/" + kind + ".jsonl"
                path = put(relative, b"".join(base.canonical(row) + b"\n" for row in rows))
                segment = {"path": relative, "visible_bytes": path.stat().st_size, "sealed": True,
                    "sha256": base.sha_file(path), "first_commit_seq": rows[0]["commit_seq"],
                    "last_commit_seq": rows[-1]["commit_seq"]}
                if kind == "events":
                    segment.update(first_event_seq=1, last_event_seq=1)
                index[kind + "_segments"] = [segment]
            put("projection/index.json", base.canonical(index))
            with sqlite3.connect(root / "journal.sqlite3") as connection:
                connection.executescript("CREATE TABLE commits(seq INTEGER PRIMARY KEY,state_hash TEXT,metric_json TEXT);"
                    "CREATE TABLE events(event_seq INTEGER PRIMARY KEY,commit_seq INTEGER,body_json TEXT);"
                    "CREATE TABLE latest_state(singleton INTEGER PRIMARY KEY,commit_seq INTEGER,body BLOB);")
                for row in (m0, m1):
                    connection.execute("INSERT INTO commits VALUES (?,?,?)", (row["commit_seq"], digest, base.canonical(row).decode()))
                connection.execute("INSERT INTO events VALUES (?,?,?)", (1, 0, base.canonical(founder).decode()))
                connection.execute("INSERT INTO latest_state VALUES (?,?,?)", (1, 1, codec.dumps(state)))
            checkpoint = "checkpoints/c000000000001.npz"
            codec.checkpoint_npz(root / checkpoint, state)
            put(checkpoint[:-4] + ".json", base.canonical({"schema_version": "world2.checkpoint.v1", "path": checkpoint,
                "commit_seq": 1, "last_event_seq": 1, "state_hash": digest, "sha256": base.sha_file(root / checkpoint)}))
            self.reseal(root, snapshot)
            return snapshot

        def reseal(self, root, snapshot):
            files = [{"path": path.relative_to(root).as_posix(), "sha256": base.sha_file(path)}
                for path in sorted(root.rglob("*")) if path.is_file() and path.name != "SEALED_MANIFEST.json"]
            (root / "SEALED_MANIFEST.json").write_bytes(base.canonical({"schema_version": "world2.sealed.v1",
                "run_id": "synthetic", "commit_seq": snapshot["commit_seq"], "last_event_seq": snapshot["last_event_seq"],
                "state_hash": snapshot["state_hash"], "files": files}))

        def test_full_synthetic_sealed_sqlite_and_checkpoint_end_to_end(self):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                self.fixture(root)
                report = verify(root)
                self.assertEqual(report["status"], "PASS")
                self.assertEqual(report["sqlite"]["metrics_rows_equal_projection"], 2)
                self.assertEqual(report["last_event_seq"], 1)
                self.assertFalse(any(path.name.endswith(("-wal", "-shm")) for path in root.rglob("*")))

        def test_frozen_life_config_normalization_is_targeted_and_exact(self):
            config = {"founders": 16, "grid": {"w": 64, "h": 64}, "doubling_time_s": 6300,
                "founder_phase_mode": "uniform", "population_cap": 4096,
                "enabled_processes": ["calibrated_growth", "binary_division"]}
            normalized = expected_normalized_life_config(config)
            self.assertIs(type(normalized["doubling_time_s"]), float)
            self.assertEqual(normalized["enabled_processes"], ["binary_division", "calibrated_growth"])
            self.assertEqual(config["enabled_processes"], ["calibrated_growth", "binary_division"])
            for key in config.keys() - {"doubling_time_s", "enabled_processes"}:
                equal(normalized[key], config[key], "unchanged manifest life key")

        def test_changed_scientific_doubling_remains_rejected_after_rehash(self):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                self.fixture(root)
                codec = load_verified_codec(PROJECT)
                with sqlite3.connect(root / "journal.sqlite3") as connection:
                    state = codec.loads(bytes(connection.execute("SELECT body FROM latest_state").fetchone()[0]))
                    last_metric = base.parse_json(connection.execute("SELECT metric_json FROM commits WHERE seq=1").fetchone()[0], "synthetic metric")
                manifest = base.parse_json((root / "manifest.json").read_bytes(), "synthetic manifest")
                seal = base.parse_json((root / "SEALED_MANIFEST.json").read_bytes(), "synthetic seal")
                state["scientific"]["life"]["life_config"]["doubling_time_s"] = 6301.0
                digest = codec.state_hash(state["scientific"])
                state["state_hash"] = state["snapshot"]["state_hash"] = last_metric["state_hash"] = digest
                seal["state_hash"] = digest
                accounts, _ = self.initial()
                with self.assertRaisesRegex(Error, "life config / frozen manifest normalization"):
                    compare_latest(state, state["snapshot"], last_metric, manifest, seal, accounts, codec)

        def test_changed_frozen_source_still_rejected_after_resealed_hashes(self):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                snapshot = self.fixture(root)
                relative = "world2/life.py"
                source = root / "source_snapshot" / relative
                source.write_bytes(source.read_bytes() + b"\n# synthetic altered source value\n")
                manifest_path = root / "manifest.json"
                manifest = base.parse_json(manifest_path.read_bytes(), "synthetic manifest")
                manifest["source_hashes"][relative] = base.sha_file(source)
                manifest["source_digest"] = hashlib.sha256(base.canonical(manifest["source_hashes"])).hexdigest()
                manifest_path.write_bytes(base.canonical(manifest))
                self.reseal(root, snapshot)
                with self.assertRaisesRegex(Error, "current/frozen source mismatch"):
                    verify(root)

        def test_projection_sqlite_divergence_not_hidden_by_resealed_hashes(self):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                snapshot = self.fixture(root)
                path = root / "projection/metrics.jsonl"
                rows = [base.parse_json(line, "synthetic metric") for line in path.read_bytes().splitlines()]
                rows[-1]["alive"] += 1
                path.write_bytes(b"".join(base.canonical(row) + b"\n" for row in rows))
                index_path = root / "projection/index.json"
                index = base.parse_json(index_path.read_bytes(), "synthetic index")
                index["metrics_segments"][0].update(visible_bytes=path.stat().st_size, sha256=base.sha_file(path))
                index_path.write_bytes(base.canonical(index))
                self.reseal(root, snapshot)
                with self.assertRaisesRegex(Error, "SQLite / projection full metric"):
                    verify(root)

        def test_sqlite_latest_scientific_hash_recomputed_not_trusted(self):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                snapshot = self.fixture(root)
                with sqlite3.connect(root / "journal.sqlite3") as connection:
                    body = bytes(connection.execute("SELECT body FROM latest_state").fetchone()[0])
                    codec = load_verified_codec(PROJECT)
                    state = codec.loads(body)
                    state["scientific"]["rng"]["life"]["synthetic"] = False
                    connection.execute("UPDATE latest_state SET body=?", (codec.dumps(state),))
                self.reseal(root, snapshot)
                with self.assertRaisesRegex(Error, "complete latest scientific state including RNG"):
                    verify(root)

        def test_latest_rejects_process_roster_and_array_config_divergence(self):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                self.fixture(root)
                manifest = base.parse_json((root / "manifest.json").read_bytes(), "synthetic manifest")
                seal = base.parse_json((root / "SEALED_MANIFEST.json").read_bytes(), "synthetic seal")
                with sqlite3.connect(root / "journal.sqlite3") as connection:
                    original_body = bytes(connection.execute("SELECT body FROM latest_state").fetchone()[0])
                    original_metric = base.parse_json(connection.execute("SELECT metric_json FROM commits WHERE seq=1").fetchone()[0], "synthetic metric")
                codec = load_verified_codec(PROJECT)
                for mutation, expected_error in (("process", "authoritative scientific process"),
                        ("growth", "complete organism roster"), ("shape", "shape/dtype"), ("dtype", "shape/dtype")):
                    state, last_metric = codec.loads(original_body), copy.deepcopy(original_metric)
                    snapshot = state["snapshot"]
                    if mutation == "process":
                        snapshot["process_status"]["calibrated_growth"]["enabled"] = False
                        last_metric["process_status"] = copy.deepcopy(snapshot["process_status"])
                    elif mutation == "growth":
                        for counts in (state["scientific"]["life"]["counts"], state["scientific"]["life"]["counters"], snapshot["counts"]):
                            counts.update(growing=0, arrested=1)
                        last_metric.update(growing=0, arrested=1)
                    else:
                        field = state["scientific"]["fields"]["resource_reference"]
                        field = field.reshape(1) if mutation == "shape" else field.astype("int64")
                        state["scientific"]["fields"]["resource_reference"] = field
                        snapshot["grid"]["fields"]["resource_reference"] = field.tolist()
                    digest = codec.state_hash(state["scientific"])
                    state["state_hash"] = snapshot["state_hash"] = last_metric["state_hash"] = digest
                    changed_seal = dict(seal, state_hash=digest)
                    accounts, _ = self.initial()
                    with self.assertRaisesRegex(Error, expected_error):
                        compare_latest(state, snapshot, last_metric, manifest, changed_seal, accounts, codec)

        def initial(self):
            a = Accounts()
            m = metric(0, {"founders": 1})
            a.apply(event("founder", "org-000000000001"), m, None, 10)
            a.end_commit()
            validate_metric(m, None, a, {"tick_seconds": 10, "life": {"founders": 1}}, 2)
            return a, m

        def partition(self, a, previous):
            m = metric(1, {"founders": 1, "daughter_births": 2, "divisions": 1, "division_parent_retired": 1})
            for kind, ident, parent in [("division", "org-000000000001", None),
                    ("division_parent_retired", "org-000000000001", None),
                    ("daughter_birth", "org-000000000002", "org-000000000001"),
                    ("daughter_birth", "org-000000000003", "org-000000000001")]:
                a.apply(event(kind, ident, parent), m, previous, 10)
            a.end_commit()
            return m

        def test_exact_partition_identity_and_event_account(self):
            a, previous = self.initial()
            m = self.partition(a, previous)
            validate_metric(m, previous, a, {"tick_seconds": 10, "life": {"founders": 1}}, 2)
            self.assertEqual(a.living, {"org-000000000002", "org-000000000003"})
            self.assertEqual(a.totals["biological_deaths"], 0)

        def test_missing_daughter_and_false_biological_death_fail(self):
            a, m0 = self.initial()
            m1 = metric(1, {})
            a.apply(event("division", "org-000000000001"), m1, m0, 10)
            with self.assertRaises(Error):
                a.end_commit()
            bad = event("division_parent_retired", "org-000000000001")
            bad["payload"]["biological_death"] = True
            with self.assertRaises(Error):
                a.apply(bad, m1, m0, 10)

        def test_identity_reuse_and_unknown_event_fail(self):
            a, previous = self.initial()
            with self.assertRaises(Error):
                a.apply(event("founder", "org-000000000001"), previous, None, 10)
            bad = event("division", "org-000000000001")
            bad["type"] = "biological_death"
            with self.assertRaises(Error):
                a.apply(bad, metric(1, {}), previous, 10)

        def test_wrong_event_offset_and_partition_mass_fail(self):
            for mutation in ("time", "mass"):
                a, previous = self.initial()
                bad = event("division", "org-000000000001")
                if mutation == "time":
                    bad["sim_time_s"] = 2.6
                else:
                    bad["payload"]["daughter_masses"][0] = .9
                with self.assertRaises(Error):
                    a.apply(bad, metric(1, {}), previous, 10)

        def test_wrong_delta_total_and_population_equation_fail(self):
            a, previous = self.initial()
            valid = self.partition(a, previous)
            for key in ("daughter_births_delta", "divisions_total", "alive", "arrested"):
                bad = copy.deepcopy(valid)
                bad[key] += 1
                with self.assertRaises(Error):
                    validate_metric(bad, previous, a, {"tick_seconds": 10, "life": {"founders": 1}}, 2)

        def test_terminal_commit_must_preserve_clock_and_hash(self):
            a, previous = self.initial()
            good = copy.deepcopy(previous)
            good.update(commit_seq=1, status="STOPPED")
            validate_metric(good, previous, a, {"tick_seconds": 10, "life": {"founders": 1}}, 1)
            for key, value in (("tick", 1), ("state_hash", "b" * 64)):
                bad = copy.deepcopy(good)
                bad[key] = value
                with self.assertRaises(Error):
                    validate_metric(bad, previous, a, {"tick_seconds": 10, "life": {"founders": 1}}, 1)

    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Synthetic))
    return 0 if result.wasSuccessful() else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sealed-dir", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        if args.sealed_dir or args.output_dir:
            parser.error("self-test uses only synthetic in-memory data")
        return self_test()
    if not args.sealed_dir or not args.output_dir or not args.sealed_dir.is_absolute() or not args.output_dir.is_absolute():
        parser.error("--sealed-dir ABS --output-dir ABS required")
    sealed = args.sealed_dir.resolve(strict=True)
    output = args.output_dir.resolve()
    if args.sealed_dir.is_symlink() or output.is_relative_to(sealed.parent):
        parser.error("sealed input must not be a symlink; output must be outside the source run")
    try:
        report = verify(sealed)
    except Exception as exc:
        report = {"schema_version": "world2.sealed_core_integrity.v1", "status": "ERROR",
            "scope": "ENGINEERING_DATA_INTEGRITY_ONLY", "scientific_status": "UNASSESSED",
            "error": f"{type(exc).__name__}: {exc}", "verifier_source_sha256": base.sha_file(Path(__file__).resolve()),
            "created_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}
    try:
        paths = write_reports(output, report)
    except (OSError, ValueError) as exc:
        print(f"INTEGRITY_REPORT_ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"status": report["status"], "scope": report["scope"],
                      "outputs": [str(path) for path in paths]}, ensure_ascii=False))
    return 0 if report["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
