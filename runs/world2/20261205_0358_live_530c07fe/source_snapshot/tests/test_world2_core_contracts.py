"""Scope and provenance rejection tests, not syn3A biological validation."""

import copy
import json
from pathlib import Path
import tempfile
import unittest

from world2.contracts import load_config, validate_config


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/world2/syn3a_sat_cal_v1.json"
SOURCE = ROOT / "docs/workflow/codex_app_redo_20261205/03_andreeva_param_source_gap_table.json"


class TestWorld2ConfigContracts(unittest.TestCase):
    def setUp(self):
        self.config = json.loads(CONFIG.read_text())

    def test_supplied_candidate_loads_without_becoming_scientific_pass(self):
        loaded = load_config(CONFIG)
        self.assertEqual(loaded, self.config)
        self.assertEqual(loaded["scientific_status"], "UNASSESSED")
        self.assertEqual(loaded["coupling_status"], "uncoupled_saturating")
        self.assertEqual(loaded["backend"], "numpy_cpu")
        self.assertTrue(all(value is False for value in loaded["processes"].values()))

    def test_validation_is_independent_deep_copy_and_does_not_read_future_file_defaults(self):
        before = copy.deepcopy(self.config)
        validated = validate_config(self.config)
        validated["life"]["founders"] = 1
        validated["processes"]["mutation"] = True
        self.assertEqual(self.config, before)
        # validate_config consumes only this supplied frozen snapshot; changing
        # its caller's independent object cannot rewrite the defaults or state.
        self.assertEqual(validate_config(before), before)

    def test_engineering_size_seed_cap_changes_remain_explicit(self):
        self.config["seed"] = 8
        self.config["grid"].update(w=7, h=5)
        self.config["life"]["grid"].update(w=7, h=5)
        self.config["life"].update(founders=2, population_cap=21, founder_phase_mode="zero")
        self.config["budgets"]["population_cap"] = 21
        self.assertEqual(validate_config(self.config), self.config)

    def test_gap_flags_cannot_be_enabled_or_disguised_as_numbers(self):
        for name in self.config["processes"]:
            for enabled in (True, 0, None, "false"):
                bad = copy.deepcopy(self.config)
                bad["processes"][name] = enabled
                with self.subTest(process=name, value=enabled), self.assertRaises(ValueError):
                    validate_config(bad)

    def test_unknown_biology_cannot_enter_any_configuration_section(self):
        for section, key in ((None, "nutrient_yield"), ("life", "Ks"),
                             ("processes", "old_pole"), ("grid", "cell_um"),
                             ("budgets", "death_rate")):
            bad = copy.deepcopy(self.config)
            (bad if section is None else bad[section])[key] = 0
            with self.subTest(section=section), self.assertRaises(ValueError):
                validate_config(bad)
        bad = copy.deepcopy(self.config)
        bad["fields"]["resource_reference"]["yield"] = 1
        with self.assertRaises(ValueError):
            validate_config(bad)

    def test_calibration_backend_rates_and_status_are_frozen(self):
        mutations = [
            lambda c: c["life"].update(doubling_time_s=6306),
            lambda c: c.update(dtype="float32"),
            lambda c: c.update(backend="cuda"),
            lambda c: c.update(allow_backend_fallback=True),
            lambda c: c.update(scientific_status="PASS"),
            lambda c: c.update(coupling_status="coupled"),
            lambda c: c.update(environment_substeps=32),
            lambda c: c["fields"]["resource_reference"].update(source_rate_per_s=0.1),
            lambda c: c["grid"]["spacing"].update(value=0.0000004),
            lambda c: c["grid"]["spacing"].update(unit="um"),
        ]
        for mutation in mutations:
            bad = copy.deepcopy(self.config)
            mutation(bad)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate_config(bad)

    def test_mismatched_cap_grid_and_invalid_numeric_types_fail(self):
        mutations = [
            lambda c: c["budgets"].update(population_cap=10),
            lambda c: c["life"]["grid"].update(w=32),
            lambda c: c["life"].update(founders=5000),
            lambda c: c["life"].update(population_cap=False),
            lambda c: c["grid"].update(w=1.5),
            lambda c: c.update(seed=True),
            lambda c: c.update(seed=-1),
            lambda c: c.update(tick_seconds=float("nan")),
            lambda c: c.update(enabled_processes=c["enabled_processes"] + ["infection"]),
            lambda c: c["life"].update(enabled_processes=["calibrated_growth"]),
        ]
        for mutation in mutations:
            bad = copy.deepcopy(self.config)
            mutation(bad)
            with self.assertRaises(ValueError):
                validate_config(bad)

    def _write_case(self, root, table=None, raw_config=None):
        destination = root / "configs/world2/test.json"
        destination.parent.mkdir(parents=True)
        destination.write_text(json.dumps(self.config) if raw_config is None else raw_config)
        source_path = root / self.config["parameter_gap_table"]
        source_path.parent.mkdir(parents=True)
        source_path.write_bytes(SOURCE.read_bytes() if table is None else json.dumps(table).encode())
        return destination

    def test_all_seventeen_source_boundaries_and_frozen_sha_are_enforced_at_load(self):
        for ident in ("P01", "P02", "P03", "P04", "P05", "P06", "P07", "P08", "P09", "P10",
                      "P11", "P12", "P13", "P14", "P15", "P16", "P17"):
            table = json.loads(SOURCE.read_text())
            item = next(i for i in table["items"] if i["id"] == ident)
            item["enabled"] = not item["enabled"]
            with self.subTest(item=ident), tempfile.TemporaryDirectory() as directory:
                path = self._write_case(Path(directory), table=table)
                with self.assertRaises(ValueError):
                    load_config(path)
        table = json.loads(SOURCE.read_text())
        table["items"].pop()
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                load_config(self._write_case(Path(directory), table=table))
        table = json.loads(SOURCE.read_text())
        table["note_en"] += " changed provenance bytes"
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "SHA256"):
                load_config(self._write_case(Path(directory), table=table))

    def test_missing_source_invalid_json_duplicate_key_and_nan_fail_cleanly(self):
        with self.assertRaises(ValueError):
            load_config("/definitely/missing/world2.json")
        for raw in ("{", '{"schema_version":"a", "schema_version":"b"}', '{"seed":NaN}'):
            with tempfile.TemporaryDirectory() as directory:
                path = self._write_case(Path(directory), raw_config=raw)
                with self.assertRaises(ValueError):
                    load_config(path)
        with tempfile.TemporaryDirectory() as directory:
            path = self._write_case(Path(directory))
            (Path(directory) / self.config["parameter_gap_table"]).unlink()
            with self.assertRaises(ValueError):
                load_config(path)


if __name__ == "__main__":
    unittest.main()
