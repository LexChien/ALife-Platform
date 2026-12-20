"""Tests for the world life layer v1 and viewer v2 (Lex 2026-11-30 01:05-01:07: 生老病死 + 企劃對照).

ZH：同種子結果逐位元相同、不同種子不同；物質與病原帳本每 tick 閉合；生命史一致（id 不重用、死後無事件、
每個死亡有死因）；分裂時舊極女兒得 63% 損傷；校準倍增中位數在 6306 s ±5%；W0 擴散核心未被更動；
匯出與網頁只用真實 run 資料。
EN: same seed gives bit-identical results and a different seed does not; material and pathogen ledgers close every
tick; life histories are consistent (ids never reused, nothing after death, every death has a cause); the old-pole
daughter receives 63% of the damage; calibration median doubling is within 6306 s +/- 5%; the W0 diffusion kernel
is unchanged; the exporter and viewer use real run data only.

Author / 作者: Grok Bot ALife Project - Andreeva, 2026-11-30 (Asia/Taipei).
"""
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from world.backend import NumpyEnv
from world.life import gates as G
from world.life.model import CAUSES, LifeWorld, load_cell_samples, load_profile
from world.life.run import run
from tools.world_viewer import export_life_data as exl

ROOT = Path(__file__).resolve().parents[1]
CELL = load_cell_samples()


def events(run_dir: Path):
    with open(run_dir / "events.jsonl") as f:
        for line in f:
            yield json.loads(line)


def short_profile(d: Path, steps=900) -> Path:
    prof = load_profile()
    prof["steps"] = steps
    prof["commands"] = [{"t": 300, "name": "seed_pathogen", "args": {"i": 32, "j": 32, "amount": 3000.0}},
                        {"t": 400, "name": "supply_off", "args": {"i0": 0, "i1": 64, "j0": 0, "j1": 64}}]
    prof["params"]["toxin_box"]["value"] = [26, 34, 26, 34]
    p = d / "short.json"
    p.write_text(json.dumps(prof))
    return p


class TestLifeModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        cls.prof_path = short_profile(d)
        cls.res = run(d / "a", 11, profile=str(cls.prof_path), quiet=True)
        cls.res_b = run(d / "b", 11, profile=str(cls.prof_path), frames=False, quiet=True)
        cls.res_c = run(d / "c", 12, profile=str(cls.prof_path), frames=False, quiet=True)
        cls.run_dir = d / "a"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_determinism(self):
        self.assertEqual(self.res["final_state_hash"], self.res_b["final_state_hash"])
        self.assertEqual(self.res["commit_hashes"], self.res_b["commit_hashes"])
        self.assertNotEqual(self.res["final_state_hash"], self.res_c["final_state_hash"])

    def test_ledgers_close(self):
        self.assertLessEqual(self.res["ledger"]["max_rel_err"], 1e-9)
        self.assertLessEqual(self.res["vledger"]["max_rel_err"], 1e-9)

    def test_life_history_integrity_and_all_stages(self):
        an = G.analyse(self.run_dir)
        self.assertEqual(an["n_integrity_errors"], 0, an["integrity_errors"])
        c = self.res["counts"]
        self.assertGreater(c["births"], 64)
        self.assertGreater(c["infections"], 0)
        self.assertGreater(c["death_lysis"], 0)
        self.assertGreater(c["death_starvation"], 0)
        ids = []
        for ev in events(self.run_dir):
            if ev["ev"] == "birth":
                ids.append(ev["id"])
            if ev["ev"] == "death":
                self.assertIn(ev["cause"], CAUSES)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), c["births"])

    def test_damage_partition_old_pole_63(self):
        an = G.analyse(self.run_dir)
        self.assertGreater(an["old_share_n"], 100)
        self.assertAlmostEqual(an["old_share_of_damage"], 0.63, places=6)

    def test_latent_and_burst_within_hadas_range(self):
        an = G.analyse(self.run_dir)
        self.assertGreaterEqual(an["latent_s_min"], 21 * 60 - 1e-6)
        self.assertLessEqual(an["latent_s_max"], 35 * 60 + 1e-6)
        self.assertGreaterEqual(an["burst_min"], 12)
        self.assertLessEqual(an["burst_max"], 150)

    def test_dead_never_reappear_in_frames(self):
        with np.load(self.run_dir / "frames.npz") as zf:
            z = {k: zf[k] for k in ("t", "off", "id")}
        ended = {}
        for ev in events(self.run_dir):
            if ev["ev"] in ("death", "division"):
                ended[ev["id"]] = ev["t"]
        for f, t in enumerate(z["t"]):
            ids = z["id"][z["off"][f]:z["off"][f + 1]]
            for i in ids[:500]:
                self.assertFalse(int(i) in ended and ended[int(i)] < t, (int(i), int(t)))

    def test_export_matches_run(self):
        with tempfile.TemporaryDirectory() as d:
            man = exl.export(self.run_dir, Path(d))
            ind = json.loads((Path(d) / "individuals.json").read_text())
            self.assertEqual(len(ind["id"]), self.res["counts"]["births"])
            meta = json.loads((Path(d) / "frames_meta.json").read_text())
            n = np.fromfile(Path(d) / "frames_id.i32", dtype="<i4").size
            self.assertEqual(meta["off"][-1], n)
            self.assertEqual(man["final_state_hash"], self.res["final_state_hash"])


