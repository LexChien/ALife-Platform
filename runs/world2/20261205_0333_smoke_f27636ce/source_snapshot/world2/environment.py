"""FP64, zero-flux environmental transport; no biological growth coupling.

Arrays use [y, x] / (grid.h, grid.w). Field values are amounts per grid cell,
in the specification's unit. ``source_rate_per_s`` has that unit per cell per
second. Diffusion conserves each field; source and decay are explicit external
accounts. The caller owns the macro clock, pulses and commands: this module
never samples events or changes their frequency while subcycling.

Frozen first candidate: paired-face forward Euler, 16 internal substeps per
macro interval. This is an engineering choice, not a measured acceptance claim.
"""
from __future__ import annotations

import math
from numbers import Integral, Real

import numpy as np

DEFAULT_SUBSTEPS = 16
METHOD = "paired-face-forward-euler-fp64"
LEDGER_RTOL = 1e-9


def _nonnegative(value, name, *, positive=False):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number")
    result = float(value)
    if not math.isfinite(result) or result < 0 or (positive and result == 0):
        raise ValueError(f"{name} must be finite and {'positive' if positive else 'nonnegative'}")
    return result


def _grid(grid):
    dimensions = []
    for key in ("h", "w"):
        value = grid.get(key)
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral) or value <= 0:
            raise ValueError(f"grid.{key} must be a positive integer")
        dimensions.append(int(value))
    spacing = grid.get("spacing", {})
    if spacing.get("unit") != "m":
        raise ValueError("environment solver requires explicit metre spacing; no inferred cell_um")
    dx = _nonnegative(spacing.get("value"), "grid.spacing.value", positive=True)
    return tuple(dimensions), dx


def _rates(specifications):
    if not isinstance(specifications, dict) or not specifications:
        raise ValueError("specifications must contain at least one named field")
    result = {}
    for name in sorted(specifications):
        if not isinstance(name, str) or not name:
            raise ValueError("field names must be nonempty strings")
        spec = specifications[name]
        unit = spec.get("unit")
        if not isinstance(unit, str) or not unit:
            raise ValueError(f"{name}.unit must explicitly name an amount-per-cell unit")
        result[name] = (
            _nonnegative(spec.get("diffusivity_m2_s"), f"{name}.diffusivity_m2_s"),
            _nonnegative(spec.get("decay_rate_s_inv"), f"{name}.decay_rate_s_inv"),
            _nonnegative(spec.get("source_rate_per_s"), f"{name}.source_rate_per_s"),
        )
    return result


def initialize_fields(grid: dict, specifications: dict, rng: np.random.Generator) -> dict[str, np.ndarray]:
    """Initialize only from the supplied generator; never touch global RNG."""
    shape, _ = _grid(grid)
    _rates(specifications)
    if not isinstance(rng, np.random.Generator):
        raise ValueError("rng must be a private numpy.random.Generator")
    result = {}
    # Validate all initial conditions before consuming any random numbers.
    initial_conditions = {}
    for name, spec in sorted(specifications.items()):
        initial = spec.get("initial", {})
        kind = initial.get("kind")
        if kind == "uniform":
            initial_conditions[name] = (kind, _nonnegative(initial.get("value"), f"{name}.initial.value"))
        elif kind == "random_uniform":
            lower = _nonnegative(initial.get("min"), f"{name}.initial.min")
            upper = _nonnegative(initial.get("max"), f"{name}.initial.max")
            if upper < lower:
                raise ValueError(f"{name}.initial.max is below min")
            initial_conditions[name] = (kind, lower, upper)
        else:
            raise ValueError(f"{name}: unknown initial kind {kind!r}")
    for name, values in initial_conditions.items():
        if values[0] == "uniform":
            result[name] = np.full(shape, values[1], dtype=np.float64)
        else:
            result[name] = np.asarray(rng.uniform(values[1], values[2], size=shape), dtype=np.float64)
    return result


