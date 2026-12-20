"""W0 / P0 / D0-core tests (CPU, lightweight). Author: Grok Bot ALife Project - Andreeva, 2026-11-28.
Run: python3 -m pytest tests/test_world_w0.py -q   (or python3 tests/test_world_w0.py)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

from world.budget import BudgetError, freeze, load_frozen  # noqa: E402
from world.canonical import canonical_json, sha256_json  # noqa: E402
from world.clock import Clock, ClockError  # noqa: E402
from world.contracts import ContractError, FieldSpec, ModelSpec, validate_profile  # noqa: E402
from world.ledger import Ledger  # noqa: E402
from world.contracts import Transfer  # noqa: E402
from world.registry import EntityRegistry  # noqa: E402
from world.rng import Streams  # noqa: E402
from world.units import UnitError, to_si  # noqa: E402
from world import numerics  # noqa: E402

CFG = os.path.join(ROOT, "world", "configs", "d0_env_64.json")


def _field(name, writer="m1", unit="mol"):
    return FieldSpec(name, unit, "float64", (4, 4), (0.0, None), writer, "conserved_amount")


def _model(mid, writes, units=None):
    return ModelSpec(mid, "1", "env", "t", tuple(writes), tuple(writes), units or {w: "mol" for w in writes},
                     "fixed", (), (), ())


class TestContracts(unittest.TestCase):
    def test_double_writer_rejected(self):
        with self.assertRaises(ContractError):
            validate_profile([_field("A")], [_model("m1", ["A"]), _model("m2", ["A"])])

    def test_undeclared_field_rejected(self):
        with self.assertRaises(ContractError):
            validate_profile([_field("A")], [_model("m1", ["B"])])

    def test_unit_mismatch_rejected(self):
        with self.assertRaises(UnitError):
            validate_profile([_field("A")], [_model("m1", ["A"], {"A": "K"})])
        with self.assertRaises(UnitError):
            to_si(1.0, "K", "mol")

    def test_celsius_not_registered(self):
        with self.assertRaises(UnitError):
            to_si(20.0, "degC", "K")

    def test_schema_hash_deterministic(self):
        a = validate_profile([_field("A")], [_model("m1", ["A"])])
        b = validate_profile([_field("A")], [_model("m1", ["A"])])
        self.assertEqual(a, b)

    def test_ids_not_reused_slots_reused(self):
        r = EntityRegistry(2)
        a, sa = r.allocate()
        b, _ = r.allocate()
        r.retire(a)
        c, sc = r.allocate()
        self.assertEqual(sc, sa)
        self.assertNotIn(c, (a, b))

    def test_canonical_rejects_nan(self):
        with self.assertRaises(ValueError):
            canonical_json({"x": float("nan")})
        self.assertEqual(canonical_json({"b": -0.0, "a": 1}), '{"a":1,"b":0.0}')


class TestClockRng(unittest.TestCase):
    def test_exact_ticks(self):
        c = Clock(Fraction(86400), 10)
        self.assertEqual(c.ticks_for_seconds(Fraction(172800)), 2)
        with self.assertRaises(ClockError):
            c.ticks_for_seconds(Fraction(100))
        with self.assertRaises(ClockError):
            Clock(Fraction(1), 2 ** 63)

    def test_counter_rng_order_independent(self):
        s = Streams(7)
        x1 = s.uniform("a", 5, 3)
        s.uniform("b", 0, 100)
        x2 = s.uniform("a", 5, 3)
        self.assertTrue(np.array_equal(x1, x2))
        self.assertFalse(np.array_equal(x1, Streams(8).uniform("a", 5, 3)))


class TestLedger(unittest.TestCase):
    def test_closure_and_violation(self):
        L = Ledger(["X"], {"X": 10.0})
        ok = L.close_step(1, {"X": 10.0}, {"X": 11.0}, [Transfer("t1", "source:external:X", "grid:X", "X", 1.0)])
        self.assertTrue(ok["ok"])
        bad = L.close_step(2, {"X": 11.0}, {"X": 11.5}, [])
        self.assertFalse(bad["ok"])

    def test_unbooked_route_rejected(self):
        L = Ledger(["X"], {"X": 1.0})
        with self.assertRaises(ValueError):
            L.close_step(1, {"X": 1.0}, {"X": 1.0}, [Transfer("t", "grid:X", "grid:X", "X", 0.1)])


class TestBudget(unittest.TestCase):
    def test_frozen_and_edit_refused(self):
        d = freeze({"profile": "t", "limits": {"max_steps": 1}})
        tmp = tempfile.mkdtemp()
        p = os.path.join(tmp, "b.json")
        json.dump(d, open(p, "w"))
        load_frozen(p, d["frozen_sha256"])
        with self.assertRaises(BudgetError):
            load_frozen(p, "0" * 64)
        d["limits"]["max_steps"] = 2
        json.dump(d, open(p, "w"))
        with self.assertRaises(BudgetError):
            load_frozen(p, None)
        shutil.rmtree(tmp)


class TestNumerics(unittest.TestCase):
    def test_diffusion_analytic_and_mass(self):
        r = numerics.diffusion_case("cpu-numpy-fp64", nx=32, ny=32, rate_time=0.5)
        self.assertLess(r["error_perturbation_L2"], 0.01)
        self.assertLess(r["mass_rel_change"], 1e-12)


def _run(args, cwd):
    return subprocess.run([sys.executable, "-m", "world.run"] + args, cwd=cwd, capture_output=True, text=True)


class TestRunReplay(unittest.TestCase):
    """Small end-to-end: same seed bit-identical, budget stop, commands (shortened config)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        c = json.load(open(CFG))
        c["steps"] = 400
        c["checkpoint_interval"] = 100
        c["commands"] = [x for x in c["commands"] if x["apply_at_tick"] <= 300] + [
            dict(c["commands"][0], idempotency_key="k-t1", apply_at_tick=200, expires_at_tick=210)]
        cls.cfg = os.path.join(cls.tmp, "cfg.json")
        json.dump(c, open(cls.cfg, "w"))
        b = freeze({"profile": "test", "limits": {"max_steps": 400, "max_wall_seconds": 300, "max_rss_mib": 512,
                                                  "max_gpu_alloc_mib": 0, "max_disk_mib": 200}})
        cls.bud = os.path.join(cls.tmp, "b.json")
        json.dump(b, open(cls.bud, "w"))
        cls.sha = b["frozen_sha256"]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_same_seed_identical_and_verify(self):
        dirs = []
        for n in ("a", "b"):
            d = os.path.join(self.tmp, n)
            r = _run(["run", "--config", self.cfg, "--budget", self.bud, "--budget-sha", self.sha, "--run-dir", d], ROOT)
            self.assertEqual(r.returncode, 0, r.stderr)
            dirs.append(d)
        from world.report import compare, verify
        self.assertTrue(compare(*dirs)["all_equal"])
        v = verify(dirs[0])
        self.assertTrue(v["all_internal_checks_pass"])
        self.assertEqual(v["events"]["types"].get("command_applied"), 1)

    def test_budget_exceeded_stops(self):
        b = freeze({"profile": "tiny", "limits": {"max_steps": 400, "max_wall_seconds": 300, "max_rss_mib": 512,
                                                  "max_gpu_alloc_mib": 0, "max_disk_mib": 0.05}})
        p = os.path.join(self.tmp, "tiny.json")
        json.dump(b, open(p, "w"))
        d = os.path.join(self.tmp, "tiny")
        r = _run(["run", "--config", self.cfg, "--budget", p, "--budget-sha", b["frozen_sha256"], "--run-dir", d], ROOT)
        self.assertEqual(r.returncode, 3, r.stderr)
        res = json.load(open(os.path.join(d, "run_result.json")))
        self.assertEqual(res["status"], "FAIL_BUDGET")
        self.assertIn('"budget_exceeded"', open(os.path.join(d, "events.jsonl")).read())

    def test_crash_resume_equals_uninterrupted(self):
        ref = os.path.join(self.tmp, "ref")
        _run(["run", "--config", self.cfg, "--budget", self.bud, "--budget-sha", self.sha, "--run-dir", ref], ROOT)
        for point, tick in (("after_step", 257), ("after_ckpt_write", 300)):
            d = os.path.join(self.tmp, "crash_" + point)
            r = _run(["run", "--config", self.cfg, "--budget", self.bud, "--budget-sha", self.sha, "--run-dir", d,
                      "--crash-at-tick", str(tick), "--crash-point", point], ROOT)
            self.assertEqual(r.returncode, -9)
            r = _run(["resume", "--run-dir", d, "--budget-sha", self.sha], ROOT)
            self.assertEqual(r.returncode, 0, r.stderr)
            from world.report import compare, verify
            self.assertTrue(compare(ref, d)["all_equal"])
            self.assertTrue(verify(d)["all_internal_checks_pass"])

    def test_wrong_budget_sha_refused(self):
        d = os.path.join(self.tmp, "refuse")
        r = _run(["run", "--config", self.cfg, "--budget", self.bud, "--budget-sha", "0" * 64, "--run-dir", d], ROOT)
        self.assertEqual(r.returncode, 4)


if __name__ == "__main__":
    unittest.main()
