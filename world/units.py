"""Units with explicit SI dimensions (Plan 49 §5).

Internal base: s, m, kg, mol, J, K. A quantity is accepted only if its unit is
registered and has the dimension the field declares. Celsius is deliberately
not registered (it cannot be put into absolute-temperature equations).
"""
from __future__ import annotations

from typing import Dict, Tuple

# dims = (s, m, kg, mol, K)
Dims = Tuple[int, int, int, int, int]

UNITS: Dict[str, Tuple[Dims, float]] = {
    "1": ((0, 0, 0, 0, 0), 1.0),
    "s": ((1, 0, 0, 0, 0), 1.0),
    "day": ((1, 0, 0, 0, 0), 86400.0),
    "m": ((0, 1, 0, 0, 0), 1.0),
    "m2": ((0, 2, 0, 0, 0), 1.0),
    "kg": ((0, 0, 1, 0, 0), 1.0),
    "mol": ((0, 0, 0, 1, 0), 1.0),
    "mmol": ((0, 0, 0, 1, 0), 1e-3),
    "K": ((0, 0, 0, 0, 1), 1.0),
    "J": ((-2, 2, 1, 0, 0), 1.0),
    "mol/s": ((-1, 0, 0, 1, 0), 1.0),
    "mol/day": ((-1, 0, 0, 1, 0), 1.0 / 86400.0),
    "1/s": ((-1, 0, 0, 0, 0), 1.0),
    "m2/s": ((-1, 2, 0, 0, 0), 1.0),
}


class UnitError(ValueError):
    pass


def dims(unit: str) -> Dims:
    if unit not in UNITS:
        raise UnitError(f"unregistered unit: {unit!r}")
    return UNITS[unit][0]


def to_si(value: float, unit: str, expected_unit: str) -> float:
    """Convert value[unit] into the SI unit of expected_unit; reject on dimension mismatch."""
    if dims(unit) != dims(expected_unit):
        raise UnitError(f"dimension mismatch: {unit!r} vs expected {expected_unit!r}")
    return float(value) * UNITS[unit][1] / UNITS[expected_unit][1]
