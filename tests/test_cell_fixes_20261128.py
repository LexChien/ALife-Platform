"""Regression tests for the four cell-sim defect groups fixed on 2026-11-28 (Plan 49 G08-G11).

1. dna/store.py: every individual gets a pedigree record; the genome file is never overwritten.
2. cell/population.py: private RNG for every draw, warm-up/capture leave no trace, full restart state.
3. cell/report.py: gates read the run's frozen parameters; M4 is graded on every division (no p95 gate).
4. salvage: the adenylate that salvage adds has a booked source and pays ATP (mass/energy conserving).

Author / 作者: Grok Bot ALife Project - Andreeva, 2026-11-28 (Asia/Taipei).
"""
import json
import tempfile
import unittest
from pathlib import Path

from cell import metabolism
from cell.genome_map import build_gene_table
from cell.params import FROZEN_PARAMS_FILE, PARAM_DIR, freeze_params, load_frozen_params, load_params
from cell.state import founder_lipids, initial_state
from dna import Genome, GenomeStore

try:
    import torch
    HAVE_TORCH = True
    HAVE_CUDA = torch.cuda.is_available()
except Exception:  # pragma: no cover
    HAVE_TORCH = HAVE_CUDA = False


# ----------------------------------------------------------------------------- 1. pedigree
class TestStorePedigree(unittest.TestCase):
    def test_same_genotype_different_parents_keeps_both_pedigrees(self):
        with tempfile.TemporaryDirectory() as d:
            store = GenomeStore(d)
            a, b = Genome(theta=[0.1]), Genome(theta=[0.9])
            store.put(a); store.put(b)
            c1 = Genome(theta=[0.5], parents=[a.genome_id], generation=1)
            c2 = Genome(theta=[0.5], parents=[b.genome_id], generation=1)
            self.assertEqual(c1.genome_id, c2.genome_id)          # identical heritable content
            store.put(c1, individual_id="cell-1"); store.put(c2, individual_id="cell-2")
            recs = GenomeStore(d).individuals(c1.genome_id)
            self.assertEqual([r["individual_id"] for r in recs], ["cell-1", "cell-2"])
            self.assertEqual([r["parents"] for r in recs], [[a.genome_id], [b.genome_id]])
            # the content-addressed file keeps the first individual's parents, it is not overwritten
            self.assertEqual(GenomeStore(d).get(c1.genome_id).parents, [a.genome_id])
            anc = GenomeStore(d).ancestry(c1.genome_id)
            self.assertIn(a.genome_id, anc); self.assertIn(b.genome_id, anc)

    def test_reput_same_individual_is_idempotent_across_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            g = Genome(theta=[0.3])
            GenomeStore(d).put(g, individual_id="x")
            GenomeStore(d).put(g, individual_id="x")
            self.assertEqual(len(GenomeStore(d).lineage()), 1)


