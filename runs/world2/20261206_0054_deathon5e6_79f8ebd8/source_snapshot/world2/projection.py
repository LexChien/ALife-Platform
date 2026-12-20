"""Durable post-commit views. SQLite remains the transaction authority."""
from __future__ import annotations

import hashlib
import json
import os
import secrets
from pathlib import Path
from datetime import datetime, timezone

from .codec import atomic_write, checkpoint_npz, load_checkpoint_npz, dumps


def utc_now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def sha_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_new(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def sync_directory(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def durable_mkdir(path):
    path = Path(path)
    missing = []
    current = path
    while not current.exists():
        missing.append(current)
        current = current.parent
    for current in reversed(missing):
        current.mkdir(exist_ok=False)
        sync_directory(current.parent)
        sync_directory(current)


class Projection:
    """Publish one coherent snapshot after complete indexed JSONL records.

    Recovery never repairs/truncates an old segment. It creates a new projection
    version from the authoritative journal; old versions remain evidence.
    """

    def __init__(self, run_dir, run_id, *, recovery=False):
        self.root, self.run_id = Path(run_dir), run_id
        index_path = self.root / "projection/index.json"
        previous = None
        if index_path.exists():
            try:
                previous = json.loads(index_path.read_text())
                if (type(previous.get("projection_version")) is not int
                        or previous["projection_version"] < 1 or previous.get("run_id") != run_id):
                    raise ValueError("invalid projection identity")
            except (ValueError, TypeError, AttributeError):
                if not recovery:
                    raise
                write_new(self.root / f"projection/index_corrupt_{secrets.token_hex(8)}.json",
                          index_path.read_bytes())
                previous = None
        if previous and not recovery:
            raise FileExistsError("existing projection requires explicit recovery")
        self.version = int(previous["projection_version"]) + 1 if previous else 1
        durable_mkdir(self.root / "projection")
        prefix = ""
        if recovery:
            while True:
                version_dir = self.root / f"projection/v{self.version:06d}"
                try:
                    version_dir.mkdir(exist_ok=False)
                    break
                except FileExistsError:
                    self.version += 1
            sync_directory(version_dir.parent)
            sync_directory(version_dir)
            prefix = version_dir.relative_to(self.root).as_posix() + "/"
        self.entries, self.streams = {}, {}
        for kind in ("metrics", "events"):
            path = prefix + kind + ".jsonl"
            destination = self.root / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            self.streams[kind] = destination.open("xb")
            self.streams[kind].flush()
            os.fsync(self.streams[kind].fileno())
            sync_directory(destination.parent)
            entry = {"path": path, "visible_bytes": 0,
                     "first_commit_seq": None, "last_commit_seq": None,
                     "sealed": False, "sha256": None}
            if kind == "events":
                entry.update(first_event_seq=None, last_event_seq=None)
            self.entries[kind] = entry

    def _append(self, kind, rows):
        entry, stream = self.entries[kind], self.streams[kind]
        if entry["sealed"]:
            raise RuntimeError("sealed projection cannot be appended")
        for row in rows:
            seq = row["commit_seq"]
            if entry["last_commit_seq"] is not None and seq < entry["last_commit_seq"]:
                raise ValueError("projection commit order regressed")
            if kind == "events":
                event_seq = row["event_seq"]
                if entry["last_event_seq"] is not None and event_seq != entry["last_event_seq"] + 1:
                    raise ValueError("projection event gap/duplicate")
                if entry["first_event_seq"] is None:
                    entry["first_event_seq"] = event_seq
                entry["last_event_seq"] = event_seq
            if entry["first_commit_seq"] is None:
                entry["first_commit_seq"] = seq
            entry["last_commit_seq"] = seq
            stream.write(json_bytes(row))
        stream.flush()
        os.fsync(stream.fileno())
        entry["visible_bytes"] = stream.tell()

    def publish(self, snapshot, metrics, events):
        self._append("metrics", metrics)
        self._append("events", events)
        self._publish_index(snapshot)
        atomic_write(self.root / "state/latest.json", json_bytes(snapshot))

    def _publish_index(self, snapshot):
        if self.entries["metrics"]["last_commit_seq"] != snapshot["commit_seq"]:
            raise ValueError("snapshot head has no complete metric")
        if (self.entries["events"]["last_event_seq"] or 0) != snapshot["last_event_seq"]:
            raise ValueError("snapshot event watermark is not completely projected")
        index = {"schema_version": "world2.v1", "run_id": self.run_id,
                 "projection_version": self.version,
                 "committed_through_commit_seq": snapshot["commit_seq"],
                 "last_event_seq": snapshot["last_event_seq"],
                 "metrics_segments": [self.entries["metrics"]],
                 "events_segments": [self.entries["events"]]}
        atomic_write(self.root / "projection/index.json", json_bytes(index))

    def mark_sealed(self, snapshot):
        for kind, stream in self.streams.items():
            stream.flush()
            os.fsync(stream.fileno())
            entry = self.entries[kind]
            entry["sealed"] = True
            entry["sha256"] = sha_file(self.root / entry["path"])
        self._publish_index(snapshot)

    def close(self):
        for stream in self.streams.values():
            stream.close()


def save_checkpoint(root, state):
    root = Path(root)
    base = f"checkpoints/c{state['commit_seq']:012d}"
    suffix = 0
    while True:
        name = base + (f"_r{suffix}" if suffix else "")
        target, meta_path = root / (name + ".npz"), root / (name + ".json")
        if not target.exists() and not meta_path.exists():
            break
        try:
            existing = json.loads(meta_path.read_text())
            if (existing["sha256"] == sha_file(target) and existing["state_hash"] == state["state_hash"]
                    and existing["commit_seq"] == state["commit_seq"]
                    and dumps(load_checkpoint_npz(target)) == dumps(state)):
                return existing
        except (OSError, ValueError, KeyError, TypeError):
            pass
        suffix += 1  # Preserve malformed/orphaned evidence; never replace it.
    durable_mkdir(target.parent)
    checkpoint_npz(target, state)
    metadata = {"schema_version": "world2.checkpoint.v1",
                "commit_seq": state["commit_seq"], "last_event_seq": state["last_event_seq"],
                "state_hash": state["state_hash"], "path": name + ".npz",
                "sha256": sha_file(target), "created_at_utc": utc_now(),
                "recovery_scope": "complete_state_including_rng_clock_ids_ledger_commands"}
    write_new(root / (name + ".json"), json_bytes(metadata))
    return metadata


def seal_run(root, state, journal, projection):
    """Only call at a quiescent committed boundary. No replacement of seals."""
    root = Path(root)
    target = root / "sealed"
    target.mkdir(exist_ok=False)
    projection.mark_sealed(state["snapshot"])
    sync_directory(target.parent)
    checkpoint = save_checkpoint(root, state)
    selected = ["manifest.json", "state/latest.json", "projection/index.json", "run.log"]
    selected += [entry["path"] for entry in projection.entries.values()]
    selected.extend([checkpoint["path"], checkpoint["path"][:-4] + ".json"])
    if (root / "commit_telemetry.jsonl").exists():
        selected.append("commit_telemetry.jsonl")
    if (root / "STOPPED").exists():
        selected.append("STOPPED")
    for source in (root / "source_snapshot").rglob("*"):
        if source.is_file():
            selected.append(source.relative_to(root).as_posix())
    for relative in selected:
        source = root / relative
        if not source.is_file() or source.is_symlink():
            raise ValueError(f"missing/unsafe seal payload: {relative}")
        write_new(target / relative, source.read_bytes())
    journal.backup(target / "journal.sqlite3")
    files = [{"path": path.relative_to(target).as_posix(), "sha256": sha_file(path)}
             for path in sorted(target.rglob("*")) if path.is_file()]
    manifest = {"schema_version": "world2.sealed.v1", "run_id": state["snapshot"]["run_id"],
                "sealed_at_utc": utc_now(), "commit_seq": state["commit_seq"],
                "last_event_seq": state["last_event_seq"], "state_hash": state["state_hash"],
                "files": files}
    atomic_write(target / "SEALED_MANIFEST.json", json_bytes(manifest))
    return manifest
