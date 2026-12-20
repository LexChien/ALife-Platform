# world2 量測 / measurement：20261206_0054_deathon5e6_79f8ebd8

- WHO：ALife Project - Andreeva (tools/world2_viewer/measure_run.py)　WHEN（UTC）：2026-12-05T17:58:42Z；釘選 pinned commit_seq 3661（state、metrics、events 同一上界）
- 狀態 status：STOPPED；科學狀態 scientific_status：UNASSESSED；scope：seeded saturating CAL growth; engineered division; uncoupled numeric environment；coupling：uncoupled_saturating
- 提交數 commits：3662；事件數 events：3139 {'founder': 16, 'division': 772, 'division_parent_retired': 772, 'daughter_birth': 1544, 'simulated_death': 35}
- 牆鐘區間 wall span：2026-12-05T16:54:51.554494Z → 2026-12-05T17:55:51.628531Z（3660.1 s）；模擬時間 sim：0.000 → 10.167 h；tick [0, 3660]

## 族群 / Population
- 起始 first alive 16；最終 final 753（growing 753, arrested 0）；最大 max 753

## 出生與死亡 / Births and deaths
- 創始 founders 16；子代出生 daughter births 1544；分裂 divisions 772；親代退役 retired 772
- 生物死亡 biological death：未啟用 / disabled（GAP_DISABLED；帳本 ledger 0，不是量測到 0 / not a measured zero）
- 流出 outflow：未啟用 / disabled（ENG_DISABLED；帳本 ledger 0）
- 模擬死亡 simulated death（人工測試規則 ARTIFICIAL_TEST_RULE，不是生物學 / not biology；與分裂親代退役分開記帳 / separate from division retirement）：帳本 ledger 35（ARTIFICIAL_NOT_BIOLOGY）

## 步速 / Step rate
- 核心 steps_per_s：n=3660 mean 1.0 median 1.0 p5 1.0 p95 1.0 min 0.9 max 14.4
- 獨立核對 independent ticks / wall s（首末 commit 的 tick 差 ÷ wall_time 差）：1.00
- metrics commit_ms：median —（核心 v1 原子 metrics 內為 null）
- SQLite 提交耗時（commit_telemetry.jsonl，POSTCOMMIT_AUDIT_ONLY）：n=3662 median 31.29 ms p95 52.32 max 102.47

## 計數恆等式 / Count identities：違反 0 筆

## 抽樣時間序列 / Sampled series
| commit | sim h | wall UTC | alive | growing | arrested | births_total | divisions_total |
|---|---|---|---|---|---|---|---|
| 0 | 0.0 | 2026-12-05T16:54:51.554494Z | 16 | 16 | 0 | 0 | 0 |
| 152 | 0.4222 | 2026-12-05T16:57:22.622588Z | 20 | 20 | 0 | 8 | 4 |
| 304 | 0.8444 | 2026-12-05T16:59:54.623894Z | 21 | 21 | 0 | 10 | 5 |
| 456 | 1.2667 | 2026-12-05T17:02:26.623312Z | 26 | 26 | 0 | 20 | 10 |
| 608 | 1.6889 | 2026-12-05T17:04:58.626818Z | 31 | 31 | 0 | 32 | 16 |
| 760 | 2.1111 | 2026-12-05T17:07:30.629538Z | 37 | 37 | 0 | 44 | 22 |
| 912 | 2.5333 | 2026-12-05T17:10:02.623983Z | 41 | 41 | 0 | 52 | 26 |
| 1064 | 2.9556 | 2026-12-05T17:12:34.632628Z | 49 | 49 | 0 | 68 | 34 |
| 1216 | 3.3778 | 2026-12-05T17:15:06.630133Z | 55 | 55 | 0 | 82 | 41 |
| 1368 | 3.8 | 2026-12-05T17:17:38.631539Z | 72 | 72 | 0 | 116 | 58 |
| 1520 | 4.2222 | 2026-12-05T17:20:10.634751Z | 79 | 79 | 0 | 132 | 66 |
| 1672 | 4.6444 | 2026-12-05T17:22:42.633798Z | 90 | 90 | 0 | 154 | 77 |
| 1824 | 5.0667 | 2026-12-05T17:25:14.634743Z | 108 | 108 | 0 | 190 | 95 |
| 1976 | 5.4889 | 2026-12-05T17:27:46.640464Z | 140 | 140 | 0 | 258 | 129 |
| 2128 | 5.9111 | 2026-12-05T17:30:18.645464Z | 147 | 147 | 0 | 274 | 137 |
| 2280 | 6.3333 | 2026-12-05T17:32:50.641119Z | 176 | 176 | 0 | 332 | 166 |
| 2432 | 6.7556 | 2026-12-05T17:35:22.639310Z | 201 | 201 | 0 | 386 | 193 |
| 2584 | 7.1778 | 2026-12-05T17:37:54.646515Z | 262 | 262 | 0 | 512 | 256 |
| 2736 | 7.6 | 2026-12-05T17:40:26.640746Z | 286 | 286 | 0 | 564 | 282 |
| 2888 | 8.0222 | 2026-12-05T17:42:58.645590Z | 343 | 343 | 0 | 680 | 340 |
| 3040 | 8.4444 | 2026-12-05T17:45:30.654056Z | 390 | 390 | 0 | 778 | 389 |
| 3192 | 8.8667 | 2026-12-05T17:48:02.656108Z | 511 | 511 | 0 | 1026 | 513 |
| 3344 | 9.2889 | 2026-12-05T17:50:34.652852Z | 553 | 553 | 0 | 1128 | 564 |
| 3496 | 9.7111 | 2026-12-05T17:53:06.660919Z | 663 | 663 | 0 | 1358 | 679 |
| 3648 | 10.1333 | 2026-12-05T17:55:38.665889Z | 729 | 729 | 0 | 1494 | 747 |
| 3661 | 10.1667 | 2026-12-05T17:55:51.628531Z | 753 | 753 | 0 | 1544 | 772 |
