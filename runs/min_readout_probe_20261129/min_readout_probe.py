"""Read-only probe (2026-11-29, ALife Project - Andreeva): NumPy re-implementation of the exact
MinBatchGPU._step equations (cell/min_system.py, uses its _rates/site_quadfit/site_from_profile),
recording membrane MinD every 0.2 s to compare division-site readouts. Does not modify any project code."""
import sys, json, time, math
import numpy as np
ROOT = sys.argv[1]; sys.path.insert(0, ROOT)
from cell.params import load_params
from cell.min_system import MinParams, _rates, site_quadfit, site_from_profile, deterministic_profile
B = int(sys.argv[2]); T = float(sys.argv[3]); out = sys.argv[4]; seed = int(sys.argv[5]) if len(sys.argv) > 5 else 20261129
p = load_params(); mp = MinParams.from_params(p)
dx, dt, L = 0.1, 1e-3, 4.0
N = int(round(L / dx)); rng = np.random.default_rng(seed)
D_tot = rng.poisson(mp.mind_per_um * N * dx, size=(B, 1)).astype(float)
E_tot = rng.poisson(mp.mine_per_um * N * dx, size=(B, 1)).astype(float)
nADP = rng.poisson(np.repeat(D_tot / N, N, 1)).astype(float); nATP = np.zeros((B, N))
nE = rng.poisson(np.repeat(E_tot / N, N, 1)).astype(float); Md = np.zeros((B, N)); Mde = np.zeros((B, N))
ph = mp.D_um2_s * dt / dx / dx
pr = np.full(N, ph); pr[-1] = 0.0
pl = np.full(N, ph); pl[0] = 0.0; pl = pl / (1.0 - pr)
frames = []; steps_per_frame = 200; nf = int(round(T / (dt * steps_per_frame)))
t0 = time.time()
for f in range(nf):
    for _ in range(steps_per_frame):
        att, rec, hyd = _rates(mp, dx, nATP, nE, Md, Mde)
        ne = np.minimum(rng.poisson(mp.s_exch * nADP * dt), nADP)
        na = np.minimum(rng.poisson(att * dt), nATP)
        nr = np.minimum(np.minimum(rng.poisson(rec * dt), Md), nE)
        nh = np.minimum(rng.poisson(hyd * dt), Mde)
        nADP += nh - ne; nATP += ne - na; nE += nh - nr; Md += na - nr; Mde += nr - nh
        for arr in (nADP, nATP, nE):
            r = rng.binomial(arr.astype(np.int64), pr); l = rng.binomial((arr - r).astype(np.int64), pl)
            mv = arr - r - l; mv[:, 1:] += r[:, :-1]; mv[:, :-1] += l[:, 1:]; arr[:] = mv
    frames.append((Md + Mde).astype(np.float32))
    if f == 9: print("wall per sim-s", (time.time() - t0) / (10 * dt * steps_per_frame), flush=True)
M = np.stack(frames, 1)  # B x F x N
np.save(out + "/membrane_mind_frames.npy", M)
print("total wall", time.time() - t0, flush=True)
