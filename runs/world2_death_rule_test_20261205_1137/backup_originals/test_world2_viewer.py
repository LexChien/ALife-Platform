"""Observer tests for world2 (ALife Project - Andreeva, 2026-12-05). Board only.

All data here is a SYNTHETIC TEST FIXTURE (標明：測試用假資料), written to a temp dir; it is never a world2 run and
never placed in runs/world2/. It only exercises the read-only viewer and archive builder against contract world2.v1.
"""
import hashlib
import http.client
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "world2_viewer"))
import build_archive  # noqa: E402
import measure_run  # noqa: E402
import serve  # noqa: E402

RUN = "20261205_0300_fixture_0123abcd"
PS = {"division": {"enabled": True, "classification": "CAL", "source": "FIXTURE", "measurement_status": "fixture"},
      "biological_death": {"enabled": False, "classification": "GAP", "source": "none", "measurement_status": "GAP_DISABLED"},
      "outflow": {"enabled": False, "classification": "ENG", "source": "contract C4", "measurement_status": "DISABLED"}}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def state(seq, alive=4, extra=None):
    s = {"schema_version": "world2.v1", "run_id": RUN, "profile_id": "FIXTURE", "model_scope": "TEST FIXTURE ONLY",
         "enabled_processes": ["division"], "coupling_status": "uncoupled_saturating", "scientific_status": "UNASSESSED",
         "commit_seq": seq, "seq": seq, "last_event_seq": seq * 3, "tick": seq * 10, "sim_time_s": seq * 600.0,
         "tick_seconds": 60.0, "status": "RUNNING", "wall_time": "2026-12-04T19:00:00Z", "state_hash": "ab" * 32,
         "hash_schema_version": 1, "grid": {"w": 4, "h": 4, "spacing": {"value": 1, "unit": "grid_cell"},
         "coordinate_system": "grid_cell", "fields": {"nutrient": [1.0] * 16}, "field_units": {"nutrient": "relative"}},
         "organisms": [{"id": i, "x": i % 4, "y": i // 4, "mass": 1.0, "mass_unit": "relative_biomass", "age_s": 0,
                        "lineage_id": i % 2, "parent_id": None, "gen": 0, "growth_state": "growing"} for i in range(alive)],
         "counts": {"founders_total": 2, "alive": alive, "growing": alive, "arrested": 0, "daughter_births_total": 2 * seq,
                    "divisions_total": seq, "division_parent_retired_total": seq, "biological_deaths_total": 0,
                    "outflow_total": 0}, "process_status": PS, "budgets": {"population_cap": 100}}
    s.update(extra or {})
    return s


