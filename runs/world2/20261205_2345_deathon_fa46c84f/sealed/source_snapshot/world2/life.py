"""Saturating syn3A calibration with engineering identity and biomass accounts.

105 minutes is a CAL input (Breuer 2019, Fig. 14), not an independently
predicted division time. Nutrient yield, geometry, motility and GAP biology
are absent. Positions are an engineering layout in dimensionless grid cells.
"""

from __future__ import annotations

import copy
import heapq
import math
from typing import Any

import numpy as np

from . import artificial_death


MASS_UNIT = "relative_biomass"
CALIBRATION_SOURCE = "Breuer et al. 2019, eLife.36842, Figure 14"
CALIBRATION_DOUBLING_TIME_S = 6300.0
SUPPORTED_PROCESSES = frozenset({"calibrated_growth", "binary_division"})
_CONFIG_KEYS = frozenset(
    {"founders", "grid", "doubling_time_s", "founder_phase_mode",
     "population_cap", "enabled_processes", "artificial_death"}
)
_TOTAL_KEYS = (
    "founders_total", "daughter_births_total", "divisions_total",
    "division_parent_retired_total", "biological_deaths_total", "outflow_total",
)
_GAP_PROCESSES = (
    "nutrient_to_biomass", "maintenance", "min_system", "ftsZ_sepF_dynamics",
    "biological_death", "starvation_death", "aging", "old_pole", "infection",
    "immunity", "treatment", "mutation", "motility",
)


class BudgetExceeded(RuntimeError):
    """A macrostep cannot fit; discard it and keep the previous committed head.

    Neither input state nor the caller's RNG is changed by ``advance_life``.
    This exception carries a stop receipt, never a partially divided state.
    """

    status = "STOPPED"
    reason = "population_cap"

    def __init__(self, *, population_cap: int, attempted_alive: int,
                 parent_id: str | None = None, offset_s: float = 0.0) -> None:
        self.report = {
            "status": self.status,
            "reason": self.reason,
            "population_cap": population_cap,
            "attempted_alive": attempted_alive,
            "parent_id": parent_id,
            "offset_s": offset_s,
            "rollback_required": True,
        }
        super().__init__(
            f"population_cap={population_cap}: complete division would require "
            f"alive={attempted_alive}; rollback the uncommitted macrostep"
        )


