"""Environment operator backends (Plan 46 §5.2 diffusion, Plan 49 §7).

dN/dt = D lap(N) - lambda N + S  on a bounded 2D grid (U04 provisional default:
bounded, zero-flux walls). N is amount per cell [mol]; explicit Euler with paired
face fluxes F = k (N_j - N_i), k = D dt / dx^2. Stability/positivity requires
4k + lambda dt <= 1 (checked at profile load). All buffers are allocated once
and reused (Jetson NvMap limit, feasibility log 2026-11-28 §5).

Backends: "cpu-numpy-fp64" (reference) and "cuda-torch-fp64". Neither silently
falls back to the other (Plan 49 §10.1).
"""
from __future__ import annotations

from typing import Dict, List

import numpy as np


class BackendError(RuntimeError):
    pass


class NumpyEnv:
    name = "cpu-numpy-fp64"

    def __init__(self, nx: int, ny: int, species: List[str]):
        self.nx, self.ny, self.species = nx, ny, list(species)
        self.N = {s: np.zeros((nx, ny), dtype=np.float64) for s in species}
        self._fx = np.empty((nx - 1, ny), dtype=np.float64)
        self._fy = np.empty((nx, ny - 1), dtype=np.float64)
        self._loss = np.empty((nx, ny), dtype=np.float64)

    def set_field(self, s: str, arr: np.ndarray) -> None:
        self.N[s][...] = np.asarray(arr, dtype=np.float64)

    def get_field(self, s: str) -> np.ndarray:
        return self.N[s].copy()

    def total(self, s: str) -> float:
        return float(self.N[s].sum(dtype=np.float64))

    def add_at(self, s: str, i: int, j: int, amount: float) -> None:
        self.N[s][i, j] += amount

    def step(self, s: str, k: float, lam_dt: float, src_per_cell: float) -> float:
        """One explicit step for species s. Returns booked decay/export amount [mol]."""
        N, fx, fy, loss = self.N[s], self._fx, self._fy, self._loss
        np.subtract(N[1:, :], N[:-1, :], out=fx)
        fx *= k
        np.subtract(N[:, 1:], N[:, :-1], out=fy)
        fy *= k
        np.multiply(N, lam_dt, out=loss)
        out_amt = float(loss.sum(dtype=np.float64))
        N[:-1, :] += fx
        N[1:, :] -= fx
        N[:, :-1] += fy
        N[:, 1:] -= fy
        N -= loss
        if src_per_cell != 0.0:
            N += src_per_cell
        return out_amt

    def min_value(self) -> float:
        return min(float(self.N[s].min()) for s in self.species)

    def all_finite(self) -> bool:
        return all(bool(np.isfinite(self.N[s]).all()) for s in self.species)

    def sync(self) -> None:
        pass

    def gpu_peak_mib(self) -> float:
        return 0.0

    def fingerprint(self) -> dict:
        return {"backend": self.name, "numpy": np.__version__}


class TorchCudaEnv(NumpyEnv):
    name = "cuda-torch-fp64"

    def __init__(self, nx: int, ny: int, species: List[str]):
        import torch
        if not torch.cuda.is_available():
            raise BackendError("CUDA not available; refusing silent CPU fallback")
        self.torch = torch
        self.dev = torch.device("cuda")
        torch.cuda.reset_peak_memory_stats()
        self.nx, self.ny, self.species = nx, ny, list(species)
        t = torch.float64
        self.N = {s: torch.zeros((nx, ny), dtype=t, device=self.dev) for s in species}
        self._fx = torch.empty((nx - 1, ny), dtype=t, device=self.dev)
        self._fy = torch.empty((nx, ny - 1), dtype=t, device=self.dev)
        self._loss = torch.empty((nx, ny), dtype=t, device=self.dev)

    def set_field(self, s, arr):
        self.N[s].copy_(self.torch.from_numpy(np.ascontiguousarray(arr, dtype=np.float64)))

    def get_field(self, s):
        return self.N[s].detach().cpu().numpy().copy()

    def total(self, s):
        return float(self.N[s].sum().item())

    def add_at(self, s, i, j, amount):
        self.N[s][i, j] += amount

    def step(self, s, k, lam_dt, src_per_cell):
        torch = self.torch
        N, fx, fy, loss = self.N[s], self._fx, self._fy, self._loss
        torch.sub(N[1:, :], N[:-1, :], out=fx)
        fx.mul_(k)
        torch.sub(N[:, 1:], N[:, :-1], out=fy)
        fy.mul_(k)
        torch.mul(N, lam_dt, out=loss)
        out_amt = float(loss.sum().item())
        N[:-1, :].add_(fx)
        N[1:, :].sub_(fx)
        N[:, :-1].add_(fy)
        N[:, 1:].sub_(fy)
        N.sub_(loss)
        if src_per_cell != 0.0:
            N.add_(src_per_cell)
        return out_amt

    def min_value(self):
        return min(float(self.N[s].min().item()) for s in self.species)

    def all_finite(self):
        return all(bool(self.torch.isfinite(self.N[s]).all().item()) for s in self.species)

    def sync(self):
        self.torch.cuda.synchronize()

    def gpu_peak_mib(self):
        return self.torch.cuda.max_memory_allocated() / 2 ** 20

    def fingerprint(self):
        t = self.torch
        return {"backend": self.name, "numpy": np.__version__, "torch": t.__version__,
                "cuda": t.version.cuda, "device": t.cuda.get_device_name(0)}


def make_backend(name: str, nx: int, ny: int, species: List[str]):
    if name == NumpyEnv.name:
        return NumpyEnv(nx, ny, species)
    if name == TorchCudaEnv.name:
        return TorchCudaEnv(nx, ny, species)
    raise BackendError(f"unknown backend {name}")
