"""Reproduce W0 V03a-d with the frozen world2 production environment method.

No historical gate/output is edited. The legacy one-step baseline and the new
16-substep candidate use the original physical problems and original 1% error
definitions. CPU NumPy FP64 only; no CUDA acceptance or biological validation
is implied. This potentially long validation is explicitly invoked, never run
at import time or by a viewer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .environment import DEFAULT_SUBSTEPS, METHOD, advance_fields

DAY_S = 86400.0
DIFFUSIVITY = 2.3148148148148147e-4
DECAY_RATE = 1e-3 / DAY_S
SPACING_M = 10.0
ORIGINAL_MARGIN = 0.01
FROZEN_SUBSTEPS = 16
assert FROZEN_SUBSTEPS == DEFAULT_SUBSTEPS


def _spec(diffusivity=DIFFUSIVITY, decay=0.0, source=0.0):
    return {"X": {"diffusivity_m2_s": diffusivity, "decay_rate_s_inv": decay,
                  "source_rate_per_s": source, "initial": {"kind": "uniform", "value": 0.0},
                  "unit": "mol"}}


def _grid(shape):
    return {"h": int(shape[0]), "w": int(shape[1]), "spacing": {"value": SPACING_M, "unit": "m"}}


def _mode(n, two_d=False):
    i = (np.arange(n) + 0.5) / n
    cx = np.cos(math.pi * i)[:, None]
    cy = np.cos(math.pi * i)[None, :] if two_d else np.ones((1, n))
    return cx * cy


def _evolve(initial, duration_s, macro_dt_s, specifications, substeps, *, sequential=False):
    n = int(round(duration_s / macro_dt_s))
    if not math.isclose(n * macro_dt_s, duration_s, rel_tol=0.0, abs_tol=1e-6):
        raise ValueError("validation duration is not an exact macro-interval multiple")
    grid = _grid(initial.shape)
    fields = {"X": np.array(initial, dtype=np.float64, copy=True)}
    max_closure = 0.0
    boundary_in, boundary_out = 0.0, 0.0
    if sequential:
        rates = specifications["X"]
        if rates["source_rate_per_s"] != 0.0:
            raise ValueError("original operator-order scenario has zero source")
        sequence = (_spec(0.0, rates["decay_rate_s_inv"]),
                    _spec(rates["diffusivity_m2_s"], 0.0))
    else:
        sequence = (specifications,)
    started = time.perf_counter()
    for _ in range(n):
        for spec in sequence:
            fields, report = advance_fields(fields, grid, spec, macro_dt_s, substeps)
            audit = report["fields"]["X"]
            max_closure = max(max_closure, audit["relative_closure"], audit["max_substep_relative_closure"])
            boundary_in += audit["boundary_in"]
            boundary_out += audit["boundary_out"]
    arr = fields["X"]
    return arr, {"macro_steps": n, "macro_dt_s": macro_dt_s,
                 "substeps_per_operator": substeps, "physical_duration_s": duration_s,
                 "max_relative_closure": max_closure,
                 "boundary_in": boundary_in, "boundary_out": boundary_out,
                 "min": float(arr.min()), "max": float(arr.max()),
                 "wall_s": time.perf_counter() - started}


def _difference(coarse, reference):
    """Keep the original full-field numerator / centered-reference denominator."""
    coarse_mean, reference_mean = float(coarse.mean()), float(reference.mean())
    denominator = float(np.linalg.norm(reference - reference_mean))
    numerator = float(np.linalg.norm(coarse - reference))
    centered = float(np.linalg.norm((coarse - coarse_mean) - (reference - reference_mean)))
    mean_component = math.sqrt(reference.size) * abs(coarse_mean - reference_mean)
    defined = denominator > 0.0 and math.isfinite(denominator)
    return {
        "metric": numerator / denominator if defined else None,
        "metric_status": "DEFINED" if defined else "UNDEFINED_ZERO_PERTURBATION",
        "full_difference_L2": numerator, "reference_perturbation_L2": denominator,
        "coarse_mean": coarse_mean, "reference_mean": reference_mean,
        "mean_difference": coarse_mean - reference_mean,
        "mean_component_L2": mean_component, "centered_difference_L2": centered,
        "orthogonal_decomposition_residual": numerator ** 2 - mean_component ** 2 - centered ** 2,
    }


def _diffusion_case(substeps, n=64, two_d=False, rate_time=1.0):
    rate = DIFFUSIVITY * (math.pi / (n * SPACING_M)) ** 2 * (2 if two_d else 1)
    # Exactly the original W0 case: quantize requested T to whole one-day steps.
    steps = int(round((rate_time / rate) / DAY_S))
    duration = steps * DAY_S
    shape = _mode(n, two_d)
    initial = 100.0 + 50.0 * shape
    arr, audit = _evolve(initial, duration, DAY_S, _spec(), substeps)
    exact = 100.0 + 50.0 * math.exp(-rate * duration) * shape
    err = float(np.linalg.norm(arr - exact) / np.linalg.norm(exact - 100.0))
    return {"grid": [n, n], "two_d": two_d, "k_macro": DIFFUSIVITY * DAY_S / SPACING_M ** 2,
            "steps": steps, "T_s": duration, "rate_T": rate * duration,
            "error_perturbation_L2": err,
            "error_field_max_rel": float(np.max(np.abs(arr - exact)) / np.max(exact)),
            "mass_rel_change": abs(float(arr.sum()) - float(exact.sum())) / float(exact.sum()),
            "audit": audit}


def _decay_source_case(substeps):
    initial = np.full((8, 8), 10.0, dtype=np.float64)
    steps = int(round(1.0 / (DECAY_RATE * DAY_S)))
    duration = steps * DAY_S
    source = 2e-6
    arr, audit = _evolve(initial, duration, DAY_S, _spec(0.0, DECAY_RATE, source), substeps)
    exact = source / DECAY_RATE + (10.0 - source / DECAY_RATE) * math.exp(-DECAY_RATE * duration)
    return {"steps": steps, "lambda_dt": DECAY_RATE * DAY_S, "T_s": duration,
            "error_max_rel": float(np.max(np.abs(arr - exact)) / abs(exact)), "audit": audit}


def _halving_case(substeps):
    initial = 100.0 * (0.5 + np.random.default_rng(12345).random((64, 64)))
    specifications = _spec(DIFFUSIVITY, DECAY_RATE)
    duration = 1000.0 * DAY_S
    values, audits = {}, {}
    for label, interval in (("h", DAY_S), ("h_half", DAY_S / 2), ("h_quarter", DAY_S / 4)):
        values[label], audits[label] = _evolve(initial, duration, interval, specifications, substeps)
    first = _difference(values["h"], values["h_half"])
    second = _difference(values["h_half"], values["h_quarter"])
    sequential, audit_order = _evolve(initial, duration, DAY_S, specifications, substeps, sequential=True)
    order = _difference(sequential, values["h"])
    return {"T_days": 1000, "seed": 12345,
            "dt_vs_dt_half_perturbation_L2": first["metric"],
            "operator_order_perturbation_L2": order["metric"],
            "h_h2_decomposition": first, "h2_h4_decomposition": second,
            "operator_order_decomposition": order,
            "raw_difference_refinement_ratio":
                first["full_difference_L2"] / second["full_difference_L2"]
                if second["full_difference_L2"] else None,
            "audits": dict(audits, sequential=audit_order)}


def _suite(substeps):
    return {"backend": "cpu-numpy-fp64", "substeps": substeps,
            "diffusion_1d_mode": _diffusion_case(substeps),
            "diffusion_2d_mode": _diffusion_case(substeps, two_d=True),
            "diffusion_1d_mode_256": _diffusion_case(substeps, n=256, rate_time=0.25),
            "decay_source": _decay_source_case(substeps),
            "dt_halving_and_order": _halving_case(substeps)}


def _gates(suite):
    def criterion(values):
        passed = all(isinstance(v, (int, float)) and math.isfinite(v) and v <= ORIGINAL_MARGIN for v in values.values())
        return {"margin": ORIGINAL_MARGIN, "measurements": values, "status": "PASS" if passed else "FAIL"}
    return {
        "D0-V03a": criterion({name: suite[name]["error_perturbation_L2"] for name in
                              ("diffusion_1d_mode", "diffusion_2d_mode", "diffusion_1d_mode_256")}),
        "D0-V03b": criterion({"decay_source": suite["decay_source"]["error_max_rel"]}),
        "D0-V03c": criterion({"dt_vs_dt_half": suite["dt_halving_and_order"]["dt_vs_dt_half_perturbation_L2"]}),
        "D0-V03d": criterion({"operator_order": suite["dt_halving_and_order"]["operator_order_perturbation_L2"]}),
    }


def run_numerical_validation(output_path=None) -> dict:
    """Run original W0 problems plus decomposition/refinement, optionally save.

    output_path is exclusive-create: previous evidence is never overwritten.
    The returned PASS/FAIL applies only to this CPU environmental validation.
    """
    output = Path(output_path) if output_path is not None else None
    if output is not None and os.path.lexists(output):
        raise FileExistsError(f"refusing to overwrite numerical evidence: {output}")
    started = time.perf_counter()
    report = {
        "schema_version": "world2.numerics.v1", "status": "RUNNING",
        "created_utc": datetime.now(timezone.utc).isoformat(), "host": platform.node(),
        "backend": "cpu-numpy-fp64", "numpy_version": np.__version__,
        "method": METHOD, "frozen_candidate_substeps": FROZEN_SUBSTEPS,
        "original_problem": {"D_m2_s": DIFFUSIVITY, "lambda_s_inv": DECAY_RATE,
                             "dx_m": SPACING_M, "macro_dt_s": DAY_S,
                             "halving_duration_days": 1000, "margin": ORIGINAL_MARGIN,
                             "metric": "full-field difference L2 / centered reference L2"},
        "legacy_reference_scope": "fresh one-substep calculation; original 20261128 FAIL remains historical evidence",
        "cuda_status": "NOT_RUN_NOT_IMPLEMENTED; no silent fallback or CUDA acceptance claim",
        "scientific_status": "ENGINEERING_NUMERICS_ONLY; no biological validation",
        "code_sha256": {name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                        for name in ("environment.py", "numerics.py")},
    }
    try:
        report["legacy_one_substep"] = _suite(1)
        report["legacy_gates"] = _gates(report["legacy_one_substep"])
        report["candidate"] = _suite(FROZEN_SUBSTEPS)
        report["gates"] = _gates(report["candidate"])
        report["status"] = "PASS" if all(g["status"] == "PASS" for g in report["gates"].values()) else "FAIL"
    except Exception as error:
        report["status"] = "ERROR"
        report["error"] = {"type": type(error).__name__, "message": str(error)}
    report["wall_s"] = time.perf_counter() - started
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="new board evidence JSON path (never overwrite)")
    arguments = parser.parse_args()
    result = run_numerical_validation(arguments.output)
    print(json.dumps({"status": result["status"], "wall_s": result["wall_s"],
                      "gates": result.get("gates"), "error": result.get("error")}, sort_keys=True))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
