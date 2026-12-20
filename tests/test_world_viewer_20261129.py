"""Tests for the v1 world observer (Lex 2026-11-29 17:50 "開始製作第一版網頁觀察模擬世界").

ZH：伺服器只開放兩個目錄且擋目錄穿越；W0 重播逐一比對原 run 的 commit state_hash，且與原 checkpoint 完全相同；
重播若與原 run 不符就拒絕（不輸出假畫面）；cell_sim 匯出的筆數與原檔相同。
EN: the server serves only two directories and blocks traversal; the W0 replay matches every original commit
state hash and the original checkpoints; a diverging replay is refused (no fabricated frames); cell_sim export
row counts equal the source files.

Author / 作者: Grok Bot ALife Project - Andreeva, 2026-11-29 (Asia/Taipei).
"""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

from tools.world_viewer import export_viewer_data as ex
from tools.world_viewer import serve

ROOT = Path(__file__).resolve().parents[1]
W0_RUN = ROOT / ex.W0_CAMPAIGN / "cpu64_B"
CELL_RUN = ROOT / ex.DEFAULT_CELL


class TestServeWhitelist(unittest.TestCase):
    def test_resolve_only_page_and_data(self):
        self.assertEqual(serve.resolve("/"), (serve.PAGE_DIR / "index.html").resolve())
        self.assertEqual(serve.resolve("/app.js"), (serve.PAGE_DIR / "app.js").resolve())
        for bad in ("/../cell/min_system.py", "/data/../../../cell/min_system.py", "/%2e%2e/README.md",
                    "/web/gemma_chat/avatar.jpg", "/data/", "/nonexistent.html"):
            self.assertIsNone(serve.resolve(bad), bad)

    def test_live_server_get_and_404(self):
        with tempfile.TemporaryDirectory() as d:
            old = serve.DATA_DIR
            serve.DATA_DIR = Path(d)
            (Path(d) / "manifest.json").write_text('{"datasets": []}')
            httpd = serve.http.server.ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
            th = threading.Thread(target=httpd.serve_forever, daemon=True); th.start()
            base = f"http://127.0.0.1:{httpd.server_address[1]}"
            try:
                self.assertIn(b"World Observer", urllib.request.urlopen(base + "/").read())
                self.assertEqual(json.loads(urllib.request.urlopen(base + "/data/manifest.json").read()), {"datasets": []})
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(base + "/../tests/__init__.py")
                self.assertEqual(cm.exception.code, 404)
            finally:
                httpd.shutdown(); httpd.server_close(); serve.DATA_DIR = old


@unittest.skipUnless((W0_RUN / "events.jsonl").exists(), "W0 campaign run not present")
class TestW0Export(unittest.TestCase):
    def test_replay_matches_every_commit_and_checkpoints(self):
        with tempfile.TemporaryDirectory() as d:
            info = ex.export_w0("t64", str(W0_RUN.relative_to(ROOT)), "replay", Path(d) / "out", 10, Path(d) / "work")
            self.assertEqual(info["mode"], "replay")
            meta = json.load(open(Path(d) / "out/t64/meta.json"))
            n_commits = sum(1 for l in open(W0_RUN / "events.jsonl") if '"type":"commit"' in l)
            self.assertEqual(meta["commits_verified"], n_commits)
            fr = np.fromfile(Path(d) / "out/t64/frames.f32", dtype="<f4").reshape(len(meta["frame_ticks"]), len(meta["species"]), meta["nx"], meta["ny"])
            ck_ticks, ck = ex.w0_checkpoints(W0_RUN)
            for t, f in zip(ck_ticks, ck):
                self.assertTrue(np.array_equal(fr[meta["frame_ticks"].index(t)], f), t)

    def test_diverging_replay_is_refused(self):
        _, _, _, _, commits, _ = ex.w0_common(W0_RUN)
        t = sorted(commits)[5]; commits[t] = "0" * 64
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(RuntimeError):
                ex.w0_replay(W0_RUN, Path(d) / "w", 10, commits)


@unittest.skipUnless((CELL_RUN / "gates.json").exists(), "cell_sim run not present")
class TestCellExport(unittest.TestCase):
    def test_counts_equal_sources(self):
        with tempfile.TemporaryDirectory() as d:
            ex.export_cell("c", str(CELL_RUN.relative_to(ROOT)), Path(d))
            cols = json.load(open(Path(d) / "c/divisions.json"))
            n = sum(1 for _ in open(CELL_RUN / "m4_divisions.jsonl"))
            self.assertTrue(all(len(v) == n for v in cols.values()))
            lin = json.load(open(Path(d) / "c/lineage.json"))
            self.assertEqual(len(lin["rows"]), sum(1 for _ in open(CELL_RUN / "m5_lineage.jsonl")))
            s = json.load(open(Path(d) / "c/summary.json"))
            self.assertEqual(s["M4"], json.load(open(CELL_RUN / "gates.json"))["M4"])


if __name__ == "__main__":
    unittest.main()
