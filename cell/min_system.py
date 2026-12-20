"""L6: Min-protein reaction-diffusion that positions the division site (Plan 44 M4).

ZH: 以 Huang, Meir & Wingreen 2003（PNAS, DOI 10.1073/pnas.2135445100）的 MinD/MinE 反應循環
為準，化簡成沿細胞長軸的一維模型（假設截面內均勻）。原文用 3D 圓柱並指出 1D 近似可能失準，
本模組以「振盪週期是否接近原文約 40 秒、MinD 時間平均最低點是否在中央」做驗證並據實回報。
syn3A 本身沒有 Min 系統；這是 C6322（Godino 2019）那種「在人工細胞中重建 Min」的設定。

EN: 1D axial reduction of the Huang-Meir-Wingreen 2003 MinD/MinE cycle (cross-section assumed
well mixed). The paper itself warns that 1D can be inaccurate; we validate the reduction against
its ~40 s period and a central MinD minimum and report the measured numbers. syn3A has no Min
system; this models a Min-reconstituted artificial cell as in C6322.

Species per voxel (molecule counts): D_ADP, D_ATP, E (cytosolic, diffuse); d (membrane MinD:ATP),
de (membrane MinD:ATP:MinE complex). Membrane species do not diffuse (as in the paper).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional

import numpy as np

from .params import Params


@dataclass
class MinParams:
    D_um2_s: float
    s_exch: float     # MinD:ADP -> MinD:ATP, 1/s
    s_D: float        # um/s
    s_dD: float       # um^3/s
    s_de: float       # 1/s
    s_E: float        # um^3/s
    radius_um: float
    mind_per_um: float
    mine_per_um: float

    @classmethod
    def from_params(cls, p: Params) -> "MinParams":
        return cls(D_um2_s=p["min_D_um2_s"], s_exch=p["min_sigma_exch_s"], s_D=p["min_sigma_D_um_s"],
                   s_dD=p["min_sigma_dD_um3_s"], s_de=p["min_sigma_de_s"], s_E=p["min_sigma_E_um3_s"],
                   radius_um=p["rod_radius_um"], mind_per_um=p["min_mind_per_um"],
                   mine_per_um=p["min_mine_per_um"])


def _rates(mp: MinParams, dx: float, nATP, nE, Md, Mde, xp=np):
    """Reaction propensities per voxel (molecules/s) for the 1D reduction.

    Volume concentration = n / (pi R^2 dx); membrane density = M / (2 pi R dx).
    Fluxes per membrane area are multiplied by the voxel membrane area 2 pi R dx.
    """
    area = math.pi * mp.radius_um ** 2
    per = 2.0 * math.pi * mp.radius_um
    m_tot = (Md + Mde) / (per * dx)
    attach = per * (mp.s_D + mp.s_dD * m_tot) * nATP / area
    recruit = mp.s_E * Md * nE / (dx * area)
    hydro = mp.s_de * Mde
    return attach, recruit, hydro


def deterministic_profile(mp: MinParams, length_um: float, dx: float = 0.1, t_end_s: float = 300.0,
                          avg_from_s: float = 100.0, seed: int = 0) -> Dict[str, object]:
    """Explicit-Euler mean-field solution (NumPy). Used for validation and unit tests."""
    rng = np.random.default_rng(seed)
    n = max(int(round(length_um / dx)), 3)
    dt = 0.4 * dx * dx / mp.D_um2_s
    D0 = mp.mind_per_um * length_um / n
    E0 = mp.mine_per_um * length_um / n
    nADP = D0 * (1.0 + 0.01 * rng.standard_normal(n)); nADP *= D0 * n / nADP.sum()
    nATP = np.zeros(n); nE = np.full(n, E0); Md = np.zeros(n); Mde = np.zeros(n)

    def lap(u):
        p = np.concatenate(([u[0]], u, [u[-1]]))
        return (p[2:] - 2 * u + p[:-2]) * (mp.D_um2_s / dx / dx)

    steps = int(t_end_s / dt)
    acc = np.zeros(n); nacc = 0
    asym = []
    every = max(int(1.0 / dt), 1)
    for s in range(steps):
        attach, recruit, hydro = _rates(mp, dx, nATP, nE, Md, Mde)
        exch = mp.s_exch * nADP
        nADP = nADP + dt * (lap(nADP) - exch + hydro)
        nATP = nATP + dt * (lap(nATP) + exch - attach)
        nE = nE + dt * (lap(nE) + hydro - recruit)
        Md = Md + dt * (attach - recruit)
        Mde = Mde + dt * (recruit - hydro)
        if s * dt >= avg_from_s:
            acc += Md + Mde; nacc += 1
        if s % every == 0:
            m = Md + Mde
            asym.append(float(m[: n // 2].sum() - m[n - n // 2:].sum()))
    prof = acc / max(nacc, 1)
    a = np.asarray(asym[int(avg_from_s):])
    z = np.where(np.diff(np.sign(a)) != 0)[0]
    period = float(2.0 * np.mean(np.diff(z))) if z.size > 2 else None
    total = float((nADP + nATP + Md + Mde).sum())
    return {"profile": prof, "site_fraction": site_from_profile(prof), "period_s": period,
            "contrast": float(prof.min() / prof.max()) if prof.max() > 0 else None,
            "mind_conservation": total / (D0 * n), "dt_s": dt, "dx_um": dx}


def site_quadfit(prof: np.ndarray):
    """FtsZ-ring readout (ASSUMED model): vertex of a least-squares quadratic fitted to the whole
    time-averaged membrane-MinD profile, i.e. the ring follows the cell-scale MinD/MinC gradient
    rather than single-voxel noise. Returns (site_fraction, fallback_used). Falls back to the
    parabola-refined argmin when the fit has no trough inside the cell (reported as a fallback).
    """
    n = prof.size
    x = (np.arange(n) + 0.5) / n
    c = np.polyfit(x, prof, 2)
    if c[0] > 0:
        v = -c[1] / (2.0 * c[0])
        if 0.0 < v < 1.0:
            return float(v), False
    return site_from_profile(prof), True


def site_from_profile(prof: np.ndarray) -> float:
    """Division site (fraction of length) = minimum of time-averaged membrane MinD, parabola-refined."""
    n = prof.size
    i = int(np.argmin(prof))
    off = 0.0
    if 0 < i < n - 1:
        a, b, c = prof[i - 1], prof[i], prof[i + 1]
        den = a - 2 * b + c
        if den > 0:
            off = 0.5 * (a - c) / den
    return float((i + 0.5 + off) / n)


@dataclass
class EstablishCriteria:
    """When a stochastic Min run counts as an ESTABLISHED pole-to-pole oscillation (added 2026-11-29).

    ZH: 2026-11-29 分析（log/2026-11-29/min_oscillation_and_gemini_patch_review.md）顯示 M4 的 77 次失敗分裂
    都是在 220 s 內還沒破缺成極對極振盪的細胞（平坦雜訊輪廓），舊的過零點週期 3.7–29.6 s 是估計假象。
    因此位點讀數前先判定「已建立」：振幅、自相關週期、平均時長三項都要過；平均從起振＋settle 之後才開始。
    EN: the 2026-11-29 analysis showed that every failing M4 division was a cell whose Min run had not broken
    symmetry into a pole-to-pole oscillation within 220 s; the old zero-crossing periods (3.7-29.6 s) were an
    estimator artefact. The site is therefore read only from an established oscillation, and the time average
    starts after onset + settle instead of at a fixed 60 s.
    """
    amp_frac: float = 0.20        # |MinD_membrane(left half) - (right half)| / MinD_total at onset and at p95
    period_lo_s: float = 30.0     # Huang 2003 (citing Raskin & de Boer 1999): minimum in vivo period 30 s
    period_hi_s: float = 120.0    # ASSUMED upper bound (3x the cited ~40 s)
    settle_s: float = 40.0        # ASSUMED: one cited period after onset before averaging
    min_avg_periods: float = 4.0  # ASSUMED: average over at least four periods (2 until 2026-11-29 12:27)
    ac_min_peak: float = 0.2      # ASSUMED: autocorrelation peak needed to call it periodic

    @classmethod
    def from_params(cls, p: Params) -> "EstablishCriteria":
        return cls(amp_frac=p["min_establish_amp_frac"], period_lo_s=p["min_establish_period_lo_s"],
                   period_hi_s=p["min_establish_period_hi_s"], settle_s=p["min_establish_settle_s"],
                   min_avg_periods=p["min_establish_avg_periods"], ac_min_peak=p["min_establish_ac_min_peak"])


def autocorr_period(trace, dt_s: float, max_lag_s: float, min_peak: float = 0.2):
    """Oscillation period from the first autocorrelation maximum after its first negative lobe (FFT, biased
    estimator). Returns (period_s, peak); period is NaN when there is no negative lobe or the peak < min_peak."""
    x = np.asarray(trace, dtype=float)
    n = x.size
    max_lag = min(int(max_lag_s / dt_s), n - 2)
    if n < 8 or max_lag < 4:
        return float("nan"), float("nan")
    x = x - x.mean()
    v = float((x * x).sum())
    if v <= 0.0:
        return float("nan"), float("nan")
    f = np.fft.rfft(x, 2 * n)
    ac = np.fft.irfft(f * np.conj(f), 2 * n)[: max_lag + 1] / v
    neg = np.where(ac < 0.0)[0]
    if neg.size == 0 or neg[0] >= max_lag:
        return float("nan"), float("nan")
    k = int(neg[0] + np.argmax(ac[neg[0]: max_lag + 1]))
    peak = float(ac[k])
    if peak < min_peak:
        return float("nan"), peak
    off = 0.0
    if 0 < k < max_lag:
        den = ac[k - 1] - 2.0 * ac[k] + ac[k + 1]
        if den < 0.0:
            off = 0.5 * (ac[k - 1] - ac[k + 1]) / den
    return float((k + off) * dt_s), peak


def establishment(asym_frac, onset_block: int, acc_blocks: int, block_s: float, crit: EstablishCriteria):
    """Audit metrics for one cell. asym_frac: per-block (left - right) membrane MinD / MinD_total; the averaged
    blocks are the last `acc_blocks` (averaging starts at onset + settle and never stops)."""
    a = np.asarray(asym_frac, dtype=float)
    seg = a[a.size - acc_blocks:] if acc_blocks > 0 else a[:0]
    per, peak = autocorr_period(seg, block_s, 1.25 * crit.period_hi_s, crit.ac_min_peak) if seg.size else (float("nan"), float("nan"))
    amp95 = float(np.percentile(np.abs(seg), 95)) if seg.size else float("nan")
    span = acc_blocks * block_s
    ok = (onset_block >= 0 and math.isfinite(per) and crit.period_lo_s <= per <= crit.period_hi_s
          and amp95 >= crit.amp_frac and span >= crit.min_avg_periods * per)
    return {"established": bool(ok), "onset_s": (onset_block + 1) * block_s if onset_block >= 0 else float("nan"),
            "period_ac_s": per, "ac_peak": peak, "amp95": amp95, "avg_span_s": span}


def min_needs_retry(res: Dict[str, np.ndarray]) -> np.ndarray:
    """Re-run trigger (2026-11-29): not established, or readout fallback, or no valid period."""
    return (~res["established"]) | res["readout_fallback"] | ~np.isfinite(res["period_s"])


def min_attempt_plan(p: Params):
    """Bounded Min re-run schedule for one division (2026-11-29 12:40, Lex 12:27 "調整參數 給我重跑").

    ZH：未建立（含平均未滿 4 個週期）的細胞先「接續同一模擬」min_establish_extend_s，最多
    min_establish_continue_attempts 次；之後才換新 seed 重跑一次 min_establish_reseed_s。
    EN: a cell not yet established (including one that has not averaged 4 periods yet) first CONTINUES the same
    simulation by min_establish_extend_s, up to min_establish_continue_attempts times; only then is it re-seeded
    once for min_establish_reseed_s. Returns [(kind, seconds), ...] with kind "C" (continue) or "F" (fresh).
    """
    n_att = int(p["min_establish_max_attempts"]); n_cont = int(p["min_establish_continue_attempts"])
    plan = [("C", float(p["min_establish_extend_s"]))] * min(n_cont, n_att)
    plan += [("F", float(p["min_establish_reseed_s"]))] * max(0, n_att - n_cont)
    return plan


class MinBatchGPU:
    """Stochastic (tau-leaping + binomial hopping) 1D Min model for a batch of cells on CUDA.

    Each row is one cell with its own length (voxels beyond its length are inactive).
    The inner loop is captured once in a CUDA graph and replayed, so the GPU is not
    starved by per-kernel launch overhead (the M0-M3 bottleneck, 32.6% mean GR3D).
    """

    def __init__(self, mp: MinParams, lengths_um, dx: float = 0.1, dt: float = 1e-3,
                 device: str = "cuda", seed: int = 0, steps_per_graph: int = 200,
                 crit: Optional[EstablishCriteria] = None):
        import torch
        self.torch = torch
        self.mp, self.dx, self.dt = mp, dx, dt
        self.dev = torch.device(device if (device == "cpu" or torch.cuda.is_available()) else "cpu")
        lengths = torch.as_tensor(np.asarray(lengths_um, dtype=np.float32), device=self.dev)
        self.nvox = torch.clamp(torch.round(lengths / dx), min=3).to(torch.int64)
        B = lengths.numel(); N = int(self.nvox.max().item())
        self.B, self.N = B, N
        idx = torch.arange(N, device=self.dev).unsqueeze(0)
        self.active = (idx < self.nvox.unsqueeze(1)).float()
        self.can_right = (idx < (self.nvox.unsqueeze(1) - 1)).float()
        self.can_left = ((idx > 0) & (idx < self.nvox.unsqueeze(1))).float()
        g = torch.Generator(device=self.dev); g.manual_seed(seed)
        Lc = (self.nvox.float() * dx).unsqueeze(1)
        D_tot = torch.poisson((mp.mind_per_um * Lc).expand(B, 1).contiguous(), generator=g)
        E_tot = torch.poisson((mp.mine_per_um * Lc).expand(B, 1).contiguous(), generator=g)
        # all MinD starts as cytosolic ADP form, spread uniformly (Poisson per voxel); the
        # conserved totals are the realised sums, not the Poisson means
        w = self.active / self.nvox.unsqueeze(1).float()
        self.nADP = torch.poisson(D_tot * w, generator=g)
        self.nATP = torch.zeros(B, N, device=self.dev)
        self.nE = torch.poisson(E_tot * w, generator=g)
        self.D_total = self.nADP.sum(1).clone(); self.E_total = self.nE.sum(1).clone()
        self.Md = torch.zeros(B, N, device=self.dev)
        self.Mde = torch.zeros(B, N, device=self.dev)
        # legacy accumulator: fixed burn-in (avg_from_s), kept as the fallback for never-established cells
        self.acc = torch.zeros(B, N, device=self.dev)
        self.accumulate = torch.zeros((), device=self.dev)
        # 2026-11-29 establishment-gated accumulators (per cell): averaging starts at onset + settle
        self.crit = crit if crit is not None else EstablishCriteria()
        self.acc_on = torch.zeros(B, N, device=self.dev)
        self.acc_mask = torch.zeros(B, 1, device=self.dev)
        self.cyc = torch.zeros(B, N, device=self.dev)        # current (incomplete) cycle
        self.sync_acc = torch.zeros(B, N, device=self.dev)   # whole cycles only (phase-synced, secondary)
        self.onset_block = torch.full((B,), -1, dtype=torch.int64, device=self.dev)
        self.acc_blocks = torch.zeros(B, device=self.dev)
        self.n_cycles = torch.zeros(B, device=self.dev)
        self.have_cross = torch.zeros(B, dtype=torch.bool, device=self.dev)
        self.prev_asym = torch.zeros(B, device=self.dev)
        self.blk = 0                                          # global block counter (continuations keep it)
        self.p_hop = mp.D_um2_s * dt / dx / dx
        if self.p_hop > 0.5:
            raise ValueError(f"hop probability {self.p_hop} > 0.5; reduce dt")
        # conditional left-hop probability given no right hop: p / (1 - p_right) per voxel
        # (p_right = 0 at the last active voxel, so there it is exactly p)
        pr = self.p_hop * self.can_right
        self.p_right = pr.unsqueeze(0).expand(3, B, N).contiguous()
        self.p_left_cond = (self.p_hop * self.can_left / (1.0 - pr)).unsqueeze(0).expand(3, B, N).contiguous()
        self.steps_per_graph = steps_per_graph
        self.graph = None
        self.asym = []
        self._seed = seed
        half = (self.nvox // 2).unsqueeze(1)
        self.left_mask = (idx < half).float()
        self.right_mask = ((idx >= self.nvox.unsqueeze(1) - half) & (idx < self.nvox.unsqueeze(1))).float()

    # one stochastic step, all in-place on static tensors (graph-capturable)
    def _step(self):
        t = self.torch
        mp, dt = self.mp, self.dt
        attach, recruit, hydro = _rates(mp, self.dx, self.nATP, self.nE, self.Md, self.Mde, xp=t)
        n_exch = t.minimum(t.poisson(mp.s_exch * self.nADP * dt), self.nADP)
        n_att = t.minimum(t.poisson(attach * dt), self.nATP)
        n_rec = t.minimum(t.minimum(t.poisson(recruit * dt), self.Md), self.nE)
        n_hyd = t.minimum(t.poisson(hydro * dt), self.Mde)
        self.nADP.add_(n_hyd - n_exch)
        self.nATP.add_(n_exch - n_att)
        self.nE.add_(n_hyd - n_rec)
        self.Md.add_(n_att - n_rec)
        self.Mde.add_(n_rec - n_hyd)
        # binomial hopping for the three cytosolic species, stacked into one tensor
        cyt = t.stack((self.nADP, self.nATP, self.nE))
        p = self.p_hop
        right = t.binomial(cyt, self.p_right)
        left = t.binomial(cyt - right, self.p_left_cond)
        moved = cyt - right - left
        moved[..., 1:] += right[..., :-1]
        moved[..., :-1] += left[..., 1:]
        self.nADP.copy_(moved[0]); self.nATP.copy_(moved[1]); self.nE.copy_(moved[2])
        m = self.Md + self.Mde
        self.acc.add_(self.accumulate * m)
        self.acc_on.addcmul_(self.acc_mask, m)
        self.cyc.addcmul_(self.acc_mask, m)

    def _block(self):
        for _ in range(self.steps_per_graph):
            self._step()

    def run(self, t_end_s: float, avg_from_s: float, use_graph: bool = True, asym_every_s: float = 1.0):
        """Advance by t_end_s. Repeated calls CONTINUE the same simulation (2026-11-29): the block counter,
        accumulators, onset and the asymmetry history carry over. avg_from_s is global (legacy average)."""
        t = self.torch
        block_s = self.dt * self.steps_per_graph
        n_blocks = int(round(t_end_s / block_s))
        avg_block = int(round(avg_from_s / block_s))
        settle_blocks = int(round(self.crit.settle_s / block_s))
        thr = self.crit.amp_frac * self.D_total
        if use_graph and self.dev.type == "cuda" and self.graph is None:
            t.manual_seed(self._seed)
            s = t.cuda.Stream(); s.wait_stream(t.cuda.current_stream())
            with t.cuda.stream(s):
                for _ in range(2):   # warm-up outside capture (required by CUDA graphs)
                    self._step()
            t.cuda.current_stream().wait_stream(s)
            self.graph = t.cuda.CUDAGraph()
            with t.cuda.graph(self.graph):
                self._block()
        for _ in range(n_blocks):
            gb = self.blk
            if gb >= avg_block:
                self.accumulate.fill_(1.0)
            if self.graph is not None:
                self.graph.replay()
            else:
                self._block()
            m = self.Md + self.Mde
            a = (m * self.left_mask).sum(1) - (m * self.right_mask).sum(1)
            self.asym.append(a)
            # establishment bookkeeping on the device (no host sync)
            new_on = (self.onset_block < 0) & (a.abs() >= thr)
            self.onset_block = t.where(new_on, t.full_like(self.onset_block, gb), self.onset_block)
            on = self.acc_mask.squeeze(1) > 0
            up = (self.prev_asym < 0) & (a >= 0) & on
            commit = (up & self.have_cross).float()
            self.sync_acc.add_(self.cyc * commit.unsqueeze(1))
            self.n_cycles.add_(commit)
            self.cyc.mul_((~up).float().unsqueeze(1))
            self.have_cross |= up
            self.acc_blocks.add_(self.acc_mask.squeeze(1))
            start = (self.onset_block >= 0) & (gb + 1 >= self.onset_block + settle_blocks)
            self.acc_mask.copy_(start.float().unsqueeze(1))
            self.prev_asym = a
            self.blk += 1
        prof = self.acc * self.active
        return prof

    def take(self, idx, seed: int) -> "MinBatchGPU":
        """Continuation of rows `idx` as a smaller batch (same state, history and clock; new RNG seed)."""
        t = self.torch
        it = t.as_tensor(np.asarray(idx, dtype=np.int64), device=self.dev)
        nv = self.nvox[it].cpu().numpy()
        sub = MinBatchGPU(self.mp, nv * self.dx, dx=self.dx, dt=self.dt, device=self.dev.type, seed=seed,
                          steps_per_graph=self.steps_per_graph, crit=self.crit)
        assert np.array_equal(sub.nvox.cpu().numpy(), nv)
        N2 = sub.N
        for name in ("nADP", "nATP", "nE", "Md", "Mde", "acc", "acc_on", "cyc", "sync_acc"):
            getattr(sub, name).copy_(getattr(self, name)[it, :N2])
        for name in ("D_total", "E_total", "onset_block", "acc_mask", "acc_blocks", "n_cycles", "have_cross", "prev_asym"):
            setattr(sub, name, getattr(self, name)[it].clone())
        sub.accumulate.copy_(self.accumulate)
        sub.blk = self.blk
        sub.asym = [a[it].clone() for a in self.asym]
        return sub

    def results(self, prof=None) -> Dict[str, np.ndarray]:
        t = self.torch
        nvox = self.nvox.cpu().numpy()
        legacy = (self.acc * self.active).detach().cpu().numpy()
        onp = (self.acc_on * self.active).detach().cpu().numpy()
        syn = (self.sync_acc * self.active).detach().cpu().numpy()
        onset = self.onset_block.cpu().numpy(); accb = np.rint(self.acc_blocks.cpu().numpy()).astype(int)
        ncyc = np.rint(self.n_cycles.cpu().numpy()).astype(int)
        dtot = self.D_total.cpu().numpy()
        asym = t.stack(self.asym, 1).cpu().numpy() if self.asym else np.zeros((self.B, 0))
        block_s = self.dt * self.steps_per_graph
        out = {k: np.full(self.B, np.nan) for k in ("site_fraction", "site_argmin", "period_s", "period_signflip_s",
                                                    "onset_s", "amp95", "avg_span_s", "ac_peak", "site_phase_sync")}
        out["readout_fallback"] = np.zeros(self.B, dtype=bool)
        out["established"] = np.zeros(self.B, dtype=bool)
        out["readout_source"] = np.empty(self.B, dtype=object)
        out["sync_cycles"] = ncyc
        for i in range(self.B):
            n = nvox[i]
            a = asym[i, asym.shape[1] // 3:]          # legacy sign-flip period (kept for comparison only)
            z = np.where(np.diff(np.sign(a)) != 0)[0]
            if z.size > 2:
                out["period_signflip_s"][i] = 2.0 * np.mean(np.diff(z)) * block_s
            e = establishment(asym[i] / max(dtot[i], 1.0), int(onset[i]), int(accb[i]), block_s, self.crit)
            out["established"][i] = e["established"]
            out["period_s"][i] = e["period_ac_s"]
            for k in ("onset_s", "amp95", "avg_span_s", "ac_peak"):
                out[k][i] = e[k]
            if accb[i] > 0:
                prof_i, out["readout_source"][i] = onp[i, :n], "onset"
            else:
                prof_i, out["readout_source"][i] = legacy[i, :n], "legacy_burnin"
            out["site_fraction"][i], out["readout_fallback"][i] = site_quadfit(prof_i)
            out["site_argmin"][i] = site_from_profile(prof_i)
            if ncyc[i] >= 1:
                out["site_phase_sync"][i] = site_quadfit(syn[i, :n])[0]
        out["mind_conservation"] = ((self.nADP + self.nATP + self.Md + self.Mde).sum(1) / self.D_total).cpu().numpy()
        out["mine_conservation"] = ((self.nE + self.Mde).sum(1) / self.E_total).cpu().numpy()
        out["length_um"] = nvox * self.dx
        return out
