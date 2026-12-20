"""Tests for the 2026-11-29 Min 'oscillation established' check (Lex approval 09:28 Asia/Taipei).

ZH：振幅＋自相關週期（30–120 s）＋平均時長判定；平均只在起振＋settle 之後；重跑條件含「未建立」；
接續模擬保留狀態；報告只增加稽核統計、不放寬任何 M4 門檻。
EN: amplitude + autocorrelation period (30-120 s) + averaging span; the average starts only after onset +
settle; the re-run trigger includes "not established"; continuation keeps state; the report only adds audit
statistics and loosens no M4 gate.

Author / 作者: Grok Bot ALife Project - Andreeva, 2026-11-29 (Asia/Taipei).
"""
import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from cell.min_system import (EstablishCriteria, MinParams, autocorr_period, establishment, min_needs_retry)
from cell.params import load_params

try:
    import torch  # noqa: F401
    HAVE_TORCH = True
except Exception:  # pragma: no cover
    HAVE_TORCH = False

BLOCK = 0.2


def _trace(onset_s, period_s, amp, total_s, noise=0.01, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(total_s / BLOCK)) * BLOCK
    a = np.where(t >= onset_s, amp * np.sin(2 * np.pi * (t - onset_s) / period_s), 0.0)
    return a + noise * rng.standard_normal(t.size)


def _onset_and_acc(a, crit):
    hit = np.where(np.abs(a) >= crit.amp_frac)[0]
    if hit.size == 0:
        return -1, 0
    on = int(hit[0]); start = on + int(round(crit.settle_s / BLOCK))
    return on, max(0, a.size - start)


class TestEstablishmentCriteria(unittest.TestCase):
    def test_params_carry_the_thresholds_with_sources(self):
        p = load_params(); c = EstablishCriteria.from_params(p)
        self.assertEqual((c.amp_frac, c.period_lo_s, c.period_hi_s), (0.2, 30.0, 120.0))
        self.assertIn("Huang", p.source("min_establish_period_lo_s"))
        self.assertIn("minimum period of 30 sec", p.source("min_establish_period_lo_s"))
        for k in ("min_establish_amp_frac", "min_establish_period_hi_s", "min_establish_settle_s",
                  "min_establish_avg_periods", "min_establish_max_attempts", "min_establish_continue_attempts"):
            self.assertIn("ASSUMED", p.source(k))

    def test_autocorr_period_of_noisy_sine(self):
        per, peak = autocorr_period(_trace(0, 40.0, 0.5, 200.0, noise=0.05), BLOCK, 150.0)
        self.assertAlmostEqual(per, 40.0, delta=1.0)
        self.assertGreater(peak, 0.5)

    def test_autocorr_period_of_noise_is_nan(self):
        per, _ = autocorr_period(np.random.default_rng(1).standard_normal(800) * 0.02, BLOCK, 150.0)
        self.assertTrue(math.isnan(per))

    def test_established_oscillation(self):
        # 300 s since 2026-11-29 12:40: the default now needs 4 periods (50 + 40 + 4 x 40 = 250 s <= 300 s)
        c = EstablishCriteria(); a = _trace(50.0, 40.0, 0.5, 300.0)
        on, acc = _onset_and_acc(a, c)
        e = establishment(a, on, acc, BLOCK, c)
        self.assertTrue(e["established"], e)
        self.assertAlmostEqual(e["onset_s"], 50.0 + 0.2 * 4, delta=3.0)   # first |a| >= 0.2 shortly after onset
        self.assertAlmostEqual(e["period_ac_s"], 40.0, delta=1.5)

    def test_flat_noise_is_not_established(self):
        c = EstablishCriteria(); a = _trace(0.0, 40.0, 0.0, 220.0, noise=0.02)
        on, acc = _onset_and_acc(a, c)
        self.assertEqual(on, -1)
        self.assertFalse(establishment(a, on, acc, BLOCK, c)["established"])

    def test_too_fast_oscillation_is_not_established(self):
        c = EstablishCriteria(); a = _trace(10.0, 10.0, 0.5, 220.0)
        on, acc = _onset_and_acc(a, c)
        e = establishment(a, on, acc, BLOCK, c)
        self.assertFalse(e["established"])
        self.assertLess(e["period_ac_s"], 30.0)

    def test_late_onset_with_short_average_is_not_established(self):
        c = EstablishCriteria(); a = _trace(130.0, 40.0, 0.5, 220.0)   # 220 - 130 - 40 = 50 s < 2 periods
        on, acc = _onset_and_acc(a, c)
        e = establishment(a, on, acc, BLOCK, c)
        self.assertFalse(e["established"])
        self.assertLess(e["avg_span_s"], 80.0)

    def test_retry_trigger_includes_not_established(self):
        res = {"established": np.array([True, False, True, True]),
               "readout_fallback": np.array([False, False, True, False]),
               "period_s": np.array([40.0, 40.0, 40.0, np.nan])}
        self.assertEqual(min_needs_retry(res).tolist(), [False, True, True, True])


