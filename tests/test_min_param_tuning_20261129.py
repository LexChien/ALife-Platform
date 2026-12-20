"""Tests for the 2026-11-29 12:40 Min parameter tuning (Lex 12:27 Asia/Taipei "調整參數 給我重跑").

ZH：平均至少 4 個自相關週期；未滿 4 週期先接續同一模擬（最多 4 次 × 180 s），最後才換 seed 重跑 1,020 s；
第一段 300 s；振幅門檻維持 0.2（不放寬）；每項改動都在參數檔標 ASSUMED 與理由；最差情況預算足夠。
EN: the average must span >= 4 autocorrelation periods; a cell short of 4 periods is first continued (up to
4 x 180 s) and only then re-seeded once for 1,020 s; first pass 300 s; amplitude threshold stays 0.2 (not
loosened); every change is marked ASSUMED with its rationale; the worst-case budget suffices.

Author / 作者: Grok Bot ALife Project - Andreeva, 2026-11-29 (Asia/Taipei).
"""
import unittest

import numpy as np

from cell.min_system import EstablishCriteria, establishment, min_attempt_plan
from cell.params import load_params

BLOCK = 0.2
WORST_ONSET_0941_S = 498.4   # max onset in runs/cell_sim/20261129_0941/m4_divisions.jsonl


def _sine(onset_s, period_s, amp, total_s):
    t = np.arange(int(total_s / BLOCK)) * BLOCK
    return np.where(t >= onset_s, amp * np.sin(2 * np.pi * (t - onset_s) / period_s), 0.0)


def _acc_blocks(total_s, onset_s, crit):
    return max(0, int(round((total_s - onset_s - crit.settle_s) / BLOCK)))


class TestMinParamTuning(unittest.TestCase):
    def setUp(self):
        self.p = load_params(); self.c = EstablishCriteria.from_params(self.p)

    def test_values_and_assumed_sources(self):
        p = self.p
        self.assertEqual(self.c.min_avg_periods, 4.0)
        self.assertEqual(EstablishCriteria().min_avg_periods, 4.0)
        self.assertEqual(p["min_window_s"], 300.0)
        self.assertEqual(p["min_establish_amp_frac"], 0.2)            # kept, never loosened
        for k in ("min_window_s", "min_establish_avg_periods", "min_establish_max_attempts",
                  "min_establish_continue_attempts", "min_establish_extend_s", "min_establish_reseed_s",
                  "min_establish_amp_frac"):
            self.assertIn("ASSUMED", p.source(k), k)
            self.assertIn("2026-11-29", p.source(k), k)

    def test_attempt_plan_extends_before_reseeding(self):
        self.assertEqual(min_attempt_plan(self.p), [("C", 180.0)] * 4 + [("F", 1020.0)])

    def test_worst_case_budget_covers_four_longest_periods(self):
        p = self.p
        chain = p["min_window_s"] + sum(s for k, s in min_attempt_plan(p) if k == "C")
        need = WORST_ONSET_0941_S + self.c.settle_s + self.c.min_avg_periods * self.c.period_hi_s
        self.assertGreaterEqual(chain, need)
        self.assertGreaterEqual(p["min_establish_reseed_s"], need)

    def test_three_and_a_half_periods_is_unfinished_four_is_done(self):
        c = self.c
        for total, ok in ((50 + 40 + 3.5 * 40, False), (50 + 40 + 4.2 * 40, True)):
            a = _sine(50.0, 40.0, 0.5, total)
            e = establishment(a, int(round(50.0 / BLOCK)), _acc_blocks(total, 50.0, c), BLOCK, c)
            self.assertEqual(e["established"], ok, (total, e))

    def test_late_onset_finishes_within_the_extension_chain(self):
        c = self.c; total = self.p["min_window_s"] + 4 * self.p["min_establish_extend_s"]
        a = _sine(WORST_ONSET_0941_S, 52.4, 0.5, total)   # 52.4 s = longest established period in 0941
        e = establishment(a, int(round(WORST_ONSET_0941_S / BLOCK)), _acc_blocks(total, WORST_ONSET_0941_S, c), BLOCK, c)
        self.assertTrue(e["established"], e)

    def test_sub_threshold_amplitude_still_fails(self):
        c = self.c; total = 600.0
        a = _sine(20.0, 34.0, 0.19, total)
        e = establishment(a, int(round(20.0 / BLOCK)), _acc_blocks(total, 20.0, c), BLOCK, c)
        self.assertFalse(e["established"], e)


if __name__ == "__main__":
    unittest.main()
