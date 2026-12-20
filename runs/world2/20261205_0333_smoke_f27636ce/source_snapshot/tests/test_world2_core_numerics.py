"""Meaningful board-only environmental verification, separate from biology.

The long W0 reproduction is explicitly run via world2.numerics, not on every
unit-test invocation. These tests use small physical problems with analytic
limits and inspect externally observable invariants.
"""
import copy
import math
import unittest

import numpy as np

from world2.environment import DEFAULT_SUBSTEPS, advance_fields, initialize_fields
from world2.numerics import _difference


class EnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.grid = {"w": 8, "h": 6, "spacing": {"value": 1.0, "unit": "m"}}

    @staticmethod
    def specs(diffusion=0.1, decay=0.0, source=0.0):
        return {"N": {"diffusivity_m2_s": diffusion, "decay_rate_s_inv": decay,
                      "source_rate_per_s": source, "unit": "mol",
                      "initial": {"kind": "random_uniform", "min": 0.5, "max": 1.5}}}

    def test_private_rng_and_initialization_order(self):
        spec = self.specs()
        a = initialize_fields(self.grid, spec, np.random.default_rng(7))
        global_state = np.random.get_state()
        try:
            np.random.random(1000)
        finally:
            np.random.set_state(global_state)
        b = initialize_fields(self.grid, spec, np.random.default_rng(7))
        np.testing.assert_array_equal(a["N"], b["N"])
        self.assertEqual(a["N"].shape, (6, 8))
        self.assertEqual(a["N"].dtype, np.float64)

    def test_closed_zero_flux_diffusion_conserves_without_wrap(self):
        spec = self.specs(diffusion=0.1)
        field = np.zeros((6, 8), dtype=np.float64)
        field[0, 0] = 1.0
        after, report = advance_fields({"N": field}, self.grid, spec, 1.0, 1)
        self.assertAlmostEqual(float(after["N"].sum()), 1.0, places=14)
        self.assertAlmostEqual(after["N"][0, 0], 0.8, places=14)
        self.assertAlmostEqual(after["N"][0, 1], 0.1, places=14)
        self.assertEqual(after["N"][-1, -1], 0.0)
        self.assertEqual(report["fields"]["N"]["boundary_in"], 0.0)
        self.assertEqual(report["fields"]["N"]["boundary_out"], 0.0)

    def test_open_source_decay_books_each_substep_and_macro(self):
        spec = self.specs(decay=0.03, source=0.02)
        initial = initialize_fields(self.grid, spec, np.random.default_rng(2))
        after, report = advance_fields(initial, self.grid, spec, 3.0, DEFAULT_SUBSTEPS)
        audit = report["fields"]["N"]
        self.assertEqual(len(audit["substep_ledger"]), DEFAULT_SUBSTEPS)
        self.assertAlmostEqual(audit["boundary_in"], 0.02 * 3.0 * 48)
        self.assertGreater(audit["boundary_out"], 0.0)
        self.assertAlmostEqual(float(after["N"].sum()), audit["totals"]["expected_after"], places=12)
        for row in audit["substep_ledger"]:
            self.assertLessEqual(row["relative_closure"], 1e-12)
            self.assertAlmostEqual(row["after"], row["before"] + row["boundary_in"] - row["boundary_out"], places=12)

    def test_decay_and_source_approach_analytic_solution(self):
        spec = self.specs(diffusion=0.0, decay=0.2, source=0.1)
        initial = {"N": np.full((6, 8), 3.0, dtype=np.float64)}
        exact = 0.5 + 2.5 * math.exp(-0.2 * 2.0)
        errors = []
        for count in (16, 32, 64):
            out, _ = advance_fields(initial, self.grid, spec, 2.0, count)
            errors.append(abs(float(out["N"][0, 0]) - exact))
        self.assertGreater(errors[0] / errors[1], 1.9)
        self.assertGreater(errors[1] / errors[2], 1.9)
        self.assertLess(errors[2] / exact, 0.002)

    def test_diffusion_cosine_refinement_matches_discrete_generator(self):
        grid = {"w": 16, "h": 8, "spacing": {"value": 1.0, "unit": "m"}}
        mode = np.cos(np.pi * (np.arange(16) + 0.5) / 16)[None, :] * np.ones((8, 1))
        initial = {"N": 2.0 + mode}
        spec = self.specs(diffusion=0.1)
        discrete_rate = 4 * 0.1 * math.sin(math.pi / 32) ** 2
        exact = 2.0 + math.exp(-discrete_rate * 5.0) * mode
        errors = []
        for count in (4, 8, 16):
            out, _ = advance_fields(initial, grid, spec, 5.0, count)
            errors.append(float(np.linalg.norm(out["N"] - exact)))
        self.assertGreater(errors[0] / errors[1], 1.9)
        self.assertGreater(errors[1] / errors[2], 1.9)

    def test_positivity_at_explicit_admissible_boundary(self):
        spec = self.specs(diffusion=0.2, decay=0.2)
        field = np.zeros((6, 8), dtype=np.float64)
        field[2, 3] = 1.0
        after, _ = advance_fields({"N": field}, self.grid, spec, 1.0, 1)
        self.assertGreaterEqual(float(after["N"].min()), 0.0)
        self.assertTrue(np.isfinite(after["N"]).all())

    def test_unsafe_step_rejected_without_clipping_or_input_change(self):
        initial = {"N": np.ones((6, 8), dtype=np.float64)}
        before = initial["N"].copy()
        with self.assertRaises(ValueError):
            advance_fields(initial, self.grid, self.specs(diffusion=1.0), 1.0, 1)
        np.testing.assert_array_equal(initial["N"], before)

    def test_inputs_readonly_and_observation_have_no_influence(self):
        spec = self.specs(decay=0.01)
        initial = initialize_fields(self.grid, spec, np.random.default_rng(5))
        original, original_spec, original_grid = initial["N"].copy(), copy.deepcopy(spec), copy.deepcopy(self.grid)
        initial["N"].setflags(write=False)
        first, _ = advance_fields(initial, self.grid, spec, 2.0, 16)
        # Arbitrary observations cannot touch the input or advance any RNG.
        for _ in range(20):
            initial["N"].copy().tolist()
            initial["N"].sum()
        second, _ = advance_fields(initial, self.grid, spec, 2.0, 16)
        np.testing.assert_array_equal(first["N"], second["N"])
        np.testing.assert_array_equal(initial["N"], original)
        self.assertEqual(spec, original_spec)
        self.assertEqual(self.grid, original_grid)
        self.assertFalse(np.shares_memory(first["N"], initial["N"]))

    def test_empty_inventory_stays_zero_and_single_cell_works(self):
        grid = {"w": 1, "h": 1, "spacing": {"value": 1.0, "unit": "m"}}
        out, report = advance_fields({"N": np.zeros((1, 1), dtype=np.float64)}, grid,
                                     self.specs(), 1.0, 16)
        self.assertEqual(out["N"][0, 0], 0.0)
        self.assertEqual(report["relative_closure"], 0.0)

    def test_invalid_units_arrays_and_parameters_are_rejected(self):
        initial = {"N": np.ones((6, 8), dtype=np.float64)}
        for bad in (-1, float("nan"), float("inf")):
            spec = self.specs(decay=bad)
            with self.assertRaises(ValueError):
                advance_fields(initial, self.grid, spec, 1.0, 16)
        for bad in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                advance_fields(initial, self.grid, self.specs(), 1.0, bad)
        grid = copy.deepcopy(self.grid)
        grid["spacing"]["unit"] = "um"
        with self.assertRaises(ValueError):
            advance_fields(initial, grid, self.specs(), 1.0, 16)
        with self.assertRaises(ValueError):
            advance_fields({"N": initial["N"].astype(np.float32)}, self.grid, self.specs(), 1.0, 16)

    def test_original_metric_keeps_mean_error_not_just_centered_error(self):
        reference = np.arange(16, dtype=np.float64).reshape(4, 4) + 100.0
        coarse = reference + 0.1
        result = _difference(coarse, reference)
        self.assertGreater(result["metric"], 0.0)
        self.assertLess(result["centered_difference_L2"], 1e-12)
        self.assertAlmostEqual(result["full_difference_L2"], result["mean_component_L2"])
        self.assertLess(abs(result["orthogonal_decomposition_residual"]), 1e-12)

    def test_zero_denominator_is_undefined_not_false_pass(self):
        result = _difference(np.ones((2, 2)), np.ones((2, 2)))
        self.assertIsNone(result["metric"])
        self.assertEqual(result["metric_status"], "UNDEFINED_ZERO_PERTURBATION")


if __name__ == "__main__":
    unittest.main()
