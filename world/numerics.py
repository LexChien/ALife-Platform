"""V03 numerical verification of the D0 environment operator (Plan 46 §13 W1 diffusion gate,
Plan 49 §6 dt vs dt/2 and operator order, §7). Uses the production backend classes.

Error definitions (frozen in world/gates/w0_gate_register.json before running):
  diffusion error  = ||N_num - N_exact||_2 / ||N_exact(t) - mean||_2   (perturbation-relative L2)
  decay/source err = max |N_num - N_exact| / max |N_exact|
  dt vs dt/2       = ||N_dt - N_dt2||_2 / ||N_dt2 - mean||_2 at equal physical time
  operator order   = same metric, simultaneous explicit vs sequential (decay-then-diffusion)
"""
from __future__ import annotations

import json
import math
import sys
import time

import numpy as np

from .backend import make_backend


def _mode(nx, ny, two_d):
    i = (np.arange(nx) + 0.5) / nx
    j = (np.arange(ny) + 0.5) / ny
    cx = np.cos(math.pi * i)[:, None]
    cy = np.cos(math.pi * j)[None, :] if two_d else np.ones((1, ny))
    return cx * cy


def diffusion_case(backend, nx=64, ny=64, dx=10.0, D=2.3148148148148147e-4, dt=86400.0, two_d=False,
                   rate_time=1.0, base=100.0, amp=50.0):
    L = nx * dx
    rate = D * (math.pi / L) ** 2 * (2 if two_d else 1)
    T = rate_time / rate
    n = int(round(T / dt))
    T = n * dt
    shape = _mode(nx, ny, two_d)
    env = make_backend(backend, nx, ny, ["X"])
    env.set_field("X", base + amp * shape)
    k = D * dt / dx ** 2
    t0 = time.perf_counter()
    for _ in range(n):
        env.step("X", k, 0.0, 0.0)
    env.sync()
    wall = time.perf_counter() - t0
    num = env.get_field("X")
    exact = base + amp * math.exp(-rate * T) * shape
    err = float(np.linalg.norm(num - exact) / np.linalg.norm(exact - base))
    return {"two_d": two_d, "grid": [nx, ny], "k": k, "steps": n, "T_s": T, "rate_T": rate * T,
            "error_perturbation_L2": err, "error_field_max_rel": float(np.max(np.abs(num - exact)) / np.max(exact)),
            "mass_rel_change": abs(float(num.sum()) - float(exact.sum())) / float(exact.sum()), "wall_s": wall}


def decay_source_case(backend, lam=1e-3 / 86400, S=2e-6, dt=86400.0, lam_T=1.0, N0=10.0):
    n = int(round(lam_T / (lam * dt)))
    env = make_backend(backend, 8, 8, ["X"])
    env.set_field("X", np.full((8, 8), N0))
    for _ in range(n):
        env.step("X", 0.0, lam * dt, S * dt)
    env.sync()
    T = n * dt
    exact = S / lam + (N0 - S / lam) * math.exp(-lam * T)
    num = env.get_field("X")
    return {"steps": n, "lambda_dt": lam * dt, "error_max_rel": float(np.max(np.abs(num - exact)) / abs(exact))}


def dt_halving_case(backend, nx=64, ny=64, dx=10.0, D=2.3148148148148147e-4, lam=1e-3 / 86400, dt=86400.0,
                    T_days=1000, seed_field=None):
    rng = np.random.default_rng(12345)
    init = 100.0 * (0.5 + rng.random((nx, ny))) if seed_field is None else seed_field
    out = {}
    for label, h in (("dt", dt), ("dt_half", dt / 2)):
        env = make_backend(backend, nx, ny, ["X"])
        env.set_field("X", init)
        n = int(round(T_days * 86400.0 / h))
        for _ in range(n):
            env.step("X", D * h / dx ** 2, lam * h, 0.0)
        env.sync()
        out[label] = env.get_field("X")
    m = out["dt_half"].mean()
    diff = float(np.linalg.norm(out["dt"] - out["dt_half"]) / np.linalg.norm(out["dt_half"] - m))
    # operator order: sequential decay-then-diffusion (numpy reference) vs simultaneous
    seq = init.copy()
    k = D * dt / dx ** 2
    env = make_backend("cpu-numpy-fp64", nx, ny, ["X"])
    env.set_field("X", seq)
    sim = make_backend("cpu-numpy-fp64", nx, ny, ["X"])
    sim.set_field("X", init)
    for _ in range(int(round(T_days * 86400.0 / dt))):
        env.step("X", 0.0, lam * dt, 0.0)
        env.step("X", k, 0.0, 0.0)
        sim.step("X", k, lam * dt, 0.0)
    a, b = env.get_field("X"), sim.get_field("X")
    order = float(np.linalg.norm(a - b) / np.linalg.norm(b - b.mean()))
    return {"T_days": T_days, "dt_vs_dt_half_perturbation_L2": diff, "operator_order_perturbation_L2": order}


def run_all(backend: str) -> dict:
    return {"backend": backend,
            "diffusion_1d_mode": diffusion_case(backend, two_d=False),
            "diffusion_2d_mode": diffusion_case(backend, two_d=True),
            "diffusion_1d_mode_256": diffusion_case(backend, nx=256, ny=256, two_d=False, dt=86400.0, rate_time=0.25),
            "decay_source": decay_source_case(backend),
            "dt_halving_and_order": dt_halving_case(backend)}


if __name__ == "__main__":
    res = run_all(sys.argv[1])
    out = sys.argv[2] if len(sys.argv) > 2 else None
    s = json.dumps(res, indent=1, sort_keys=True)
    if out:
        open(out, "w").write(s)
    print(s)