def make_run(root: Path, commits=5, dup_conflict=False):
    d = root / RUN
    (d / "state").mkdir(parents=True)
    (d / "projection").mkdir()
    (d / "manifest.json").write_text(json.dumps({"schema_version": "world2.v1", "run_id": RUN, "profile_id": "FIXTURE",
                                                 "model_scope": "TEST FIXTURE ONLY", "seed": 1}))
    m = [json.dumps({"schema_version": "world2.v1", "run_id": RUN, "commit_seq": c, "tick": c * 10, "sim_time_s": c * 600.0,
                     "alive": 2 + c, "growing": 2 + c, "arrested": 0, "founders_total": 2, "daughter_births_total": 2 * c,
                     "daughter_births_delta": 2, "divisions_total": c, "divisions_delta": 1, "division_parent_retired_total": c,
                     "division_parent_retired_delta": 1, "wall_time": "2026-12-04T19:%02d:%02dZ" % (c // 60, c % 60), "biological_deaths_total": 0,
                     "biological_deaths_delta": 0, "outflow_total": 0, "outflow_delta": 0, "steps_per_s": 100.0,
                     "commit_ms": 1.0, "state_hash": "ab" * 32}) for c in range(1, commits + 1)]
    ev = []
    n = 0
    for c in range(1, commits + 1):
        for t in ("division", "daughter_birth", "daughter_birth"):
            n += 1
            ev.append({"event_seq": n, "commit_seq": c, "tick": c * 10, "sim_time_s": c * 600.0, "type": t, "id": 10 + n,
                       "parent_id": 1, "lineage_id": 0, "cause": None, "payload": "</script><script>alert(1)</script>"})
    lines = [json.dumps(e) for e in ev]
    if dup_conflict:
        bad = dict(ev[1]); bad["type"] = "CONFLICT"
        lines.insert(2, json.dumps(bad))
    (d / "metrics.jsonl").write_text("\n".join(m) + "\n")
    (d / "events.jsonl").write_text("\n".join(lines) + "\n" + '{"event_seq": 999, "incompl')  # incomplete tail
    idx = {"schema_version": "world2.v1", "run_id": RUN, "projection_version": 1, "committed_through_commit_seq": commits,
           "last_event_seq": n,
           "metrics_segments": [{"path": "metrics.jsonl", "visible_bytes": (d / "metrics.jsonl").stat().st_size,
                                 "first_commit_seq": 1, "last_commit_seq": commits, "sealed": False, "sha256": None}],
           "events_segments": [{"path": "events.jsonl", "visible_bytes": len(("\n".join(lines) + "\n").encode()),
                                "first_commit_seq": 1, "last_commit_seq": commits, "first_event_seq": 1,
                                "last_event_seq": n, "sealed": False, "sha256": None}]}
    (d / "projection" / "index.json").write_text(json.dumps(idx))
    (d / "state" / "latest.json").write_text(json.dumps(state(commits)))
    (d / "run.log").write_text("FIXTURE run.log 測試\n")
    (d / "journal.sqlite3").write_bytes(b"SQLite format 3\0secret")
    return d


def seal(d: Path, tamper=False):
    s = d / "sealed"
    (s / "state").mkdir(parents=True)
    (s / "projection").mkdir()
    for rel in ("manifest.json", "state/latest.json", "projection/index.json", "metrics.jsonl", "events.jsonl", "run.log"):
        (s / rel).write_bytes((d / rel).read_bytes())
    (s / "STOPPED").write_text(json.dumps({"status": "STOPPED", "reason": "fixture end", "final_commit_seq": 5}))
    files = [{"path": rel, "sha256": sha(s / rel)} for rel in
             ("manifest.json", "state/latest.json", "projection/index.json", "metrics.jsonl", "events.jsonl", "run.log", "STOPPED")]
    if tamper:
        files[3]["sha256"] = "0" * 64
    (s / "SEALED_MANIFEST.json").write_text(json.dumps({"schema_version": "world2.sealed.v1", "run_id": RUN,
                                                        "state_hash": "ab" * 32, "files": files, "sealed_at_utc": "2026-12-04T19:30:00Z",
                                                        "commit_seq": 5, "last_event_seq": 15}))


class Srv:
    def __init__(self, runs_root):
        h = serve.make_handler(serve.Registry(Path(runs_root)), ROOT / "web" / "world2_observer")
        self.httpd = serve.http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)  # tests only: loopback, ephemeral
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def get(self, path, method="GET"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request(method, path)
        r = c.getresponse()
        body = r.read()
        c.close()
        try:
            return r.status, json.loads(body) if body else None
        except ValueError:
            return r.status, body

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class ViewerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "world2"
        self.root.mkdir()
        self.run = make_run(self.root)
        self.srv = Srv(self.root)

    def tearDown(self):
        self.srv.close()
        self.tmp.cleanup()

    def test_runs_and_state(self):
        st, j = self.srv.get("/api/runs")
        self.assertEqual(st, 200)
        self.assertEqual([r["run_id"] for r in j["runs"]], [RUN])
        self.assertEqual(j["runs"][0]["view_status"], "LIVE")
        st, j = self.srv.get(f"/api/runs/{RUN}/state")
        self.assertEqual(j["state"]["commit_seq"], 5)
        self.assertEqual(j["snapshot_commit_seq"], 5)

    def test_metrics_pinned_and_paged(self):
        st, j = self.srv.get(f"/api/runs/{RUN}/metrics?after_commit_seq=0&through_commit_seq=3&limit=2")
        self.assertEqual([r["commit_seq"] for r in j["rows"]], [1, 2])
        self.assertTrue(j["has_more"])
        st, j2 = self.srv.get(f"/api/runs/{RUN}/metrics?cursor={j['next_cursor']}&limit=2")
        self.assertEqual([r["commit_seq"] for r in j2["rows"]], [3])  # never beyond the pinned bound
        self.assertFalse(j2["has_more"])

    def test_cursor_bound_to_run_and_stream(self):
        st, j = self.srv.get(f"/api/runs/{RUN}/metrics?after_commit_seq=0&limit=1")
        st, j2 = self.srv.get(f"/api/runs/{RUN}/events?cursor={j['next_cursor']}")
        self.assertEqual(st, 400)
        self.assertEqual(j2["status"], "CURSOR_ERROR")

    def test_projection_lag_not_mixed(self):
        st, j = self.srv.get(f"/api/runs/{RUN}/metrics?after_commit_seq=0&through_commit_seq=9")
        self.assertEqual(j["status"], "PROJECTION_LAG")
        self.assertEqual(j["rows"], [])

    def test_events_ignore_incomplete_tail_and_limit_bound(self):
        st, j = self.srv.get(f"/api/runs/{RUN}/events?after_event_seq=0&limit=100000")
        seqs = [r["event_seq"] for r in j["rows"]]
        self.assertEqual(seqs, list(range(1, 16)))
        self.assertNotIn(999, seqs)
        self.assertEqual(serve.MAX_LIMIT, 1000)

    def test_conflicting_duplicate_is_error(self):
        self.srv.close(); self.tmp.cleanup()
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name) / "w"; self.root.mkdir()
        make_run(self.root, dup_conflict=True); self.srv = Srv(self.root)
        st, j = self.srv.get(f"/api/runs/{RUN}/events?after_event_seq=0")
        self.assertEqual(j["status"], "ERROR")

    def _rewrite_events(self, mutate):
        p = self.run / "events.jsonl"
        lines = p.read_text().split("\n")[:-1]  # complete lines only (drop the incomplete tail)
        lines = mutate(lines)
        body = "\n".join(lines) + "\n"
        p.write_text(body)
        idx = json.loads((self.run / "projection" / "index.json").read_text())
        idx["events_segments"][0]["visible_bytes"] = len(body.encode())
        (self.run / "projection" / "index.json").write_text(json.dumps(idx))

    def test_bad_complete_line_is_error(self):
        self._rewrite_events(lambda L: L[:4] + ['{"event_seq": 5, "broken'] + L[4:])
        st, j = self.srv.get(f"/api/runs/{RUN}/events?after_event_seq=0")
        self.assertEqual((j["status"], j["rows"]), ("ERROR", []))
        self.assertIn("unparsable", j["error"])

    def test_sequence_regression_is_error(self):
        self._rewrite_events(lambda L: L[:6] + [L[2]] + L[6:])
        st, j = self.srv.get(f"/api/runs/{RUN}/events?after_event_seq=0")
        self.assertEqual(j["status"], "ERROR")
        self.assertIn("regressed", j["error"])

    def test_state_header_and_payload_same_snapshot(self):
        st, j = self.srv.get(f"/api/runs/{RUN}/state")
        self.assertEqual(j["snapshot_commit_seq"], j["state"]["commit_seq"])
        self.assertEqual(j["last_event_seq"], j["state"]["last_event_seq"])

    def test_partial_json_keeps_last_good(self):
        self.srv.get(f"/api/runs/{RUN}/state")
        p = self.run / "state" / "latest.json"
        p.write_text('{"schema_version": "world2.v1", "commit_')
        os.utime(p, ns=(p.stat().st_atime_ns, p.stat().st_mtime_ns + 10**9))
        st, j = self.srv.get(f"/api/runs/{RUN}/state")
        self.assertEqual(j["view_status"], "ERROR")
        self.assertEqual(j["state"]["commit_seq"], 5)
        self.assertIn("projection_error", j["projection_error"])

    def test_read_only_and_no_journal_or_traversal(self):
        self.assertEqual(self.srv.get("/api/runs", "POST")[0], 405)
        for p in (f"/api/runs/{RUN}/journal.sqlite3", f"/runs/world2/{RUN}/journal.sqlite3", "/../serve.py",
                  "/%2e%2e/%2e%2e/etc/passwd", f"/api/runs/..%2F{RUN}/state", "/api/runs/not_a_run/state"):
            st, body = self.srv.get(p)
            self.assertIn(st, (404,), p)
            self.assertNotIn(b"secret", body if isinstance(body, bytes) else json.dumps(body).encode())

    def test_symlink_run_rejected(self):
        outside = Path(self.tmp.name) / "outside_0300_x_0123abce"
        outside.mkdir()
        (self.root / "20261205_0301_link_0123abce").symlink_to(outside)
        st, j = self.srv.get("/api/runs/20261205_0301_link_0123abce/state")
        self.assertEqual(st, 404)

    def test_stopped_status(self):
        (self.run / "STOPPED").write_text(json.dumps({"status": "STOPPED", "reason": "fixture"}))
        st, j = self.srv.get(f"/api/runs/{RUN}/state")
        self.assertEqual(j["view_status"], "STOPPED")

    def test_refuses_all_interfaces(self):
        with self.assertRaises(SystemExit):
            serve.check_bind("0.0.0.0", 8790)

    def test_pages_served(self):
        st, body = self.srv.get("/")
        self.assertEqual(st, 200)
        self.assertIn("ALife world2".encode(), body)
        st, body = self.srv.get("/data.js")
        self.assertIn(b"W2_LIVE", body)


