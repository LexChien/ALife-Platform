"""OPTIONAL artificial simulated-death TEST RULE for world2 (default OFF).

ZH：這是人工、抽象的「模擬個體死亡」測試規則，不是生物學。沒有任何 syn3A 死亡率資料，
也沒有校準；hazard_per_s 是任意測試常數。啟用必須在 life 設定中明確寫
{"enabled": true, "label": "ARTIFICIAL_TEST_RULE", "hazard_per_s": <數字>}。設定物件必須剛好是
這三個鍵：未知鍵是錯誤；只寫 {"enabled": false} 也是錯誤（缺 label／hazard_per_s）。要關閉時，
請省略 artificial_death，或傳完整三鍵物件，例如
{"enabled": false, "label": "ARTIFICIAL_TEST_RULE", "hazard_per_s": 5e-5}；這兩種情況下
world2 行為與沒有這個模組時逐位元相同。
分裂造成的親代退役（division_parent_retired）與模擬死亡（simulated_death）是不同事件、
不同帳本計數器；「biological_death」仍是 GAP_DISABLED，不由本規則填入。
EN: Abstract, artificial test rule only; not biology and not calibrated against any
strain. ``hazard_per_s`` is an arbitrary constant. The object must have exactly the
three keys ``enabled``, ``label`` and ``hazard_per_s``: unknown keys are an error, and a
bare ``{"enabled": false}`` is an error too. To disable the rule, omit the option or pass
the full three-key object, e.g.
``{"enabled": false, "label": "ARTIFICIAL_TEST_RULE", "hazard_per_s": 5e-5}``. In both
cases ``normalize`` returns ``None`` and no state, event, counter or ledger key is
added, so behaviour is identical to a world2 without this module.
Division-caused parent retirement and simulated death are separate event types and
separate ledger counters; ``biological_death`` stays GAP_DISABLED.

The rule is applied once per macrostep, at the macrostep boundary, to every
organism alive at the end of the step (after growth and divisions): each draws one
uniform number from the life RNG in sorted-ID order and dies when it is below
``1 - exp(-hazard_per_s * dt)``.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

RULE_ID = "artificial_hazard_v1"
LABEL = "ARTIFICIAL_TEST_RULE"
CLASSIFICATION = "ARTIFICIAL_TEST_RULE"
MEASUREMENT_STATUS = "ARTIFICIAL_NOT_BIOLOGY"
EVENT_TYPE = "simulated_death"
EVENT_CAUSE = "artificial_test_rule"
COUNTER_KEY = "simulated_deaths_total"
BIOMASS_KEY = "simulated_death_biomass_removed_total"
_KEYS = frozenset({"enabled", "label", "hazard_per_s"})


def normalize(raw: Any) -> dict | None:
    """Return the frozen rule dict when enabled, else ``None`` (rule OFF)."""
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) != _KEYS:
        raise ValueError(f"artificial_death must contain exactly {sorted(_KEYS)}")
    if type(raw["enabled"]) is not bool:
        raise ValueError("artificial_death.enabled must be a boolean")
    if not raw["enabled"]:
        return None
    if raw["label"] != LABEL:
        raise ValueError(f"artificial_death.label must be {LABEL!r}: this is an artificial test rule, not biology")
    hazard = raw["hazard_per_s"]
    if type(hazard) not in (int, float) or not math.isfinite(hazard) or not 0 < hazard <= 1:
        raise ValueError("artificial_death.hazard_per_s must be a finite number in (0, 1]")
    # Frozen form is the same shape as the input (idempotent under re-normalizing).
    return {"enabled": True, "label": LABEL, "hazard_per_s": float(hazard)}


def step_probability(rule: dict, dt_s: float) -> float:
    return -math.expm1(-rule["hazard_per_s"] * dt_s)


def select_deaths(rule: dict, sorted_ids: list[str], dt_s: float,
                  rng: np.random.Generator) -> frozenset:
    """Draw one uniform per ID (sorted order); no draw when the probability is 0."""
    probability = step_probability(rule, dt_s)
    if probability <= 0.0 or not sorted_ids:
        return frozenset()
    draws = rng.random(len(sorted_ids))
    return frozenset(ident for ident, draw in zip(sorted_ids, draws) if draw < probability)


def process_status_entry(rule: dict) -> dict:
    return {
        "enabled": True, "classification": CLASSIFICATION,
        "source": "artificial test rule; not a strain model; hazard_per_s is an arbitrary constant",
        "measurement_status": MEASUREMENT_STATUS,
    }


def provenance_entry(rule: dict) -> dict:
    return {
        "rule_id": RULE_ID, "label": LABEL, "classification": CLASSIFICATION,
        "hazard_per_s": rule["hazard_per_s"], "scientific_status": "UNASSESSED",
        "biological_death": "GAP_DISABLED (this rule is not biological death)",
        "applied": "once per macrostep to organisms alive at the step end",
    }