# ----------------------------------------------------------------------------- 2. RNG / restart state
@unittest.skipUnless(HAVE_TORCH, "torch not importable")
class TestCellBatchRng(unittest.TestCase):
    def _batch(self, device, seed=3, graph=False):
        from cell.population import CellBatch
        p = load_params(); g = build_gene_table(p)
        return CellBatch(p, g, 16, dt=1.0, device=device, seed=seed, steps_per_graph=20, use_graph=graph)

    @staticmethod
    def _state(cb):
        return {k: getattr(cb, k).detach().cpu().clone() for k in cb._STATE}

    def _assert_same(self, a, b):
        for k in a:   # bit-exact, NaN == NaN (ready_t is NaN until a cell is ready)
            x, y = a[k], b[k]
            if x.is_floating_point():
                self.assertTrue(torch.equal(torch.isnan(x), torch.isnan(y)), k)
                x, y = torch.nan_to_num(x, nan=0.0), torch.nan_to_num(y, nan=0.0)
            self.assertTrue(torch.equal(x, y), k)

    def _devices(self):
        return ["cpu"] + (["cuda"] if HAVE_CUDA else [])

    def test_global_rng_use_does_not_change_the_batch(self):
        for dev in self._devices():
            for graph in ((False, True) if dev == "cuda" else (False,)):
                a, b = self._batch(dev, graph=graph), self._batch(dev, graph=graph)
                for _ in range(5):
                    a.advance()
                    torch.rand(1000, device=dev); torch.randn(10, device=dev)   # foreign global draws
                    b.advance()
                self._assert_same(self._state(a), self._state(b))

    def test_batch_does_not_reseed_the_global_rng(self):
        torch.manual_seed(123); x = torch.rand(4)
        torch.manual_seed(123); self._batch("cpu", seed=99); y = torch.rand(4)
        self.assertTrue(torch.equal(x, y))

    def test_checkpoint_restore_replays_the_same_trajectory(self):
        for dev in self._devices():
            for graph in ((False, True) if dev == "cuda" else (False,)):
                cb = self._batch(dev, graph=graph)
                cb.advance()
                ck = cb.checkpoint()
                for _ in range(4):
                    cb.advance()
                frac = torch.full((4,), 0.47, device=cb.dev); idx = torch.arange(4, device=cb.dev)
                cb.divide(idx, frac, torch.tensor([True, False, True, False], device=cb.dev))
                cb.advance()
                first = self._state(cb)
                cb.restore_checkpoint(ck)
                for _ in range(4):
                    cb.advance()
                cb.divide(idx, frac, torch.tensor([True, False, True, False], device=cb.dev))
                cb.advance()
                self._assert_same(first, self._state(cb))

    @unittest.skipUnless(HAVE_CUDA, "CUDA not available")
    def test_graph_warmup_and_capture_leave_no_trace(self):
        cb = self._batch("cuda", graph=True)
        s0 = cb.checkpoint()
        cb.advance()                        # warm-up + capture + first replay
        after_first = self._state(cb)
        cb.restore_checkpoint(s0)
        cb.advance()                        # pure replay from the same start
        self._assert_same(after_first, self._state(cb))

    def test_state_list_covers_every_dynamic_tensor(self):
        cb = self._batch("cpu")
        constants = {"L", "aa", "mask_metabolic", "mask_membrane", "per_rib"}
        tensors = {k for k, v in vars(cb).items() if isinstance(v, torch.Tensor)}
        self.assertEqual(tensors - constants - set(cb._STATE), set())


# ----------------------------------------------------------------------------- 3. frozen params + strict M4
def _write_m4(run: Path, outlier: bool):
    with (run / "m4_divisions.jsonl").open("w") as fh:
        for gen in range(10):
            for s in range(100):
                f = 0.5 + 0.0002 * (s - 50)
                if outlier and gen == 9 and s == 0:
                    f = 0.04                                            # one bad division out of 1000
                fh.write(json.dumps({"gen": gen, "slot": s, "was_ready": True, "volume_left_fraction": f,
                                     "min_period_s": 40.0, "mind_conservation": 1.0, "doubling_s": 6300.0,
                                     "sa_v_at_division_um_inv": 12.0}) + "\n")
    with (run / "m4_generations.jsonl").open("w") as fh:
        for gen in range(10):
            fh.write(json.dumps({"gen": gen, "not_ready": 0, "nan_state": False, "dead": 0,
                                 "self_made_lipid_fraction_mean": 0.9, "max_closure": 0.0}) + "\n")


