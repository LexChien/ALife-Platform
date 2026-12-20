"""Engineering invariants only; no 105-minute scientific PASS gate."""

import copy
import math
import unittest

import numpy as np

from world2.life import BudgetExceeded, advance_life, initialize_organisms


def config(**overrides):
    result = {
        "founders": 3, "grid": {"w": 8, "h": 8}, "doubling_time_s": 6300,
        "founder_phase_mode": "zero", "population_cap": 128,
        "enabled_processes": ["calibrated_growth", "binary_division"],
    }
    result.update(overrides)
    return result


class TestWorld2LifeEngineering(unittest.TestCase):
    def test_founders_are_not_daughter_births_and_all_metadata_discloses_scope(self):
        state = initialize_organisms(config(), np.random.default_rng(9))
        self.assertEqual(state["counters"]["founders_total"], 3)
        self.assertEqual(state["counters"]["daughter_births_total"], 0)
        self.assertEqual(state["counters"]["alive"], 3)
        self.assertEqual(state["next_id"], 4)
        for org in state["organisms"]:
            self.assertIsNone(org["parent_id"])
            self.assertEqual(org["id"], org["lineage_id"])
            self.assertEqual(org["mass_unit"], "relative_biomass")
            self.assertEqual(org["age_s"], 0)
            self.assertNotIn("diameter_nm", org)
        provenance = state["provenance"]
        self.assertEqual(provenance["geometry"], "not_mechanistic")
        self.assertEqual(provenance["coupling_status"], "uncoupled_saturating")
        self.assertEqual(provenance["scientific_status"], "UNASSESSED")
        self.assertFalse(provenance["calibration"]["independent_prediction"])
        self.assertEqual(state["process_status"]["biological_death"]["measurement_status"],
                         "GAP_DISABLED")
        self.assertEqual(state["process_status"]["outflow"], {
            "enabled": False, "classification": "ENG", "source": "P14; contract02 C4",
            "measurement_status": "ENG_DISABLED",
        })
        self.assertEqual(state["counts"], state["counters"])

    def test_open_boundary_mass_ledger_and_division_conserve_without_input_mutation(self):
        cfg = config(founders=1)
        rng = np.random.default_rng(21)
        state = initialize_organisms(cfg, rng)
        before = copy.deepcopy(state)
        rng_before = copy.deepcopy(rng.bit_generator.state)
        # This verifies the engineering mass/identity operation, not a fit gate.
        after, events, report = advance_life(state, 7000, cfg, rng)
        self.assertEqual(state, before)
        self.assertEqual(rng.bit_generator.state, rng_before)
        self.assertEqual(after["counters"]["alive"], 2)
        self.assertEqual(after["counters"]["divisions_total"], 1)
        self.assertEqual(after["counters"]["daughter_births_total"], 2)
        self.assertEqual(after["counters"]["division_parent_retired_total"], 1)
        self.assertEqual(after["counters"]["biological_deaths_total"], 0)
        self.assertEqual(after["counters"]["outflow_total"], 0)
        division = next(event for event in events if event["type"] == "division")
        self.assertEqual(division["payload"]["partition_residual"], 0)
        self.assertEqual(sum(division["payload"]["daughter_masses"]),
                         division["payload"]["parent_mass"])
        self.assertLessEqual(report["biomass_relative_residual"], 1e-9)
        self.assertAlmostEqual(report["biomass_after"],
                               report["biomass_before"] + report["external_biomass_input_delta"])
        self.assertGreater(report["external_biomass_input_delta"], 0)
        self.assertFalse(report["nutrient_yield_measured"])
        self.assertEqual(report["scientific_status"], "UNASSESSED")

    def test_long_macrostep_covers_descendants_with_unique_ids_and_chronological_events(self):
        cfg = config(founders=2)
        state = initialize_organisms(cfg, np.random.default_rng(1))
        state, events, report = advance_life(state, 13200, cfg, np.random.default_rng(2))
        self.assertEqual(len(state["organisms"]), 8)
        self.assertEqual(report["divisions_delta"], 6)
        self.assertEqual(state["next_id"], 15)
        born_ids = [event["id"] for event in events if event["type"] == "daughter_birth"]
        self.assertEqual(len(born_ids), len(set(born_ids)))
        self.assertFalse(set(born_ids) & {"org-000000000001", "org-000000000002"})
        self.assertEqual([event["payload"]["offset_s"] for event in events],
                         sorted(event["payload"]["offset_s"] for event in events))
        retired = set()
        for event in events:
            self.assertTrue({"type", "id", "parent_id", "lineage_id", "cause", "payload"} <= set(event))
            self.assertNotIn(event["id"], retired)
            if event["type"] == "division_parent_retired":
                retired.add(event["id"])
            self.assertNotIn("event_seq", event)
            self.assertNotIn("commit_seq", event)
        self.assertTrue(all(org["gen"] == 2 for org in state["organisms"]))
        self.assertTrue(all(org["parent_id"] in retired for org in state["organisms"]))
        self.assertTrue(all(org["id"] not in retired for org in state["organisms"]))

    def test_cap_failure_rolls_back_even_after_locally_staged_successful_division(self):
        cfg = config(founders=2, population_cap=3)
        rng = np.random.default_rng(11)
        state = initialize_organisms(cfg, rng)
        before, rng_before = copy.deepcopy(state), copy.deepcopy(rng.bit_generator.state)
        with self.assertRaises(BudgetExceeded) as caught:
            advance_life(state, 7000, cfg, rng)
        self.assertEqual(caught.exception.status, "STOPPED")
        self.assertEqual(caught.exception.reason, "population_cap")
        self.assertEqual(caught.exception.report["attempted_alive"], 4)
        self.assertTrue(caught.exception.report["rollback_required"])
        self.assertEqual(state, before)
        self.assertEqual(rng.bit_generator.state, rng_before)

    def test_exact_cap_accepts_whole_division_and_no_half_parent_retirement(self):
        cfg = config(founders=1, population_cap=2)
        state = initialize_organisms(cfg, np.random.default_rng(0))
        state, events, _ = advance_life(state, 7000, cfg, np.random.default_rng(0))
        self.assertEqual(state["counters"]["alive"], 2)
        self.assertEqual(len([e for e in events if e["type"] == "daughter_birth"]), 2)
        self.assertEqual(len([e for e in events if e["type"] == "division_parent_retired"]), 1)

    def test_uniform_phase_reproducibility_and_rng_restore(self):
        cfg = config(founder_phase_mode="uniform", founders=12)
        rng = np.random.default_rng(591)
        saved_rng = copy.deepcopy(rng.bit_generator.state)
        one = initialize_organisms(cfg, rng)
        restored_rng = np.random.default_rng()
        restored_rng.bit_generator.state = saved_rng
        two = initialize_organisms(cfg, restored_rng)
        other = initialize_organisms(cfg, np.random.default_rng(592))
        self.assertEqual(one, two)
        self.assertNotEqual(one["organisms"], other["organisms"])
        self.assertEqual(one["provenance"]["founder_phase_classification"], "ENG")
        self.assertEqual(one["provenance"]["founder_phase_mode"], "uniform")
        for _ in range(4):
            one, e1, r1 = advance_life(one, 1300, cfg, rng)
            two, e2, r2 = advance_life(two, 1300, cfg, restored_rng)
            self.assertEqual(one, two)
            self.assertEqual(e1, e2)
            self.assertEqual(r1, r2)

    def test_layout_is_in_bounds_and_fixed_without_division(self):
        cfg = config(grid={"w": 1, "h": 1}, founders=7)
        state = initialize_organisms(cfg, np.random.default_rng(0))
        before_layout = [(org["x"], org["y"]) for org in state["organisms"]]
        state, _, _ = advance_life(state, 100, cfg, np.random.default_rng(0))
        self.assertEqual(before_layout, [(org["x"], org["y"]) for org in state["organisms"]])
        state, _, _ = advance_life(state, 13000, cfg, np.random.default_rng(0))
        for org in state["organisms"]:
            self.assertTrue(0 <= org["x"] < 1 and 0 <= org["y"] < 1)

    def test_disabled_growth_is_arrest_not_death_or_claimed_starvation_physiology(self):
        cfg = config(enabled_processes=[])
        state = initialize_organisms(cfg, np.random.default_rng(0))
        before_mass = [org["mass"] for org in state["organisms"]]
        state, events, report = advance_life(state, 9000, cfg, np.random.default_rng(0))
        self.assertEqual(events, [])
        self.assertEqual(before_mass, [org["mass"] for org in state["organisms"]])
        self.assertEqual(state["counters"]["arrested"], 3)
        self.assertEqual(state["counters"]["growing"], 0)
        self.assertEqual(report["external_biomass_input_delta"], 0)
        self.assertEqual(report["process_status"]["starvation_death"]["measurement_status"], "GAP_DISABLED")

    def test_gap_keys_and_enabled_processes_are_rejected_including_hidden_geometry(self):
        for key in ("Ks", "yield", "maintenance_rate", "infection_rate", "old_pole",
                    "death_rate", "mutation_rate", "outflow", "diameter_nm", "MinD"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                initialize_organisms(config(**{key: 0.0}), np.random.default_rng(0))
        for process in ("infection", "biological_death", "old_pole", "min_system", "mutation", "outflow"):
            with self.subTest(process=process), self.assertRaises(ValueError):
                initialize_organisms(config(enabled_processes=[process]), np.random.default_rng(0))
        with self.assertRaises(ValueError):
            initialize_organisms(config(grid={"w": 4, "h": 4, "cell_um": 0.4}), np.random.default_rng(0))

    def test_corrupted_state_ids_ledger_gap_and_frozen_config_fail_closed(self):
        cfg = config()
        pristine = initialize_organisms(cfg, np.random.default_rng(0))
        corruptions = [
            lambda s: s["organisms"][1].update(id=s["organisms"][0]["id"]),
            lambda s: s.update(next_id=1),
            lambda s: s["counters"].update(biological_deaths_total=1),
            lambda s: s["organisms"][0].update(mass=3.0),
            lambda s: s["organisms"][0].update(old_pole=True),
        ]
        for corruption in corruptions:
            candidate = copy.deepcopy(pristine)
            corruption(candidate)
            with self.assertRaises(ValueError):
                advance_life(candidate, 1, cfg, np.random.default_rng(0))
        with self.assertRaises(ValueError):
            advance_life(pristine, 1, config(population_cap=64), np.random.default_rng(0))

    def test_invalid_intervals_and_initial_overcap_leave_rng_untouched(self):
        cfg = config()
        rng = np.random.default_rng(77)
        state = initialize_organisms(cfg, rng)
        saved = copy.deepcopy(rng.bit_generator.state)
        for dt in (-1, math.inf, math.nan, True):
            with self.subTest(dt=dt), self.assertRaises(ValueError):
                advance_life(state, dt, cfg, rng)
        with self.assertRaises(BudgetExceeded):
            initialize_organisms(config(founders=4, population_cap=3, founder_phase_mode="uniform"), rng)
        self.assertEqual(rng.bit_generator.state, saved)

    def test_zero_step_does_not_allocate_events_or_mass(self):
        cfg = config()
        state = initialize_organisms(cfg, np.random.default_rng(0))
        proposed, events, report = advance_life(state, 0, cfg, np.random.default_rng(0))
        self.assertEqual(proposed, state)
        self.assertIsNot(proposed, state)
        self.assertEqual(events, [])
        self.assertEqual(report["divisions_delta"], 0)
        self.assertEqual(report["external_biomass_input_delta"], 0)


if __name__ == "__main__":
    unittest.main()
