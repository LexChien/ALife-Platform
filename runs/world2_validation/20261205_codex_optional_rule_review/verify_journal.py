"""Verify that the committed SQLite records and the projected rows describe the same run."""
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from world2.codec import loads, state_hash

base = Path(__file__).resolve().parent
results = {}
for name in sys.argv[1:]:
    (path,) = (base / "cli_runs").glob(f"*_{name}_*")
    snapshot = json.loads((path / "state/latest.json").read_text())
    sealed = path / "sealed"
    uri = (sealed / "journal.sqlite3").as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        assert db.execute("PRAGMA quick_check").fetchone() == ("ok",)
        count = {}
        for stream, query in [("metrics", "SELECT metric_json FROM commits ORDER BY seq"),
                              ("events", "SELECT body_json FROM events ORDER BY event_seq")]:
            journal = [json.loads(value) for value, in db.execute(query)]
            with (sealed / (stream + ".jsonl")).open() as source:
                frozen = [json.loads(line) for line in source]
            with (path / (stream + ".jsonl")).open() as source:
                projected = [json.loads(line) for line in source]
            assert journal == frozen == projected
            count[stream] = len(journal)
        seq, data = db.execute("SELECT commit_seq, body FROM latest_state WHERE singleton=1").fetchone()
        final = loads(data)
        assert seq == snapshot["commit_seq"]
        assert state_hash(final["scientific"]) == snapshot["state_hash"]
        assert final["snapshot"] == snapshot
        results[name] = {"run": path.name, "matching_records": count, "final_commit": seq,
                         "sealed_scientific_hash": snapshot["state_hash"], "sqlite_quick_check": "ok"}
print(json.dumps(results, indent=2))