class TestStrictReport(unittest.TestCase):
    def test_one_bad_division_fails_m4_even_with_small_p95(self):
        from cell.report import compute_gates, gate_m4
        with tempfile.TemporaryDirectory() as d:
            run = Path(d)
            _write_m4(run, outlier=True)
            g = gate_m4(run)
            self.assertLessEqual(g["secondary_unapproved_volume_deviation_p95"], 0.10)
            self.assertAlmostEqual(g["volume_deviation_max"], 0.92, places=6)
            self.assertEqual(g["n_divisions_dev_gt_10pct"], 1)
            self.assertEqual(g["gate_volume_deviation_every_division_le_10pct"], "FAIL")
            self.assertEqual(g["gate_site_within_centre_10pct_every_division"], "FAIL")
            self.assertEqual(g["status"], "FAIL")
            self.assertFalse(any("p95" in k for k in g if k.startswith("gate_")))
            self.assertEqual(compute_gates(run)["Plan45"]["P3_L-A3_ge_3_generations_and_dev_le_10pct"], "FAIL")
            _write_m4(run, outlier=False)
            self.assertEqual(gate_m4(run)["status_plan44_original_criteria"], "PASS")

    def test_gates_read_frozen_params_not_current_defaults(self):
        from cell.report import compute_gates
        with tempfile.TemporaryDirectory() as d:
            run = Path(d)
            _write_m4(run, outlier=False)
            g = compute_gates(run)
            self.assertTrue(g["provenance"]["status"].startswith("NOT VERIFIABLE"))
            self.assertIn("MISSING", g["frozen_params"]["status"])
            info = freeze_params(run)
            self.assertEqual((run / FROZEN_PARAMS_FILE).read_bytes(), (PARAM_DIR / "syn3a_core.json").read_bytes())
            data = json.loads((run / FROZEN_PARAMS_FILE).read_text())
            data["constants"]["m5_mutation_rate_per_locus"]["value"] = 0.123   # run-specific value
            (run / FROZEN_PARAMS_FILE).write_text(json.dumps(data))
            self.assertEqual(load_frozen_params(run)["m5_mutation_rate_per_locus"], 0.123)
            self.assertNotEqual(load_params()["m5_mutation_rate_per_locus"], 0.123)
            g = compute_gates(run)
            self.assertEqual(g["provenance"]["table"]["m5_mutation_rate_per_locus"]["value"], 0.123)
            self.assertEqual(len(info["sha256"]), 64)


# ----------------------------------------------------------------------------- 4. salvage conservation
# composition per molecule: (adenine moieties, ribose moieties, phosphorus atoms)
COMP = {"adenosine": (1, 1, 0), "adenine": (1, 0, 0), "ATP": (1, 1, 3), "ADP": (1, 1, 2), "AMP": (1, 1, 1),
        "Pi": (0, 0, 1), "PPi": (0, 0, 2), "R1P": (0, 1, 1), "R5P": (0, 1, 1), "PRPP": (0, 1, 3), "H2O": (0, 0, 0)}