def advance_fields(fields, grid, specifications, dt_s: float,
                   substeps: int = DEFAULT_SUBSTEPS) -> tuple[dict[str, np.ndarray], dict]:
    """Advance a copy, preserving nonnegativity and auditing every substep.

    An inadmissible step is rejected, never silently clipped, subcycled further,
    or replaced by another solver. The caller must freeze its selected substeps.
    ``boundary_in/out`` mean externally booked source/decay, not wall flux.
    All physical domain walls are zero-flux.
    """
    shape, dx = _grid(grid)
    rates = _rates(specifications)
    interval = _nonnegative(dt_s, "dt_s")
    if isinstance(substeps, (bool, np.bool_)) or not isinstance(substeps, Integral) or substeps <= 0:
        raise ValueError("substeps must be a positive integer")
    if not isinstance(fields, dict) or set(fields) != set(rates):
        raise ValueError("fields and specifications must have exactly the same names")
    count = int(substeps)
    step_s = interval / count
    if interval > 0.0 and step_s == 0.0:
        raise ValueError("substep duration underflow")
    coefficients = {}
    copies = {}
    # Validate all fields before doing any arithmetic.
    for name, (diffusivity, decay, source) in rates.items():
        arr = np.asarray(fields[name])
        if arr.shape != shape or arr.dtype != np.dtype(np.float64):
            raise ValueError(f"{name}: expected float64 field of shape {shape}")
        if not np.isfinite(arr).all() or (arr < 0.0).any():
            raise ValueError(f"{name}: field must be finite and nonnegative")
        k = diffusivity * step_s / dx ** 2
        loss_fraction = decay * step_s
        source_per_cell = source * step_s
        if not all(math.isfinite(v) for v in (k, loss_fraction, source_per_cell)):
            raise ValueError(f"{name}: nonfinite transport coefficient")
        if 4.0 * k + loss_fraction > 1.0:
            raise ValueError(f"{name}: 4*k+lambda*h={4*k+loss_fraction} exceeds 1; frozen substeps insufficient")
        coefficients[name] = (k, loss_fraction, source_per_cell)
        copies[name] = np.array(arr, dtype=np.float64, order="C", copy=True)
    report = {"method": METHOD, "dt_s": interval, "substeps": count,
              "substep_s": step_s, "array_order": "y,x", "spatial_boundary": "zero_flux",
              "ledger_rtol": LEDGER_RTOL, "fields": {}}
    for name, arr in copies.items():
        k, loss_fraction, source_per_cell = coefficients[name]
        initial_total = float(arr.sum(dtype=np.float64))
        if not math.isfinite(initial_total):
            raise ValueError(f"{name}: total overflow")
        inflows, outflows, ledger = [], [], []
        max_relative = 0.0
        fx = np.empty((shape[0] - 1, shape[1]), dtype=np.float64)
        fy = np.empty((shape[0], shape[1] - 1), dtype=np.float64)
        losses = np.empty(shape, dtype=np.float64)
        for index in range(count):
            before = float(arr.sum(dtype=np.float64))
            # All face fluxes and losses use the same committed substep input.
            with np.errstate(over="raise", invalid="raise"):
                np.subtract(arr[1:, :], arr[:-1, :], out=fx)
                fx *= k
                np.subtract(arr[:, 1:], arr[:, :-1], out=fy)
                fy *= k
                np.multiply(arr, loss_fraction, out=losses)
                boundary_out = float(losses.sum(dtype=np.float64))
                arr[:-1, :] += fx
                arr[1:, :] -= fx
                arr[:, :-1] += fy
                arr[:, 1:] -= fy
                arr -= losses
                if source_per_cell:
                    arr += source_per_cell
            boundary_in = source_per_cell * arr.size
            after = float(arr.sum(dtype=np.float64))
            if not math.isfinite(after) or not np.isfinite(arr).all() or (arr < 0.0).any():
                raise ValueError(f"{name}: nonnegative/finite invariant failed at substep {index}")
            residual = math.fsum((after, -before, -boundary_in, boundary_out))
            scale = max(abs(before), abs(after), boundary_in, boundary_out)
            relative = abs(residual) / scale if scale else 0.0
            if relative > LEDGER_RTOL:
                raise ValueError(f"{name}: substep ledger does not close ({relative})")
            max_relative = max(max_relative, relative)
            inflows.append(boundary_in)
            outflows.append(boundary_out)
            ledger.append({"index": index, "before": before, "after": after,
                           "boundary_in": boundary_in, "boundary_out": boundary_out,
                           "residual": residual, "relative_closure": relative})
        final_total = float(arr.sum(dtype=np.float64))
        boundary_in, boundary_out = math.fsum(inflows), math.fsum(outflows)
        residual = math.fsum((final_total, -initial_total, -boundary_in, boundary_out))
        scale = max(abs(initial_total), abs(final_total), boundary_in, boundary_out)
        relative = abs(residual) / scale if scale else 0.0
        if relative > LEDGER_RTOL:
            raise ValueError(f"{name}: macro ledger does not close ({relative})")
        report["fields"][name] = {
            "unit": specifications[name]["unit"],
            "totals": {"before": initial_total, "after": final_total,
                       "expected_after": math.fsum((initial_total, boundary_in, -boundary_out))},
            "boundary_in": boundary_in, "boundary_out": boundary_out,
            "spatial_boundary_in": 0.0, "spatial_boundary_out": 0.0,
            "residual": residual, "relative_closure": relative,
            "max_substep_relative_closure": max_relative,
            "min": float(arr.min()), "max": float(arr.max()),
            "substep_ledger": ledger,
        }
    report["relative_closure"] = max(r["relative_closure"] for r in report["fields"].values())
    return copies, report