class TestCalibrationAndKernel(unittest.TestCase):
    def test_calibration_doubling(self):
        cal = G.calibration(steps=500)
        self.assertGreater(cal["n_divisions"], 64)
        self.assertLessEqual(abs(cal["doubling_median_s"] - 6306) / 6306, 0.05)

    def test_w0_kernel_unchanged(self):
        env = NumpyEnv(4, 3, ["S"])
        rng = np.random.default_rng(3)
        a = rng.random((4, 3))
        env.set_field("S", a)
        k, lam = 0.2, 0.01
        env.step("S", k, lam, 0.0)
        ref = a.copy()
        fx = k * (a[1:, :] - a[:-1, :]); fy = k * (a[:, 1:] - a[:, :-1])
        ref[:-1, :] += fx; ref[1:, :] -= fx; ref[:, :-1] += fy; ref[:, 1:] -= fy; ref -= lam * a
        np.testing.assert_array_equal(env.get_field("S"), ref)

    def test_life_does_not_import_or_modify_w0_world(self):
        src = (ROOT / "world/life/model.py").read_text()
        self.assertIn("from world.backend import NumpyEnv", src)
        self.assertNotIn("world.kernel", src)


class TestViewerV2Static(unittest.TestCase):
    def test_tabs_and_data_only(self):
        html = (ROOT / "web/world_observer/index.html").read_text()
        for t in ('data-tab="life"', 'data-tab="plan"', 'id="tab-life"', 'id="tab-plan"', 'src="life.js"'):
            self.assertIn(t, html)
        js = (ROOT / "web/world_observer/life.js").read_text()
        self.assertNotIn("http://", js)
        self.assertNotIn("Math.random() *", js.replace("L.fr.id[a + Math.floor(Math.random() * (b - a))]", ""))

    def test_plan_check_covers_all_rules(self):
        with tempfile.TemporaryDirectory() as d:
            p = short_profile(Path(d), steps=400)
            out = Path(d) / "r"
            run(out, 5, profile=str(p), quiet=True)
            cal = G.calibration(steps=300)
            an = G.analyse(out)
            rows = G.plan_check(out, cal, an)
            ids = {r["rule"] for r in rows}
            self.assertEqual(ids, {f"L{i:02d}" for i in range(1, 28)})
            for r in rows:
                self.assertIn("verdict", r)
                self.assertTrue(r["source"])


if __name__ == "__main__":
    unittest.main()
