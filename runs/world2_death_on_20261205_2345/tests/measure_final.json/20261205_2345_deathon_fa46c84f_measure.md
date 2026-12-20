# world2 量測 / measurement：20261205_2345_deathon_fa46c84f

- WHO：ALife Project - Andreeva (tools/world2_viewer/measure_run.py)　WHEN（UTC）：2026-12-05T16:48:34Z；釘選 pinned commit_seq 3661（state、metrics、events 同一上界）
- 狀態 status：STOPPED；科學狀態 scientific_status：UNASSESSED；scope：seeded saturating CAL growth; engineered division; uncoupled numeric environment；coupling：uncoupled_saturating
- 提交數 commits：3662；事件數 events：899 {'founder': 16, 'division': 198, 'division_parent_retired': 198, 'daughter_birth': 396, 'simulated_death': 91}
- 牆鐘區間 wall span：2026-12-05T15:45:57.750546Z → 2026-12-05T16:46:57.821416Z（3660.1 s）；模擬時間 sim：0.000 → 10.167 h；tick [0, 3660]

## 族群 / Population
- 起始 first alive 16；最終 final 123（growing 123, arrested 0）；最大 max 123

## 出生與死亡 / Births and deaths
- 創始 founders 16；子代出生 daughter births 396；分裂 divisions 198；親代退役 retired 198
- 生物死亡 biological death：未啟用 / disabled（GAP_DISABLED；帳本 ledger 0，不是量測到 0 / not a measured zero）
- 流出 outflow：未啟用 / disabled（ENG_DISABLED；帳本 ledger 0）
- 模擬死亡 simulated death（人工測試規則 ARTIFICIAL_TEST_RULE，不是生物學 / not biology；與分裂親代退役分開記帳 / separate from division retirement）：帳本 ledger 91（ARTIFICIAL_NOT_BIOLOGY）

## 步速 / Step rate
- 核心 steps_per_s：n=3660 mean 1.0 median 1.0 p5 1.0 p95 1.0 min 1.0 max 13.1
- 獨立核對 independent ticks / wall s（首末 commit 的 tick 差 ÷ wall_time 差）：1.00
- metrics commit_ms：median —（核心 v1 原子 metrics 內為 null）
- SQLite 提交耗時（commit_telemetry.jsonl，POSTCOMMIT_AUDIT_ONLY）：n=3662 median 27.49 ms p95 35.76 max 91.36

## 計數恆等式 / Count identities：違反 0 筆

## 抽樣時間序列 / Sampled series
| commit | sim h | wall UTC | alive | growing | arrested | births_total | divisions_total |
|---|---|---|---|---|---|---|---|
| 0 | 0.0 | 2026-12-05T15:45:57.750546Z | 16 | 16 | 0 | 0 | 0 |
| 152 | 0.4222 | 2026-12-05T15:48:28.829812Z | 20 | 20 | 0 | 8 | 4 |
| 304 | 0.8444 | 2026-12-05T15:51:00.824274Z | 20 | 20 | 0 | 10 | 5 |
| 456 | 1.2667 | 2026-12-05T15:53:32.826970Z | 23 | 23 | 0 | 18 | 9 |
| 608 | 1.6889 | 2026-12-05T15:56:04.828010Z | 26 | 26 | 0 | 30 | 15 |
| 760 | 2.1111 | 2026-12-05T15:58:36.830571Z | 29 | 29 | 0 | 40 | 20 |
| 912 | 2.5333 | 2026-12-05T16:01:08.830471Z | 28 | 28 | 0 | 46 | 23 |
| 1064 | 2.9556 | 2026-12-05T16:03:40.831137Z | 26 | 26 | 0 | 54 | 27 |
| 1216 | 3.3778 | 2026-12-05T16:06:12.831308Z | 31 | 31 | 0 | 66 | 33 |
| 1368 | 3.8 | 2026-12-05T16:08:44.831896Z | 33 | 33 | 0 | 76 | 38 |
| 1520 | 4.2222 | 2026-12-05T16:11:16.832110Z | 36 | 36 | 0 | 86 | 43 |
| 1672 | 4.6444 | 2026-12-05T16:13:48.829468Z | 34 | 34 | 0 | 92 | 46 |
| 1824 | 5.0667 | 2026-12-05T16:16:20.835197Z | 43 | 43 | 0 | 116 | 58 |
| 1976 | 5.4889 | 2026-12-05T16:18:52.832422Z | 40 | 40 | 0 | 126 | 63 |
| 2128 | 5.9111 | 2026-12-05T16:21:24.828058Z | 43 | 43 | 0 | 136 | 68 |
| 2280 | 6.3333 | 2026-12-05T16:23:56.828685Z | 43 | 43 | 0 | 144 | 72 |
| 2432 | 6.7556 | 2026-12-05T16:26:28.839427Z | 50 | 50 | 0 | 170 | 85 |
| 2584 | 7.1778 | 2026-12-05T16:29:00.828042Z | 57 | 57 | 0 | 188 | 94 |
| 2736 | 7.6 | 2026-12-05T16:31:32.835895Z | 64 | 64 | 0 | 208 | 104 |
| 2888 | 8.0222 | 2026-12-05T16:34:04.833811Z | 65 | 65 | 0 | 218 | 109 |
| 3040 | 8.4444 | 2026-12-05T16:36:36.832894Z | 79 | 79 | 0 | 258 | 129 |
| 3192 | 8.8667 | 2026-12-05T16:39:08.836335Z | 87 | 87 | 0 | 288 | 144 |
| 3344 | 9.2889 | 2026-12-05T16:41:40.840871Z | 96 | 96 | 0 | 312 | 156 |
| 3496 | 9.7111 | 2026-12-05T16:44:12.837662Z | 99 | 99 | 0 | 332 | 166 |
| 3648 | 10.1333 | 2026-12-05T16:46:44.842307Z | 113 | 113 | 0 | 374 | 187 |
| 3661 | 10.1667 | 2026-12-05T16:46:57.821416Z | 123 | 123 | 0 | 396 | 198 |
