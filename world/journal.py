"""Durable commit journal and checkpoints (Plan 49 §10.2, §10.3).

SQLite WAL with synchronous=FULL on the simulation host only; one writer.
One transaction per commit boundary holds: commit rows, scientific events,
ledger rows, command receipts and the checkpoint reference. Checkpoint chunks
are written to a temp file, fsync'ed, atomically renamed, the directory is
fsync'ed, and only then is the reference committed. Unreferenced files are
orphans and are never read by resume. Sealed JSONL exports are derived
projections with row count, last_seq and sha256; the DB is the authority.
"""
from __future__ import annotations

import io
import json
import os
import sqlite3
from typing import List, Optional

import numpy as np

from .canonical import canonical_json, sha256_bytes, sha256_file

DDL = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS commits(tick INTEGER PRIMARY KEY, state_hash TEXT NOT NULL,
  event_chain TEXT NOT NULL, ledger_chain TEXT NOT NULL, last_seq INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, tick INTEGER NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ledger(tick INTEGER PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS commands(logical_id TEXT PRIMARY KEY, idempotency_key TEXT UNIQUE NOT NULL,
  payload_hash TEXT NOT NULL, status TEXT NOT NULL, receipt TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS checkpoints(tick INTEGER PRIMARY KEY, path TEXT NOT NULL, sha256 TEXT NOT NULL);
"""


def fsync_dir(path: str) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Journal:
    def __init__(self, path: str):
        self.path = path
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript(DDL)

    def set_meta(self, key: str, value) -> None:
        self.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (key, canonical_json(value)))

    def get_meta(self, key: str):
        r = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return None if r is None else json.loads(r[0])

    def commit_batch(self, commits: List[tuple], events: List[tuple], ledger: List[tuple],
                     commands: List[tuple], checkpoint: Optional[tuple]) -> None:
        c = self.db
        c.execute("BEGIN IMMEDIATE")
        try:
            c.executemany("INSERT INTO events VALUES(?,?,?)", events)
            c.executemany("INSERT INTO ledger VALUES(?,?)", ledger)
            c.executemany("INSERT OR REPLACE INTO commands VALUES(?,?,?,?,?)", commands)
            if checkpoint is not None:
                c.execute("INSERT INTO checkpoints VALUES(?,?,?)", checkpoint)
            c.executemany("INSERT INTO commits VALUES(?,?,?,?,?)", commits)
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise

    def last_commit(self):
        return self.db.execute("SELECT tick,state_hash,event_chain,ledger_chain,last_seq FROM commits "
                               "ORDER BY tick DESC LIMIT 1").fetchone()

    def commit_at(self, tick: int):
        return self.db.execute("SELECT tick,state_hash,event_chain,ledger_chain,last_seq FROM commits "
                               "WHERE tick=?", (tick,)).fetchone()

    def checkpoints(self):
        return self.db.execute("SELECT tick,path,sha256 FROM checkpoints ORDER BY tick").fetchall()

    def commands(self):
        return self.db.execute("SELECT logical_id,idempotency_key,payload_hash,status,receipt FROM commands").fetchall()

    def export_sealed(self, table: str, out_path: str) -> dict:
        key = "seq" if table == "events" else "tick"
        rows = self.db.execute(f"SELECT {key}, body FROM {table} ORDER BY {key}").fetchall()
        tmp = out_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for _k, body in rows:
                f.write(body + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, out_path)
        fsync_dir(os.path.dirname(out_path) or ".")
        return {"file": os.path.basename(out_path), "row_count": len(rows),
                "last_key": rows[-1][0] if rows else None, "sha256": sha256_file(out_path), "complete": True}

    def close(self) -> None:
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.db.close()


def write_checkpoint(dir_path: str, tick: int, fields: dict, meta: dict) -> tuple:
    os.makedirs(dir_path, exist_ok=True)
    buf = io.BytesIO()
    np.savez(buf, **{k: np.ascontiguousarray(v, dtype="<f8") for k, v in sorted(fields.items())})
    blob = {"meta": meta, "fields_npz_sha256": sha256_bytes(buf.getvalue())}
    final = os.path.join(dir_path, f"ckpt_{tick:012d}")
    for ext, data in ((".npz", buf.getvalue()), (".json", canonical_json(blob).encode())):
        tmp = final + ext + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, final + ext)
    fsync_dir(dir_path)
    return (tick, os.path.basename(final), sha256_file(final + ".json"))


def read_checkpoint(dir_path: str, name: str, expected_json_sha: str):
    jpath = os.path.join(dir_path, name + ".json")
    if sha256_file(jpath) != expected_json_sha:
        raise RuntimeError(f"checkpoint {name}: json sha256 mismatch")
    with open(jpath, encoding="utf-8") as f:
        blob = json.load(f)
    with open(os.path.join(dir_path, name + ".npz"), "rb") as f:
        raw = f.read()
    if sha256_bytes(raw) != blob["fields_npz_sha256"]:
        raise RuntimeError(f"checkpoint {name}: npz sha256 mismatch")
    with np.load(io.BytesIO(raw)) as z:
        fields = {k: z[k].copy() for k in z.files}
    return blob["meta"], fields