class TestSalvageConservation(unittest.TestCase):
    def test_route_balances_and_matches_net_stoichiometry(self):
        p = load_params(); k = p["salvage_import_atp_per_nucleoside"]
        route = [  # (lhs, rhs) with coefficients; import is counted by its ATP use only
            ({"ATP": k, "H2O": k}, {"ADP": k, "Pi": k}),
            ({"adenosine": 1, "Pi": 1}, {"adenine": 1, "R1P": 1}),
            ({"R1P": 1}, {"R5P": 1}),
            ({"R5P": 1, "ATP": 1}, {"PRPP": 1, "AMP": 1}),
            ({"adenine": 1, "PRPP": 1}, {"AMP": 1, "PPi": 1}),
            ({"PPi": 1, "H2O": 1}, {"Pi": 2}),
            ({"AMP": 2, "ATP": 2}, {"ADP": 4}),
        ]
        net = {}
        for lhs, rhs in route:
            for side, sign in ((lhs, -1), (rhs, 1)):
                for m, c in side.items():
                    net[m] = net.get(m, 0.0) + sign * c
            for i in range(3):   # every single reaction conserves adenine, ribose and phosphorus
                self.assertAlmostEqual(sum(c * COMP[m][i] for m, c in lhs.items()),
                                       sum(c * COMP[m][i] for m, c in rhs.items()))
        st = metabolism.salvage_stoichiometry(p)
        self.assertAlmostEqual(net["ATP"], st["atp"]); self.assertAlmostEqual(net["ADP"], st["adp"])
        self.assertAlmostEqual(net["Pi"], st["pi"]); self.assertAlmostEqual(net["adenosine"], st["medium_adenosine"])
        for m in ("adenine", "R1P", "R5P", "PRPP", "AMP", "PPi"):
            self.assertAlmostEqual(net.get(m, 0.0), 0.0, msg=m)

    def test_salvage_takes_a_source_and_pays_atp(self):
        p = load_params(); g = build_gene_table(p); s = metabolism.salvage_stoichiometry(p)
        st = initial_state(p, g, seed=0)
        st.lipids *= 1.1
        atp0, adp0 = st.atp, st.adp
        r = metabolism.salvage_adenylate(p, st)
        n = r["adenylate_imported"]
        self.assertAlmostEqual(n, 0.1 * p["adenylate_pool"], delta=1.0)
        self.assertAlmostEqual(r["medium_adenosine_taken"], n)
        self.assertAlmostEqual(st.atp, atp0 + s["atp"] * n, delta=1e-6 * atp0)
        self.assertAlmostEqual(st.adp, adp0 + s["adp"] * n, delta=1e-6 * adp0)
        self.assertAlmostEqual((st.atp + st.adp) / st.lipids, p["adenylate_pool"] / founder_lipids(p), places=6)
        self.assertFalse(r["atp_limited"])

    def test_salvage_never_spends_atp_the_cell_does_not_have(self):
        p = load_params(); g = build_gene_table(p); s = metabolism.salvage_stoichiometry(p)
        st = initial_state(p, g, seed=0)
        st.lipids *= 3.0
        atp0 = st.atp
        r = metabolism.salvage_adenylate(p, st)
        self.assertTrue(r["atp_limited"])
        self.assertGreaterEqual(st.atp, -1e-9)
        self.assertAlmostEqual(r["adenylate_imported"], atp0 / -s["atp"], delta=1e-6 * atp0)

    def test_step_closure_counts_only_the_booked_import(self):
        p = load_params(); g = build_gene_table(p)
        st = initial_state(p, g, seed=1)
        st.lipids *= 1.05
        before = st.atp + st.adp
        led = metabolism.step(p, g, st, 1.0, {})
        self.assertGreater(led["adenylate_salvaged"], 0.0)
        self.assertAlmostEqual(st.atp + st.adp, before + led["adenylate_salvaged"], delta=1e-6 * before)
        self.assertLessEqual(led["closure_error"], 1e-12)
        self.assertAlmostEqual(led["atp_salvage"], -metabolism.salvage_stoichiometry(p)["atp"] * led["adenylate_salvaged"])

    @unittest.skipUnless(HAVE_TORCH, "torch not importable")
    def test_population_adenylate_ledger_closes(self):
        from cell.population import CellBatch
        p = load_params(); g = build_gene_table(p)
        devs = ["cpu"] + (["cuda"] if HAVE_CUDA else [])
        for dev in devs:
            cb = CellBatch(p, g, 32, dt=1.0, device=dev, seed=2, steps_per_graph=60, use_graph=(dev == "cuda"))
            for _ in range(60):
                cb.advance()
            idx = torch.arange(16, device=cb.dev)
            cb.divide(idx, torch.full((16,), 0.45, device=cb.dev), torch.ones(16, dtype=torch.bool, device=cb.dev))
            cb.frozen[16] = 1.0; cb.ready_t[16] = float(cb.t)
            cb.divide_into(torch.tensor([16], device=cb.dev), torch.tensor([17], device=cb.dev))
            for _ in range(20):
                cb.advance()
            self.assertGreater(float(cb.salvaged.sum()), 0.0)
            self.assertLess(cb.adenylate_ledger_residual(), 1e-5, dev)
            self.assertLessEqual(float(cb.max_closure), 1e-5)
            ratio = float(cb.salvage_atp.sum() / cb.salvaged.sum())
            self.assertAlmostEqual(ratio, -metabolism.salvage_stoichiometry(p)["atp"], places=6)


if __name__ == "__main__":
    unittest.main()
