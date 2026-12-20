"""Small temporary-directory runner integration, engineering scope only.

Resource observations are mocked only here; actual board admission/performance
and scientific validation belong to separately recorded root campaigns.
"""

import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from world2.codec import state_hash
from world2.contracts import load_config
from world2.run import WorldRun


PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT / "configs/world2/syn3a_sat_cal_v1.json"


def healthy_resources(_root):
    return {
        "MemTotal_bytes": 8 * 1024**3, "MemAvailable_bytes": 4 * 1024**3,
        "SwapTotal_bytes": 0, "SwapFree_bytes": 0, "rss_bytes": 32 * 1024**2,
        "peak_rss_bytes": 32 * 1024**2, "disk_free_bytes": 64 * 1024**3,
    }


class TestWorld2RunnerEngineering(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.resource_patch = patch("world2.run.resources", side_effect=healthy_resources)
        self.resource_patch.start()
        self.addCleanup(self.resource_patch.stop)
        self.jobs = []
        self.addCleanup(self._close_jobs)

    def _close_jobs(self):
        for job in self.jobs:
            job.close()

    def _config(self, *, cap=64, founders=16, seed=1729):
        cfg = json.loads(DEFAULT_CONFIG.read_text())
        cfg["seed"] = seed
        cfg["grid"].update(w=3, h=3)
        cfg["life"]["grid"].update(w=3, h=3)
        cfg["life"].update(founders=founders, population_cap=cap)
        cfg["budgets"]["population_cap"] = cap
        # Load the real explicit schema and its frozen table from a temporary
        # project layout, never a mutable future default during resume.
        config_path = self.root / f"config_{cap}_{founders}_{seed}/configs/world2/test.json"
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(json.dumps(cfg))
        table_path = config_path.parents[2] / cfg["parameter_gap_table"]
        table_path.parent.mkdir(parents=True, exist_ok=True)
        table_path.write_bytes((PROJECT / cfg["parameter_gap_table"]).read_bytes())
        return load_config(config_path)

    def _create(self, cfg=None, tag="test"):
        job = WorldRun.create(cfg or self._config(), root=self.root / "results", tag=tag)
        self.jobs.append(job)
        return job

    @staticmethod
    def _read_json(path):
        return json.loads(Path(path).read_text())

    @staticmethod
    def _canonical_events(job):
        return [{key: value for key, value in event.items() if key != "run_id"}
                for event in job.journal.records("events")]

    def test_same_seed_and_observer_file_activity_leave_scientific_hash_unchanged(self):
        cfg = self._config()
        observed = self._create(cfg, "observed")
        control = self._create(cfg, "control")
        self.assertNotEqual(observed.run_id, control.run_id)
        self.assertEqual(observed.state["state_hash"], control.state["state_hash"])
        for _ in range(7):
            before = observed.state["state_hash"]
            for _reader in range(4):
                external = self._read_json(observed.root / "state/latest.json")
                external["organisms"][0]["mass"] = -999  # local consumer object only
                self._read_json(observed.root / "projection/index.json")
                (observed.root / "observer_only_note.json").write_text('{"display_fps":3}')
            self.assertEqual(state_hash(observed.state["scientific"]), before)
            observed.step()
            control.step()
            self.assertEqual(observed.state["state_hash"], control.state["state_hash"])
        self.assertEqual(self._canonical_events(observed), self._canonical_events(control))

    def test_returned_snapshot_has_no_mutable_alias_into_scientific_state(self):
        job = self._create()
        snapshot = job.step()
        before = job.state["state_hash"]
        snapshot["organisms"][0]["mass"] = -100
        snapshot["counts"]["alive"] = -1
        self.assertEqual(state_hash(job.state["scientific"]), before)
        self.assertGreater(job.state["scientific"]["life"]["counts"]["alive"], 0)

    def test_close_resume_matches_uninterrupted_scientific_head_and_events(self):
        cfg = self._config()
        continuous = self._create(cfg, "continuous")
        interrupted = self._create(cfg, "interrupted")
        for _ in range(4):
            continuous.step()
            interrupted.step()
        directory = interrupted.root
        old_metrics = (directory / "metrics.jsonl").read_bytes()
        old_events = (directory / "events.jsonl").read_bytes()
        interrupted.close()  # process close at a committed head, no terminal stop
        resumed = WorldRun.resume(directory)
        self.jobs.append(resumed)
        self.assertEqual(resumed.state["state_hash"], continuous.state["state_hash"])
        for _ in range(6):
            continuous.step()
            resumed.step()
        self.assertEqual(resumed.state["state_hash"], continuous.state["state_hash"])
        self.assertEqual(state_hash(resumed.state["scientific"]), state_hash(continuous.state["scientific"]))
        self.assertEqual(self._canonical_events(resumed), self._canonical_events(continuous))
        self.assertEqual(old_metrics, (directory / "metrics.jsonl").read_bytes())
        self.assertEqual(old_events, (directory / "events.jsonl").read_bytes())
        index = self._read_json(directory / "projection/index.json")
        self.assertGreaterEqual(index["projection_version"], 2)
        self.assertEqual(index["committed_through_commit_seq"], resumed.state["commit_seq"])

    def test_population_budget_stops_without_a_half_division_or_rng_clock_change(self):
        job = self._create(self._config(cap=16), "cap")
        previous_science = None
        for _ in range(640):
            previous_science = copy.deepcopy(job.state["scientific"])
            before_hash = job.state["state_hash"]
            snapshot = job.step()
            if snapshot["status"] == "STOPPED":
                break
        else:
            self.fail("a fixed full population must stop at its first complete division request")
        self.assertEqual(snapshot["reason"], "population_cap")
        self.assertEqual(job.state["state_hash"], before_hash)
        self.assertEqual(state_hash(job.state["scientific"]), state_hash(previous_science))
        counts = snapshot["counts"]
        self.assertEqual(counts["alive"], 16)
        self.assertEqual(counts["daughter_births_total"], 0)
        self.assertEqual(counts["division_parent_retired_total"], 0)
        self.assertEqual(counts["biological_deaths_total"], 0)
        self.assertFalse(any(event["type"] == "division" for event in job.journal.records("events")))
        stopped = self._read_json(job.root / "STOPPED")
        for key in ("commit_seq", "last_event_seq", "state_hash", "status", "reason"):
            self.assertEqual(stopped[key], snapshot[key])

    def test_sealed_files_and_count_event_metrics_agree_parent_retirement_is_not_death(self):
        job = self._create(self._config(cap=64), "seal")
        for _ in range(640):
            job.step()
            if job.state["scientific"]["life"]["counts"]["divisions_total"]:
                break
        else:
            self.fail("test needs an actual division to exercise lineage accounting")
        stopped = job.stop("unit_test_complete")
        seal = job.seal()
        self.assertEqual(seal["state_hash"], stopped["state_hash"])
        self.assertEqual(seal["commit_seq"], stopped["commit_seq"])
        listed = {entry["path"] for entry in seal["files"]}
        self.assertTrue({"STOPPED", "journal.sqlite3", "state/latest.json", "projection/index.json"} <= listed)
        for entry in seal["files"]:
            payload = (job.root / "sealed" / entry["path"]).read_bytes()
            self.assertEqual(hashlib.sha256(payload).hexdigest(), entry["sha256"])
        manifest = self._read_json(job.root / "manifest.json")
        self.assertEqual(manifest["scientific_status"], "UNASSESSED")
        self.assertEqual(manifest["calibration"]["classification"], "CAL")
        self.assertIsNone(manifest["calibration"]["tolerance"])
        self.assertEqual(len(manifest["parameter_source_table"]["items"]), 17)
        self.assertEqual(manifest["parameter_source_table_sha256"],
                         manifest["config"]["parameter_gap_table_sha256"])
        self.assertEqual(job.state["scientific"]["source_digest"], manifest["source_digest"])
        metrics, events = job.journal.records("metrics"), job.journal.records("events")
        self.assertEqual([m["commit_seq"] for m in metrics], list(range(stopped["commit_seq"] + 1)))
        self.assertEqual([e["event_seq"] for e in events], list(range(1, stopped["last_event_seq"] + 1)))
        retired = set()
        for event in events:
            self.assertNotIn(event["id"], retired)
            if "offset_s" in event["payload"]:
                interval_start = (event["tick"] - 1) * manifest["config"]["tick_seconds"]
                self.assertEqual(event["sim_time_s"], interval_start + event["payload"]["offset_s"])
            if event["type"] == "division_parent_retired":
                retired.add(event["id"])
        self.assertFalse(any(event["type"] in ("death", "biological_death", "outflow") for event in events))
        previous = dict.fromkeys(("daughter_births", "divisions", "division_parent_retired",
                                  "biological_deaths", "outflow"), 0)
        for metric in metrics:
            self.assertEqual(metric["alive"], metric["founders_total"] + metric["daughter_births_total"] -
                             metric["division_parent_retired_total"] - metric["biological_deaths_total"] - metric["outflow_total"])
            self.assertEqual(metric["daughter_births_total"], 2 * metric["divisions_total"])
            self.assertEqual(metric["divisions_total"], metric["division_parent_retired_total"])
            for prefix, old in previous.items():
                self.assertEqual(metric[prefix + "_delta"], metric[prefix + "_total"] - old)
                previous[prefix] = metric[prefix + "_total"]
            through = [e for e in events if e["commit_seq"] <= metric["commit_seq"]]
            self.assertEqual(metric["daughter_births_total"], sum(e["type"] == "daughter_birth" for e in through))
            self.assertEqual(metric["divisions_total"], sum(e["type"] == "division" for e in through))
            self.assertEqual(metric["division_parent_retired_total"], sum(e["type"] == "division_parent_retired" for e in through))
            self.assertEqual(metric["process_status"]["biological_death"]["measurement_status"], "GAP_DISABLED")
        job.close()
        with self.assertRaises(ValueError):
            WorldRun.resume(job.root)

    def test_precommit_storage_failure_rolls_back_science_history_and_sequences(self):
        cfg = self._config()
        job, control = self._create(cfg, "rollback"), self._create(cfg, "reference")
        before = copy.deepcopy(job.state)
        before_metrics = job.journal.records("metrics")
        before_events = job.journal.records("events")

        def fail_before_commit(stage):
            if stage == "before_commit":
                raise OSError("unit injected write failure before commit")

        with patch.object(job.journal, "_fault_callback", fail_before_commit):
            with self.assertRaises(OSError):
                job.step()
        self.assertEqual(job.state["state_hash"], before["state_hash"])
        self.assertEqual(job.state["commit_seq"], before["commit_seq"])
        self.assertEqual(state_hash(job.state["scientific"]), state_hash(before["scientific"]))
        self.assertEqual(job.journal.records("metrics"), before_metrics)
        self.assertEqual(job.journal.records("events"), before_events)
        job.step()
        control.step()
        self.assertEqual(job.state["state_hash"], control.state["state_hash"])

    def test_postcommit_projection_failure_recovers_authoritative_head_without_duplicate_events(self):
        job = self._create(tag="publish_failure")
        old_seq = job.state["commit_seq"]
        with patch.object(job.projection, "publish", side_effect=OSError("unit projection failure")):
            with self.assertRaises(OSError):
                job.step()
        committed = job.journal.head()
        self.assertEqual(committed["commit_seq"], old_seq + 1)
        self.assertEqual(job.state["state_hash"], committed["state_hash"])
        self.assertEqual(self._read_json(job.root / "state/latest.json")["commit_seq"], old_seq)
        events = job.journal.records("events")
        job.close()
        resumed = WorldRun.resume(job.root)
        self.jobs.append(resumed)
        self.assertEqual(resumed.state["state_hash"], committed["state_hash"])
        self.assertEqual(resumed.journal.records("events"), events)
        self.assertEqual(self._read_json(job.root / "state/latest.json")["commit_seq"], committed["commit_seq"])
        self.assertEqual([row["commit_seq"] for row in resumed.journal.records("metrics")], [0, 1])

    def test_resource_stop_preserves_complete_committed_science(self):
        job = self._create()
        before = job.state["state_hash"]
        poor = healthy_resources(job.root)
        poor["MemAvailable_bytes"] = 1
        with patch("world2.run.resources", return_value=poor):
            snapshot = job.step()
        self.assertEqual(snapshot["status"], "STOPPED")
        self.assertEqual(snapshot["reason"], "available_memory_floor")
        self.assertEqual(snapshot["state_hash"], before)
        self.assertEqual(job.state["scientific"]["tick"], 0)

    def test_impossible_grid_is_rejected_before_any_field_or_founder_allocation(self):
        cfg = self._config()
        cfg["grid"].update(w=1000000, h=1000000)
        cfg["life"]["grid"].update(w=1000000, h=1000000)
        with patch("world2.run.initialize_fields") as fields, patch("world2.run.initialize_organisms") as life:
            with self.assertRaisesRegex(RuntimeError, "initial_array_allocation_floor"):
                self._create(cfg, "huge_grid")
            fields.assert_not_called()
            life.assert_not_called()
        receipts = list((self.root / "results").glob("*/ADMISSION_REJECTED.json"))
        self.assertEqual(len(receipts), 1)
        self.assertEqual(self._read_json(receipts[0])["reason"], "initial_array_allocation_floor")


if __name__ == "__main__":
    unittest.main()