def add_ahead_rows(d: Path):
    """Core publishes segments+index before latest.json: emulate commit 6 visible but state still at 5."""
    m = json.loads((d / "metrics.jsonl").read_text().splitlines()[-1])
    m.update(commit_seq=6, tick=60, alive=999)
    with open(d / "metrics.jsonl", "a") as f:
        f.write(json.dumps(m) + "\n")
    idx = json.loads((d / "projection" / "index.json").read_text())
    idx["committed_through_commit_seq"] = 6
    idx["metrics_segments"][0].update(visible_bytes=(d / "metrics.jsonl").stat().st_size, last_commit_seq=6)
    (d / "projection" / "index.json").write_text(json.dumps(idx))
    (d / "commit_telemetry.jsonl").write_text("".join(json.dumps({"commit_seq": c, "sqlite_commit_ms": 2.0 + c,
        "wall_time": "2026-12-04T19:00:00Z"}) + "\n" for c in range(1, 7)) + '{"commit_seq": 7, "sq')


class MeasureAndTelemetryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "world2"; self.root.mkdir()
        self.out = Path(self.tmp.name) / "reports"

    def tearDown(self):
        self.tmp.cleanup()

    def test_measure_pinned_to_state_snapshot(self):
        d = make_run(self.root); add_ahead_rows(d)
        self.assertIsNone(measure_run.main([str(d), "--out", str(self.out)]))
        r = json.loads((self.out / f"{RUN}_measure.json").read_text())
        self.assertEqual((r["status"], r["pinned_commit_seq"], r["commits_measured"]), ("OK", 5, 5))
        self.assertEqual(r["population"]["max_alive"], 7)  # the ahead row (alive 999) is excluded
        self.assertEqual(r["count_identity_violation_total"], 0)
        self.assertEqual(r["step_rate"]["sqlite_commit_ms_postcommit_audit"]["n"], 5)
        self.assertEqual(r["births_and_deaths"]["biological_death"]["label"], "未啟用 / disabled")

    def test_measure_conflicting_duplicate_reports_error(self):
        d = make_run(self.root, dup_conflict=True)
        self.assertEqual(measure_run.main([str(d), "--out", str(self.out)]), 2)
        r = json.loads((self.out / f"{RUN}_measure.json").read_text())
        self.assertEqual(r["status"], "ERROR")
        self.assertIn("conflicting duplicate", r["error"])

    def test_telemetry_endpoint_pinned_and_tail_safe(self):
        d = make_run(self.root); add_ahead_rows(d)
        srv = Srv(self.root)
        try:
            st, j = srv.get(f"/api/runs/{RUN}/telemetry")
        finally:
            srv.close()
        self.assertEqual(st, 200)
        self.assertEqual(j["status"], "POSTCOMMIT_AUDIT_ONLY")
        self.assertEqual([r["commit_seq"] for r in j["rows"]], [1, 2, 3, 4, 5])


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "world2"
        self.root.mkdir()
        self.run = make_run(self.root)
        self.out = Path(self.tmp.name) / "archive"

    def tearDown(self):
        self.tmp.cleanup()

    def build(self):
        return build_archive.main(["--runs-root", str(self.root), "--out", str(self.out),
                                   "--page-dir", str(ROOT / "web" / "world2_observer")])

    def test_unsealed_run_not_archived(self):
        self.build()
        data = (self.out / "data.js").read_text()
        self.assertIn("no sealed/ cut point yet", data)
        self.assertFalse((self.out / RUN).exists())

    def test_sealed_run_archived_escaped_with_sums(self):
        seal(self.run)
        self.assertEqual(self.build(), 0)
        js = (self.out / RUN / "data.js").read_text()
        self.assertNotIn("</script>", js)
        self.assertIn("\\u003c/script\\u003e", js)
        obj = json.loads(js[js.index("=") + 1:].strip().rstrip(";"))
        self.assertEqual(len(obj["events"]), 15)
        self.assertEqual(obj["state"]["process_status"]["biological_death"]["measurement_status"], "GAP_DISABLED")
        self.assertIn("未啟用", (self.out / "app.js").read_text())
        self.assertNotIn("journal.sqlite3", "".join(p.name for p in self.out.rglob("*")))
        sums = (self.out / "SHA256SUMS").read_text().splitlines()
        for line in sums:
            h, rel = line.split("  ", 1)
            self.assertEqual(sha(self.out / rel), h)

    def test_sums_exclude_live_files_and_all_lines_verify(self):
        seal(self.run)
        (self.out / "reports").mkdir(parents=True)
        live = self.out / "reports" / f"{RUN}_after_seal.log"
        live.write_text("start\n")
        (self.out / "viewer_logs").mkdir()
        (self.out / "viewer_logs" / "serve.log").write_text("GET /\n")
        (self.out / "screens").mkdir()
        (self.out / "screens" / "x.png").write_bytes(b"png")
        self.assertEqual(self.build(), 0)
        with open(live, "a") as f:
            f.write("done\n")  # keeps being written after the build, as on the board 2026-12-05
        sums = (self.out / "SHA256SUMS").read_text().splitlines()
        rels = [line.split("  ", 1)[1] for line in sums]
        self.assertEqual(sorted(rels), sorted([*build_archive.PAGE_FILES, *(f"{RUN}/{n}" for n in build_archive.PAGE_FILES)]))
        for line in sums:
            h, rel = line.split("  ", 1)
            self.assertEqual(sha(self.out / rel), h)

    def test_seal_commit_mismatch_rejected(self):
        seal(self.run)
        m = json.loads((self.run / "sealed" / "SEALED_MANIFEST.json").read_text())
        m["commit_seq"] = 4
        (self.run / "sealed" / "SEALED_MANIFEST.json").write_text(json.dumps(m))
        self.build()
        self.assertIn("sealed commit_seq 4", (self.out / "data.js").read_text())

    def test_tampered_seal_rejected(self):
        seal(self.run, tamper=True)
        self.build()
        self.assertIn("sha256 mismatch", (self.out / "data.js").read_text())
        self.assertFalse((self.out / RUN).exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