def _integer(value: Any, label: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{label} must be an integer")
    result = int(value)
    if result < minimum:
        raise ValueError(f"{label} must be >= {minimum}")
    return result


def _finite(value: Any, label: str, *, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
        raise ValueError(f"{label} must be a finite real number")
    result = float(value)
    if not math.isfinite(result) or (result <= 0 if positive else result < 0):
        raise ValueError(f"{label} must be finite and {'positive' if positive else 'nonnegative'}")
    return result


def _config(config: dict) -> dict:
    if not isinstance(config, dict):
        raise ValueError("life config must be a dict")
    unknown = set(config) - _CONFIG_KEYS
    if unknown:
        raise ValueError(f"unsupported/GAP life config keys: {sorted(unknown)}")
    grid = config.get("grid", {"w": 64, "h": 64})
    if not isinstance(grid, dict) or set(grid) != {"w", "h"}:
        raise ValueError("grid must contain only w and h; physical geometry is GAP")
    width = _integer(grid["w"], "grid.w", 1)
    height = _integer(grid["h"], "grid.h", 1)
    founders = _integer(config.get("founders", 16), "founders")
    cap = _integer(config.get("population_cap", 4096), "population_cap", 1)
    doubling = _finite(config.get("doubling_time_s", CALIBRATION_DOUBLING_TIME_S),
                       "doubling_time_s", positive=True)
    if doubling != CALIBRATION_DOUBLING_TIME_S:
        raise ValueError("this syn3A CAL profile supports only the declared 6300 s calibration")
    phase = config.get("founder_phase_mode", "zero")
    if phase not in ("zero", "uniform"):
        raise ValueError("founder_phase_mode must be zero or uniform (ENG initial condition)")
    processes = config.get("enabled_processes", ["calibrated_growth", "binary_division"])
    if not isinstance(processes, (list, tuple)) or any(not isinstance(p, str) for p in processes):
        raise ValueError("enabled_processes must be a list of supported process names")
    if len(set(processes)) != len(processes) or set(processes) - SUPPORTED_PROCESSES:
        raise ValueError("unsupported/GAP or duplicate process in enabled_processes")
    rule = artificial_death.normalize(config.get("artificial_death"))
    if founders > cap:
        raise BudgetExceeded(population_cap=cap, attempted_alive=founders)
    result = {
        "founders": founders, "grid": {"w": width, "h": height},
        "doubling_time_s": doubling, "founder_phase_mode": phase,
        "population_cap": cap, "enabled_processes": sorted(processes),
    }
    if rule is not None:  # OPT-IN artificial test rule; absent key == original behaviour
        result["artificial_death"] = rule
    return result


def _total_keys(cfg: dict) -> tuple:
    if "artificial_death" in cfg:
        return _TOTAL_KEYS + (artificial_death.COUNTER_KEY,)
    return _TOTAL_KEYS


def process_status(config: dict) -> dict:
    """Return explicit provenance; disabled mortality is not a measured zero."""
    cfg = _config(config)
    enabled = set(cfg["enabled_processes"])
    statuses = {
        "calibrated_growth": {
            "enabled": "calibrated_growth" in enabled, "classification": "CAL",
            "source": CALIBRATION_SOURCE, "measurement_status": "CALIBRATED_NOT_VALIDATED",
        },
        "binary_division": {
            "enabled": "binary_division" in enabled, "classification": "ENG",
            "source": "world2.v1 engineering identity/mass partition rule; no molecular mechanism",
            "measurement_status": "ENGINEERING_RULE_NOT_BIOLOGICAL_VALIDATION",
        },
        "founder_phase": {
            "enabled": True, "classification": "ENG",
            "source": f"founder_phase_mode={cfg['founder_phase_mode']}; initial condition",
            "measurement_status": "NOT_EXPERIMENTALLY_MEASURED",
        },
        "layout": {
            "enabled": True, "classification": "ENG",
            "source": "fixed grid layout; daughter offsets are display placement only",
            "measurement_status": "NOT_MOTILITY_OR_PHYSICAL_GEOMETRY",
        },
        "outflow": {
            "enabled": False, "classification": "ENG",
            "source": "P14; contract02 C4", "measurement_status": "ENG_DISABLED",
        },
    }
    if "artificial_death" in cfg:
        statuses["artificial_simulated_death"] = artificial_death.process_status_entry(cfg["artificial_death"])
    for name in _GAP_PROCESSES:
        statuses[name] = {
            "enabled": False, "classification": "GAP",
            "source": "no quantitative syn3A model enabled in this profile",
            "measurement_status": "GAP_DISABLED",
        }
    return statuses


def _identifier(number: int) -> str:
    return f"org-{number:012d}"


def _id_number(value: Any, label: str) -> int:
    if not isinstance(value, str) or not value.startswith("org-"):
        raise ValueError(f"invalid {label}")
    try:
        number = int(value[4:])
    except ValueError as exc:
        raise ValueError(f"invalid {label}") from exc
    if number < 1 or value != _identifier(number):
        raise ValueError(f"noncanonical {label}")
    return number


def _counts(organisms: list[dict], totals: dict) -> dict:
    growing = sum(org["growth_state"] == "growing" for org in organisms)
    return dict(totals, alive=len(organisms), growing=growing,
                arrested=len(organisms) - growing)


def _provenance(cfg: dict) -> dict:
    result = _base_provenance(cfg)
    if "artificial_death" in cfg:
        result["artificial_death"] = artificial_death.provenance_entry(cfg["artificial_death"])
    return result


def _base_provenance(cfg: dict) -> dict:
    return {
        "profile_id": "syn3a_sat_cal_v1",
        "model_scope": "JCVI-syn3A saturated growth CAL with engineering binary division",
        "coupling_status": "uncoupled_saturating",
        "geometry": "not_mechanistic",
        "coordinate_system": {"classification": "ENG", "unit": "grid_cell",
                              "meaning": "layout_only_not_measured_motility"},
        "mass_unit": MASS_UNIT, "scientific_status": "UNASSESSED",
        "calibration": {"classification": "CAL", "source": CALIBRATION_SOURCE,
                        "doubling_time_s": cfg["doubling_time_s"],
                        "independent_prediction": False,
                        "reference_observable": "population DNA fluorescence exponential fit",
                        "model_observable": "relative biomass and engineering division events"},
        "external_growth_input": {
            "classification": "CAL", "boundary": "open_saturating_culture",
            "unit": MASS_UNIT, "nutrient_yield_measured": False,
        },
        "founder_phase_mode": cfg["founder_phase_mode"],
        "founder_phase_classification": "ENG",
    }


def initialize_organisms(config: dict, rng: np.random.Generator) -> dict:
    """Create deterministic IDs and explicitly ENGINEERING founder phases.

    Zero phases are newborns. Uniform phases are an ENG initial condition, not
    a measured asynchronous population distribution. This function emits no
    events; the transaction owner records founders at its initial commit.
    """
    cfg = _config(config)
    if not isinstance(rng, np.random.Generator):
        raise ValueError("rng must be a numpy Generator")
    n = cfg["founders"]
    phases = rng.random(n) if cfg["founder_phase_mode"] == "uniform" else np.zeros(n)
    columns = max(1, math.ceil(math.sqrt(n * cfg["grid"]["w"] / cfg["grid"]["h"])))
    rows = max(1, math.ceil(n / columns))
    growing = "calibrated_growth" in cfg["enabled_processes"]
    organisms = []
    for index, phase in enumerate(phases):
        ident = _identifier(index + 1)
        organisms.append({
            "id": ident,
            "x": ((index % columns) + 0.5) * cfg["grid"]["w"] / columns,
            "y": ((index // columns) + 0.5) * cfg["grid"]["h"] / rows,
            "mass": math.exp(math.log(2.0) * float(phase)), "mass_unit": MASS_UNIT,
            "birth_mass": 1.0, "age_s": float(phase) * cfg["doubling_time_s"],
            "lineage_id": ident, "parent_id": None, "gen": 0,
            "growth_state": "growing" if growing else "arrested",
        })
    counters = dict.fromkeys(_total_keys(cfg), 0)
    counters["founders_total"] = n
    total_mass = math.fsum(org["mass"] for org in organisms)
    counts = _counts(organisms, counters)
    ledger = {"initial_biomass": total_mass,
              "external_biomass_input_total": 0.0, "mass_unit": MASS_UNIT}
    if "artificial_death" in cfg:
        ledger[artificial_death.BIOMASS_KEY] = 0.0
    return {
        "organisms": organisms, "counters": counts, "counts": copy.deepcopy(counts),
        "next_id": n + 1, "life_config": cfg,
        "provenance": _provenance(cfg), "process_status": process_status(cfg),
        "biomass_ledger": ledger,
    }


def _validated_state(state: dict, cfg: dict) -> tuple[list[dict], dict, int]:
    if not isinstance(state, dict) or state.get("life_config") != cfg:
        raise ValueError("life state must use the same frozen life_config")
    organisms = state.get("organisms")
    counters = state.get("counters")
    if not isinstance(organisms, list) or not isinstance(counters, dict):
        raise ValueError("life state requires organisms and counters")
    totals = {key: _integer(counters.get(key), key) for key in _total_keys(cfg)}
    if totals["founders_total"] != cfg["founders"]:
        raise ValueError("founder total differs from frozen initialization")
    if (totals["biological_deaths_total"] or totals["outflow_total"] or
            totals["division_parent_retired_total"] != totals["divisions_total"] or
            totals["daughter_births_total"] != 2 * totals["divisions_total"]):
        raise ValueError("invalid counts or GAP death/outflow in life state")
    expected_alive = (totals["founders_total"] + totals["daughter_births_total"] -
                      totals["division_parent_retired_total"] -
                      totals.get(artificial_death.COUNTER_KEY, 0))
    if len(organisms) != expected_alive or len(organisms) > cfg["population_cap"]:
        raise ValueError("alive count identity or population budget violated")
    next_id = _integer(state.get("next_id"), "next_id", 1)
    if next_id != totals["founders_total"] + totals["daughter_births_total"] + 1:
        raise ValueError("ID allocator does not match cumulative births")
    seen = set()
    required = {"id", "x", "y", "mass", "mass_unit", "birth_mass", "age_s",
                "lineage_id", "parent_id", "gen", "growth_state"}
    for org in organisms:
        if not isinstance(org, dict) or set(org) != required:
            raise ValueError("organism has missing or unsupported/GAP fields")
        ident = _id_number(org["id"], "id")
        if ident >= next_id or ident in seen:
            raise ValueError("duplicate or unallocated individual ID")
        seen.add(ident)
        lineage = _id_number(org["lineage_id"], "lineage_id")
        generation = _integer(org["gen"], "gen")
        if not 1 <= lineage <= totals["founders_total"]:
            raise ValueError("lineage_id is not a founder ID")
        if generation == 0:
            if org["parent_id"] is not None or lineage != ident:
                raise ValueError("invalid founder ancestry")
        elif org["parent_id"] is None or _id_number(org["parent_id"], "parent_id") >= ident:
            raise ValueError("invalid daughter ancestry")
        for key in ("mass", "birth_mass"):
            _finite(org[key], key, positive=True)
        _finite(org["age_s"], "age_s")
        x, y = _finite(org["x"], "x"), _finite(org["y"], "y")
        if not x < cfg["grid"]["w"] or not y < cfg["grid"]["h"]:
            raise ValueError("layout coordinates outside grid")
        if org["mass_unit"] != MASS_UNIT or org["growth_state"] not in ("growing", "arrested"):
            raise ValueError("unsupported mass unit or growth state")
    if any(counters.get(key) != value for key, value in _counts(organisms, totals).items()):
        raise ValueError("stored counts disagree with living roster")
    if state.get("counts") != counters:
        raise ValueError("counts projection disagrees with authoritative counters")
    if state.get("process_status") != process_status(cfg) or state.get("provenance") != _provenance(cfg):
        raise ValueError("life provenance/process status differs from the frozen profile")
    ledger = state.get("biomass_ledger", {})
    if ledger.get("mass_unit") != MASS_UNIT:
        raise ValueError("invalid biomass ledger unit")
    initial = _finite(ledger.get("initial_biomass"), "initial_biomass")
    external = _finite(ledger.get("external_biomass_input_total"), "external_biomass_input_total")
    current = math.fsum(org["mass"] for org in organisms)
    terms = [initial, external]
    if (artificial_death.BIOMASS_KEY in ledger) != ("artificial_death" in cfg):
        raise ValueError("simulated-death biomass ledger key must match the artificial_death setting")
    if "artificial_death" in cfg:
        terms.append(-_finite(ledger[artificial_death.BIOMASS_KEY], artificial_death.BIOMASS_KEY))
    if abs(current - math.fsum(terms)) > 1e-9 * max(current, initial, 1.0):
        raise ValueError("input biomass ledger does not close")
    return organisms, totals, next_id


def _event(kind: str, org: dict, cause: str, payload: dict) -> dict:
    return {"type": kind, "id": org["id"], "parent_id": org["parent_id"],
            "lineage_id": org["lineage_id"], "cause": cause, "payload": payload}


def advance_life(state: dict, dt_s: float, config: dict,
                 rng: np.random.Generator) -> tuple[dict, list[dict], dict]:
    """Propose a complete macrostep without mutating state.

    With the artificial test rule OFF (option omitted or disabled) this draws no
    RNG at all. With the rule ON, ``artificial_death.select_deaths`` draws one
    uniform per organism alive at the step end from ``rng`` (sorted-ID order;
    no draw when no organism is alive).

    Exact exponential segments end at division events; remaining time grows
    daughters, including multiple generations in a long macrostep. Parent
    retirement is never biological death. The transaction owner adds the
    global event/commit sequences and absolute times from payload.offset_s.
    """
    cfg = _config(config)
    dt = _finite(dt_s, "dt_s")
    if not isinstance(rng, np.random.Generator):
        raise ValueError("rng must be a numpy Generator")
    original, totals, next_id = _validated_state(state, cfg)
    result = copy.deepcopy(state)
    growing = "calibrated_growth" in cfg["enabled_processes"]
    dividing = "binary_division" in cfg["enabled_processes"]
    mu = math.log(2.0) / cfg["doubling_time_s"]
    living = {org["id"]: (copy.deepcopy(org), 0.0) for org in original}
    pending: list[tuple[float, str]] = []
    events: list[dict] = []
    growth_inputs: list[float] = []
    before = math.fsum(org["mass"] for org in original)

    def schedule(org: dict, start: float) -> None:
        if not (growing and dividing) or dt == 0:
            return
        threshold = 2.0 * org["birth_mass"]
        wait = 0.0 if org["mass"] >= threshold else math.log(threshold / org["mass"]) / mu
        if wait <= dt - start:
            heapq.heappush(pending, (start + wait, org["id"]))

    for org, start in living.values():
        schedule(org, start)

    while pending:
        event_time, ident = heapq.heappop(pending)
        parent, start = living[ident]
        if len(living) + 1 > cfg["population_cap"]:
            raise BudgetExceeded(population_cap=cfg["population_cap"],
                                 attempted_alive=len(living) + 1,
                                 parent_id=ident, offset_s=event_time)
        # The event boundary is defined by a mass crossing, not a clock gate.
        parent_mass = max(parent["mass"], 2.0 * parent["birth_mass"])
        growth_inputs.append(parent_mass - parent["mass"])
        division_age = parent["age_s"] + event_time - start
        left_mass = parent_mass / 2.0
        masses = (left_mass, parent_mass - left_mass)
        daughters = []
        for side, mass in enumerate(masses):
            child_id = _identifier(next_id)
            next_id += 1
            # Bounded grid-cell offsets are visual placement, never motility.
            direction = -1.0 if side == 0 else 1.0
            x = min(max(parent["x"] + direction * 0.125, 0.0),
                    math.nextafter(float(cfg["grid"]["w"]), 0.0))
            daughters.append({
                "id": child_id, "x": x, "y": parent["y"],
                "mass": mass, "mass_unit": MASS_UNIT, "birth_mass": mass,
                "age_s": 0.0, "lineage_id": parent["lineage_id"],
                "parent_id": ident, "gen": parent["gen"] + 1,
                "growth_state": "growing",
            })
        events.append(_event("division", parent, "engineering_binary_partition", {
            "offset_s": event_time, "division_age_s": division_age,
            "parent_mass": parent_mass, "mass_unit": MASS_UNIT,
            "daughter_ids": [child["id"] for child in daughters],
            "daughter_masses": list(masses), "partition_residual": parent_mass - math.fsum(masses),
            "classification": "ENG", "geometry": "not_mechanistic",
        }))
        events.append(_event("division_parent_retired", parent, "retired_by_division", {
            "offset_s": event_time, "biological_death": False,
        }))
        del living[ident]
        for child in daughters:
            living[child["id"]] = (child, event_time)
            events.append(_event("daughter_birth", child, "binary_division", {
                "offset_s": event_time, "birth_mass": child["birth_mass"],
                "mass_unit": MASS_UNIT, "layout_classification": "ENG",
            }))
            schedule(child, event_time)
        totals["divisions_total"] += 1
        totals["division_parent_retired_total"] += 1
        totals["daughter_births_total"] += 2

    organisms = []
    for ident in sorted(living):
        org, start = living[ident]
        elapsed = dt - start
        if growing:
            try:
                increment = org["mass"] * math.expm1(mu * elapsed)
            except OverflowError as exc:
                raise ArithmeticError("nonfinite CAL growth; macrostep must not commit") from exc
            if not math.isfinite(increment) or not math.isfinite(org["mass"] + increment):
                raise ArithmeticError("nonfinite CAL growth; macrostep must not commit")
            org["mass"] += increment
            growth_inputs.append(increment)
        org["age_s"] += elapsed
        org["growth_state"] = "growing" if growing else "arrested"
        organisms.append(org)
    removed_mass = 0.0
    if "artificial_death" in cfg:
        # OPT-IN artificial test rule, applied at the macrostep boundary; never
        # reached (and no RNG draw) when the rule is OFF.
        doomed = artificial_death.select_deaths(
            cfg["artificial_death"], [org["id"] for org in organisms], dt, rng)
        survivors, removed = [], []
        for org in organisms:
            if org["id"] not in doomed:
                survivors.append(org)
                continue
            removed.append(org["mass"])
            events.append(_event(artificial_death.EVENT_TYPE, org, artificial_death.EVENT_CAUSE, {
                "offset_s": dt, "biological_death": False, "artificial_test_rule": True,
                "classification": artificial_death.CLASSIFICATION,
                "rule_id": artificial_death.RULE_ID,
                "hazard_per_s": cfg["artificial_death"]["hazard_per_s"],
                "age_s": org["age_s"], "mass": org["mass"], "mass_unit": MASS_UNIT,
            }))
            totals[artificial_death.COUNTER_KEY] += 1
        organisms = survivors
        removed_mass = math.fsum(removed)
    after = math.fsum(org["mass"] for org in organisms)
    external_input = math.fsum(growth_inputs)
    terms = (before, external_input) if "artificial_death" not in cfg else (before, external_input, -removed_mass)
    residual = after - math.fsum(terms)
    relative_residual = abs(residual) / max(before, after, 1.0)
    if relative_residual > 1e-9:
        raise ArithmeticError("relative biomass ledger failed; macrostep must not commit")
    counts = _counts(organisms, totals)
    result.update(organisms=organisms, counters=counts, counts=copy.deepcopy(counts), next_id=next_id)
    result["biomass_ledger"]["external_biomass_input_total"] = math.fsum((
        state["biomass_ledger"]["external_biomass_input_total"], external_input))
    if "artificial_death" in cfg:
        result["biomass_ledger"][artificial_death.BIOMASS_KEY] = math.fsum((
            state["biomass_ledger"][artificial_death.BIOMASS_KEY], removed_mass))
    report = {
        "status": "OK", "scientific_status": "UNASSESSED",
        "coupling_status": "uncoupled_saturating", "geometry": "not_mechanistic",
        "counts": copy.deepcopy(result["counters"]),
        "process_status": copy.deepcopy(result["process_status"]),
        "mass_unit": MASS_UNIT, "biomass_before": before, "biomass_after": after,
        "external_biomass_input_delta": external_input,
        "external_biomass_input_classification": "CAL",
        "external_biomass_input_boundary": "open_saturating_culture",
        "nutrient_yield_measured": False,
        "biomass_residual": residual, "biomass_relative_residual": relative_residual,
        "divisions_delta": totals["divisions_total"] - state["counters"]["divisions_total"],
        "daughter_births_delta": totals["daughter_births_total"] - state["counters"]["daughter_births_total"],
        "division_parent_retired_delta": totals["division_parent_retired_total"] - state["counters"]["division_parent_retired_total"],
        "biological_deaths_delta": 0, "outflow_delta": 0,
    }
    if "artificial_death" in cfg:
        report["simulated_deaths_delta"] = (totals[artificial_death.COUNTER_KEY] -
                                            state["counters"][artificial_death.COUNTER_KEY])
    return result, events, report
