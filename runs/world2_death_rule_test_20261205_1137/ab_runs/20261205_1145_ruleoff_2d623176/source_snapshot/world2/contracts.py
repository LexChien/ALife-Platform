"""Fail-closed contracts for the first, explicitly unvalidated CPU profile.

``validate_config`` validates a supplied frozen snapshot, without reading local
defaults or provenance files. ``load_config`` additionally verifies the explicit
parameter-source document at launch. Recovery must use the committed snapshot.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path

from . import artificial_death


SCHEMA_VERSION = "world2.v1"
PROFILE_ID = "syn3a_sat_cal_v1"
PARAMETER_GAP_TABLE = "docs/workflow/codex_app_redo_20261205/03_andreeva_param_source_gap_table.json"
PARAMETER_GAP_TABLE_SHA256 = "43506c827c78a5afa68d7f597d4dff72cdaaa5293f49af28728c1246b5822daa"
_PROCESSES = frozenset({
    "biological_death", "outflow", "ageing", "starvation", "MinCDE", "FtsZ",
    "phage", "immunity", "treatment", "mutation", "nutrient_growth_coupling",
})
_ENABLED = frozenset({"environment_transport", "calibrated_growth", "binary_division"})
_TOP_KEYS = frozenset({
    "schema_version", "profile_id", "seed", "tick_seconds", "environment_substeps",
    "grid", "fields", "life", "coupling_status", "scientific_status", "enabled_processes",
    "processes", "parameter_gap_table", "parameter_gap_table_sha256", "budgets",
    "projection_hz", "checkpoint_every_commits", "backend", "dtype", "allow_backend_fallback",
})


def _mapping(value, name: str, keys) -> dict:
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError(f"{name} must contain exactly {sorted(keys)}; unknown biological keys are rejected")
    return value


def _integer(value, name: str, minimum=0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return value


def _number(value, name: str, *, minimum=0.0) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or value < minimum:
        raise ValueError(f"{name} must be finite and >= {minimum}")
    return float(value)


def _equal(value, expected, name: str) -> None:
    # bool must never pass a numeric/flag comparison through Python's 1 == True.
    if isinstance(value, bool) != isinstance(expected, bool) or value != expected:
        raise ValueError(f"{name} must be {expected!r} for {PROFILE_ID}")


def _names(value, expected, name: str) -> None:
    if (not isinstance(value, list) or any(not isinstance(item, str) for item in value)
            or len(set(value)) != len(value) or set(value) != set(expected)):
        raise ValueError(f"{name} must list exactly {sorted(expected)}")


def validate_config(config: dict) -> dict:
    """Return a deep copy of the passed configuration, rejecting scope changes.

    Grid dimensions, seed, founder count, population cap and explicit founder
    phase are engineering choices, not supported-scale or biological claims.
    All rates/backend/provenance boundaries remain fixed for this profile.
    """
    _mapping(config, "config", _TOP_KEYS)
    for key, expected in {
        "schema_version": SCHEMA_VERSION, "profile_id": PROFILE_ID,
        "coupling_status": "uncoupled_saturating", "scientific_status": "UNASSESSED",
        "tick_seconds": 10, "environment_substeps": 16,
        "projection_hz": 1.0, "checkpoint_every_commits": 60,
        "backend": "numpy_cpu", "dtype": "float64", "allow_backend_fallback": False,
        "parameter_gap_table": PARAMETER_GAP_TABLE,
        "parameter_gap_table_sha256": PARAMETER_GAP_TABLE_SHA256,
    }.items():
        _equal(config[key], expected, key)
    _integer(config["seed"], "seed")
    _integer(config["environment_substeps"], "environment_substeps", 1)
    _integer(config["checkpoint_every_commits"], "checkpoint_every_commits", 1)
    _number(config["tick_seconds"], "tick_seconds")
    _number(config["projection_hz"], "projection_hz")
    _names(config["enabled_processes"], _ENABLED, "enabled_processes")
    processes = _mapping(config["processes"], "processes", _PROCESSES)
    for name, enabled in processes.items():
        if enabled is not False:
            raise ValueError(f"processes.{name} must be false; no quantitative biology or outflow enabled")

    grid = _mapping(config["grid"], "grid", {"w", "h", "spacing"})
    for key in ("w", "h"):
        _integer(grid[key], f"grid.{key}", 1)
    spacing = _mapping(grid["spacing"], "grid.spacing", {"value", "unit"})
    _equal(spacing["unit"], "m", "grid.spacing.unit")
    _equal(spacing["value"], 1.0, "grid.spacing.value")
    _number(spacing["value"], "grid.spacing.value")

    fields = _mapping(config["fields"], "fields", {"resource_reference"})
    field = _mapping(fields["resource_reference"], "fields.resource_reference", {
        "diffusivity_m2_s", "decay_rate_s_inv", "source_rate_per_s", "initial", "unit",
    })
    for key, expected in {
        "diffusivity_m2_s": 0.002, "decay_rate_s_inv": 0.00001,
        "source_rate_per_s": 0.00001, "unit": "ENG_resource_per_grid_cell",
    }.items():
        _equal(field[key], expected, f"resource_reference.{key}")
        if key != "unit":
            _number(field[key], f"resource_reference.{key}")
    initial = _mapping(field["initial"], "resource_reference.initial", {"kind", "min", "max"})
    for key, expected in {"kind": "random_uniform", "min": 0.5, "max": 1.5}.items():
        _equal(initial[key], expected, f"resource_reference.initial.{key}")
    _number(initial["min"], "resource_reference.initial.min")
    _number(initial["max"], "resource_reference.initial.max")

    life_keys = {"founders", "grid", "doubling_time_s", "founder_phase_mode", "population_cap", "enabled_processes"}
    if isinstance(config["life"], dict) and "artificial_death" in config["life"]:
        life_keys = life_keys | {"artificial_death"}  # OPT-IN artificial test rule; absent by default
    life = _mapping(config["life"], "life", life_keys)
    if "artificial_death" in life:
        artificial_death.normalize(life["artificial_death"])
    _integer(life["founders"], "life.founders")
    _integer(life["population_cap"], "life.population_cap", 1)
    if life["founders"] > life["population_cap"]:
        raise ValueError("life.founders exceeds the complete-division population budget")
    _equal(life["doubling_time_s"], 6300, "life.doubling_time_s (CAL, not validation)")
    _number(life["doubling_time_s"], "life.doubling_time_s")
    if life["founder_phase_mode"] not in ("zero", "uniform"):
        raise ValueError("life.founder_phase_mode must declare the ENG zero or uniform initial condition")
    _mapping(life["grid"], "life.grid", {"w", "h"})
    for key in ("w", "h"):
        _integer(life["grid"][key], f"life.grid.{key}", 1)
        if life["grid"][key] != grid[key]:
            raise ValueError("life layout grid must match the environmental grid dimensions")
    _names(life["enabled_processes"], {"calibrated_growth", "binary_division"}, "life.enabled_processes")

    budgets = _mapping(config["budgets"], "budgets", {
        "population_cap", "rss_limit_bytes", "disk_limit_bytes",
        "min_disk_free_bytes", "min_mem_available_bytes",
    })
    for name, value in budgets.items():
        _integer(value, f"budgets.{name}", 1)
    if budgets["population_cap"] != life["population_cap"]:
        raise ValueError("budgets.population_cap and life.population_cap disagree")
    for key, expected in {
        "rss_limit_bytes": 268435456, "disk_limit_bytes": 2147483648,
        "min_disk_free_bytes": 10737418240, "min_mem_available_bytes": 536870912,
    }.items():
        _equal(budgets[key], expected, f"budgets.{key} (unvalidated candidate budget)")
    return copy.deepcopy(config)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _json_bytes(payload: bytes, name: str):
    try:
        return json.loads(
            payload.decode("utf-8"), object_pairs_hook=_unique_object,
            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f"nonfinite JSON {value}")),
        )
    except (UnicodeError, json.JSONDecodeError, TypeError) as exc:
        raise ValueError(f"invalid UTF-8 JSON in {name}: {exc}") from exc


def _validate_gap_table(table: dict) -> None:
    if not isinstance(table, dict) or table.get("schema") != "world2.param_source_gap.v1":
        raise ValueError("invalid parameter source/GAP table schema")
    items = table.get("items")
    if not isinstance(items, list) or len(items) != 17:
        raise ValueError("parameter source/GAP table must retain all P01-P17 items")
    by_id = {}
    for item in items:
        if (not isinstance(item, dict) or not isinstance(item.get("id"), str)
                or item["id"] in by_id):
            raise ValueError("invalid or duplicate parameter source item")
        by_id[item.get("id")] = item
    if set(by_id) != {f"P{i:02d}" for i in range(1, 18)}:
        raise ValueError("parameter source/GAP table IDs differ from P01-P17")
    expected_classes = {
        "P01": "EXP", "P02": "EXP (reference only)", "P03": "CAL",
        "P07": "GAP (quantitative)", "P14": "ENG", "P15": "ENG", "P16": "ENG", "P17": "ENG/demo",
    }
    for number in range(1, 18):
        ident = f"P{number:02d}"
        item = by_id[ident]
        classification = expected_classes.get(ident, "GAP")
        if item.get("classification") != classification:
            raise ValueError(f"{ident} classification must remain {classification}")
        expected_enabled = number in (1, 3, 15, 16, 17)
        if item.get("enabled") is not expected_enabled:
            raise ValueError(f"{ident} enabled boundary changed")
        if 4 <= number <= 14 and item.get("value") is not None:
            raise ValueError(f"{ident} cannot acquire invented quantitative parameters")
    if by_id["P01"].get("value") != "JCVI-syn3A (NCBI CP016816.2)":
        raise ValueError("P01 strain boundary changed")
    if by_id["P03"].get("value") != 105 or by_id["P03"].get("unit") != "min":
        raise ValueError("P03 must remain the 105 minute CAL reference")
    if by_id["P05"].get("world2_status") != "coupling_status=uncoupled_saturating":
        raise ValueError("P05 cannot enable quantitative nutrient growth coupling")


def load_config(path) -> dict:
    """Read configs/world2/<file>, verify its declared source table, and validate.

    The source path is project-relative: the project root is two parents above
    the config directory. No credentials, user globals or later defaults are
    read. Persist this returned configuration and the verified source snapshot
    before execution; resume validates that committed snapshot directly.
    """
    try:
        config_path = Path(path).resolve(strict=True)
        if config_path.stat().st_size > 1024 * 1024:
            raise ValueError("config exceeds the 1 MiB engineering input bound")
        config = validate_config(_json_bytes(config_path.read_bytes(), str(config_path)))
        project_root = config_path.parent.parent.parent
        source_path = project_root / config["parameter_gap_table"]
        source_bytes = source_path.read_bytes()
    except (OSError, TypeError, IndexError) as exc:
        raise ValueError(f"cannot load explicit config/source files: {exc}") from exc
    table = _json_bytes(source_bytes, str(source_path))
    _validate_gap_table(table)
    if hashlib.sha256(source_bytes).hexdigest() != config["parameter_gap_table_sha256"]:
        raise ValueError("parameter source/GAP table differs from the frozen declared SHA256")
    return config
