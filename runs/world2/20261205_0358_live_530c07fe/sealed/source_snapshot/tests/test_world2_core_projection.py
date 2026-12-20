"""Small recovery/publication tests; never simulate a world or claim biology.

These target projection crash boundaries and preserve every old segment and
checkpoint. The authoritative SQLite journal is exercised for sealed backups.
"""
import copy
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from world2 import projection
from world2.codec import checkpoint_npz, dumps, load_checkpoint_npz, state_hash
from world2.journal import Journal


class ProjectionTests(unittest.TestCase):
    @staticmethod
    def records(commit=0, event=1):
        scientific = {"tick": commit, "field": np.array([[float(commit)]], dtype=np.float64)}
        digest = state_hash(scientific)
        snapshot = {"schema_version": "world2.v1", "run_id": "unit-run", "commit_seq": commit,
                    "last_event_seq": event, "state_hash": digest, "tick": commit, "status": "RUNNING"}
        state = {"commit_seq": commit, "last_event_seq": event, "state_hash": digest,
                 "scientific": scientific, "snapshot": snapshot,
                 "rng": np.random.default_rng(7).bit_generator.state}
        metric = {"commit_seq": commit, "alive": 1, "state_hash": digest}
        events = [{"commit_seq": commit, "event_seq": event, "type": "founder" if commit == 0 else "observation",
                   "id": "f1", "parent_id": None, "lineage_id": "f1"}]
        return state, metric, events

    @staticmethod
    def payloads(root):
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*.jsonl")}

    def test_new_segment_directories_synced_before_index_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            operations = []
            real_sync, real_atomic = projection.sync_directory, projection.atomic_write
            def sync(path):
                operations.append(("directory", Path(path)))
                return real_sync(path)
            def atomic(path, data):
                operations.append(("publish", Path(path)))
                return real_atomic(path, data)
            with patch.object(projection, "sync_directory", side_effect=sync), \
                    patch.object(projection, "atomic_write", side_effect=atomic):
                writer = projection.Projection(root, "unit-run", recovery=True)
                self.addCleanup(writer.close)
                state, metric, events = self.records()
                writer.publish(state["snapshot"], [metric], events)
            index_position = next(i for i, op in enumerate(operations)
                                  if op == ("publish", root / "projection/index.json"))
            version_dir = root / "projection/v000001"
            self.assertIn(("directory", version_dir.parent), operations[:index_position])
            self.assertIn(("directory", version_dir), operations[:index_position])
            index = json.loads((root / "projection/index.json").read_text())
            for key in ("metrics_segments", "events_segments"):
                entry = index[key][0]
                data = (root / entry["path"]).read_bytes()
                self.assertEqual(entry["visible_bytes"], len(data))
                self.assertTrue(data.endswith(b"\n"))

    def test_snapshot_publish_failure_keeps_last_good_and_recovery_preserves_segments(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            writer = projection.Projection(root, "unit-run")
            initial, metric0, events0 = self.records()
            writer.publish(initial["snapshot"], [metric0], events0)
            previous_snapshot = (root / "state/latest.json").read_bytes()
            next_state, metric1, events1 = self.records(1, 2)
            real_atomic = projection.atomic_write
            def fail_snapshot(path, data):
                if Path(path).name == "latest.json":
                    raise OSError("crash between index and snapshot publication")
                return real_atomic(path, data)
            with patch.object(projection, "atomic_write", side_effect=fail_snapshot):
                with self.assertRaises(OSError):
                    writer.publish(next_state["snapshot"], [metric1], events1)
            writer.close()
            self.assertEqual((root / "state/latest.json").read_bytes(), previous_snapshot)
            self.assertEqual(json.loads((root / "projection/index.json").read_text())["committed_through_commit_seq"], 1)
            historical = self.payloads(root)
            recovered = projection.Projection(root, "unit-run", recovery=True)
            try:
                recovered.publish(next_state["snapshot"], [metric0, metric1], events0 + events1)
            finally:
                recovered.close()
            for name, content in historical.items():
                self.assertEqual((root / name).read_bytes(), content)
            self.assertEqual(json.loads((root / "state/latest.json").read_text())["commit_seq"], 1)

    def test_orphan_recovery_version_is_skipped_without_deletion(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            writer = projection.Projection(root, "unit-run")
            state, metric, events = self.records()
            writer.publish(state["snapshot"], [metric], events)
            writer.close()
            orphan = root / "projection/v000002"
            orphan.mkdir()
            evidence = orphan / "events.jsonl"
            evidence.write_bytes(b"orphan incomplete segment\n")
            recovered = projection.Projection(root, "unit-run", recovery=True)
            try:
                self.assertEqual(recovered.version, 3)
                recovered.publish(state["snapshot"], [metric], events)
            finally:
                recovered.close()
            self.assertEqual(evidence.read_bytes(), b"orphan incomplete segment\n")
            self.assertEqual(json.loads((root / "projection/index.json").read_text())["projection_version"], 3)

    def test_corrupt_index_is_preserved_and_does_not_block_authoritative_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            writer = projection.Projection(root, "unit-run")
            state, metric, events = self.records()
            writer.publish(state["snapshot"], [metric], events)
            writer.close()
            old_segments = self.payloads(root)
            corrupt = b'{"projection_version": broken\n'
            (root / "projection/index.json").write_bytes(corrupt)
            recovered = projection.Projection(root, "unit-run", recovery=True)
            try:
                recovered.publish(state["snapshot"], [metric], events)
            finally:
                recovered.close()
            saved = list((root / "projection").glob("index_corrupt_*.json"))
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0].read_bytes(), corrupt)
            for name, content in old_segments.items():
                self.assertEqual((root / name).read_bytes(), content)
            self.assertEqual(json.loads((root / "projection/index.json").read_text())["run_id"], "unit-run")

    def test_sealed_segments_reject_append_and_remain_hash_identical(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            writer = projection.Projection(root, "unit-run")
            try:
                state, metric, events = self.records()
                writer.publish(state["snapshot"], [metric], events)
                writer.mark_sealed(state["snapshot"])
                saved = self.payloads(root)
                index = json.loads((root / "projection/index.json").read_text())
                for key in ("metrics_segments", "events_segments"):
                    entry = index[key][0]
                    self.assertTrue(entry["sealed"])
                    self.assertEqual(entry["sha256"], projection.sha_file(root / entry["path"]))
                new_state, new_metric, new_events = self.records(1, 2)
                with self.assertRaises(RuntimeError):
                    writer.publish(new_state["snapshot"], [new_metric], new_events)
                self.assertEqual(self.payloads(root), saved)
            finally:
                writer.close()

    def test_orphan_checkpoint_preserved_and_valid_pair_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state, _, _ = self.records()
            orphan = root / "checkpoints/c000000000000.npz"
            orphan.parent.mkdir()
            checkpoint_npz(orphan, state)  # crash before its metadata existed
            old = orphan.read_bytes()
            metadata = projection.save_checkpoint(root, state)
            self.assertTrue(metadata["path"].endswith("_r1.npz"))
            self.assertEqual(orphan.read_bytes(), old)
            self.assertEqual(dumps(load_checkpoint_npz(root / metadata["path"])), dumps(state))
            self.assertEqual(projection.save_checkpoint(root, state), metadata)
            meta_path = root / (metadata["path"][:-4] + ".json")
            bad = copy.deepcopy(metadata)
            bad["sha256"] = "0" * 64
            meta_path.write_text(json.dumps(bad))
            next_metadata = projection.save_checkpoint(root, state)
            self.assertTrue(next_metadata["path"].endswith("_r2.npz"))
            self.assertEqual(json.loads(meta_path.read_text()), bad)

    def test_seal_manifest_published_last_and_excludes_itself_with_real_sqlite_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "manifest.json").write_text('{"run_id":"unit-run"}\n')
            (root / "run.log").write_text("unit-only / 單元測試\n")
            state, metric, events = self.records()
            writer = projection.Projection(root, "unit-run")
            journal = Journal(root / "journal.sqlite3")
            try:
                journal.commit(state, events, metric)
                writer.publish(state["snapshot"], [metric], events)
                published = []
                real_atomic = projection.atomic_write
                def atomic(path, data):
                    path = Path(path)
                    if path.name == "SEALED_MANIFEST.json":
                        self.assertTrue((path.parent / "journal.sqlite3").is_file())
                        self.assertTrue((path.parent / "projection/index.json").is_file())
                        self.assertFalse(path.exists())
                    published.append(path)
                    return real_atomic(path, data)
                with patch.object(projection, "atomic_write", side_effect=atomic):
                    manifest = projection.seal_run(root, state, journal, writer)
                self.assertEqual(published[-1].name, "SEALED_MANIFEST.json")
                sealed = root / "sealed"
                listed = {row["path"] for row in manifest["files"]}
                self.assertNotIn("SEALED_MANIFEST.json", listed)
                self.assertIn("journal.sqlite3", listed)
                for row in manifest["files"]:
                    self.assertEqual(row["sha256"], projection.sha_file(sealed / row["path"]))
                with sqlite3.connect(f"file:{sealed / 'journal.sqlite3'}?mode=ro", uri=True) as database:
                    self.assertEqual(database.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                    self.assertEqual(database.execute("SELECT MAX(seq) FROM commits").fetchone()[0], 0)
                before = (sealed / "SEALED_MANIFEST.json").read_bytes()
                with self.assertRaises(FileExistsError):
                    projection.seal_run(root, state, journal, writer)
                self.assertEqual((sealed / "SEALED_MANIFEST.json").read_bytes(), before)
            finally:
                writer.close()
                journal.close()

    def test_missing_projection_watermark_cannot_publish_a_false_head(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            writer = projection.Projection(root, "unit-run")
            try:
                state, metric, _ = self.records()
                with self.assertRaises(ValueError):
                    writer.publish(state["snapshot"], [metric], [])
                self.assertFalse((root / "projection/index.json").exists())
                self.assertFalse((root / "state/latest.json").exists())
            finally:
                writer.close()


if __name__ == "__main__":
    unittest.main()