@unittest.skipUnless(HAVE_TORCH, "requires torch")
class TestMinBatchGating(unittest.TestCase):
    def test_average_starts_after_onset_and_continuation_keeps_state(self):
        import torch
        from cell.min_system import MinBatchGPU
        torch.manual_seed(0)
        mp = MinParams.from_params(load_params())
        crit = EstablishCriteria(settle_s=2.0)
        mb = MinBatchGPU(mp, [4.0, 4.0], dx=0.1, dt=1e-3, device="cpu", seed=3, crit=crit)
        mb.run(12.0, 6.0)
        self.assertEqual(mb.blk, 60)
        settle = int(round(crit.settle_s / 0.2))
        on = mb.onset_block.numpy(); accb = mb.acc_blocks.numpy()
        for i in range(2):
            expect = 0 if on[i] < 0 else max(0, 60 - (on[i] + settle))
            self.assertEqual(int(accb[i]), expect)
            if expect == 0:
                self.assertEqual(float(mb.acc_on[i].sum()), 0.0)
        self.assertGreater(float(mb.acc.sum()), 0.0)            # legacy fixed-burn-in average still runs
        res = mb.results()
        for k in ("established", "onset_s", "amp95", "period_s", "period_signflip_s", "site_phase_sync",
                  "readout_source", "avg_span_s"):
            self.assertIn(k, res)
        self.assertFalse(res["established"].any())               # 12 s cannot hold two 30 s periods
        sub = mb.take([1], seed=11)
        self.assertEqual(sub.blk, 60)
        self.assertTrue(torch.equal(sub.Md[0], mb.Md[1, : sub.N]))
        before = int(sub.acc_blocks[0]); started = bool(sub.acc_mask[0, 0] > 0)
        sub.run(2.0, 6.0)
        self.assertEqual(sub.blk, 70); self.assertEqual(len(sub.asym), 70)
        if started:
            self.assertEqual(int(sub.acc_blocks[0]), before + 10)
        cons = sub.results()["mind_conservation"]
        self.assertAlmostEqual(float(cons[0]), 1.0, places=6)


class TestReportAudit(unittest.TestCase):
    def test_not_established_division_still_fails_strict_m4(self):
        from cell.report import gate_m4
        with tempfile.TemporaryDirectory() as d:
            run = Path(d)
            with (run / "m4_divisions.jsonl").open("w") as fh:
                for gen in range(10):
                    for s in range(4):
                        bad = (gen == 3 and s == 0)
                        f = 0.65 if bad else 0.5
                        fh.write(json.dumps({"gen": gen, "slot": s, "was_ready": True, "volume_left_fraction": f,
                                             "site_argmin": f, "min_period_s": 40.0, "mind_conservation": 1.0,
                                             "doubling_s": 6300.0, "sa_v_at_division_um_inv": 12.0,
                                             "min_period_signflip_s": 8.0 if bad else 40.0,
                                             "min_established": not bad, "min_onset_s": None if bad else 30.0,
                                             "min_amp95": 0.03 if bad else 0.6, "min_avg_span_s": 150.0,
                                             "min_retry_kinds": "CCF" if bad else "", "min_retries": 3 if bad else 0,
                                             "min_readout_source": "legacy_burnin" if bad else "onset",
                                             "site_phase_sync_secondary": 0.5, "min_sync_cycles": 3}) + "\n")
            with (run / "m4_generations.jsonl").open("w") as fh:
                for gen in range(10):
                    fh.write(json.dumps({"gen": gen, "not_ready": 0, "nan_state": False, "dead": 0,
                                         "self_made_lipid_fraction_mean": 0.9, "max_closure": 0.0}) + "\n")
            g = gate_m4(run)
            self.assertEqual(g["status"], "FAIL")                     # no gate is loosened
            self.assertEqual(g["n_divisions_dev_gt_10pct"], 1)
            self.assertEqual(g["n_min_not_established_final"], 1)
            self.assertEqual(g["n_dev_gt_10pct_among_not_established"], 1)
            self.assertEqual(g["min_retry_kinds_counts"], {"CCF": 1, "none": 39})
            self.assertEqual(g["n_min_no_onset"], 1)
            self.assertIn("autocorrelation", g["min_period_basis"])


if __name__ == "__main__":
    unittest.main()
