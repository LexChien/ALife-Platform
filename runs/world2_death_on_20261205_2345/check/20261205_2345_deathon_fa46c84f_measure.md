# world2 量測 / measurement：20261205_2345_deathon_fa46c84f

- WHO：ALife Project - Andreeva (tools/world2_viewer/measure_run.py)　WHEN（UTC）：2026-12-05T15:51:35Z；釘選 pinned commit_seq 338（state、metrics、events 同一上界）
- 狀態 status：RUNNING；科學狀態 scientific_status：UNASSESSED；scope：seeded saturating CAL growth; engineered division; uncoupled numeric environment；coupling：uncoupled_saturating
- 提交數 commits：339；事件數 events：41 {'founder': 16, 'division': 6, 'division_parent_retired': 6, 'daughter_birth': 12, 'simulated_death': 1}
- 牆鐘區間 wall span：2026-12-05T15:45:57.750546Z → 2026-12-05T15:51:34.830256Z（337.1 s）；模擬時間 sim：0.000 → 0.939 h；tick [0, 338]

## 族群 / Population
- 起始 first alive 16；最終 final 21（growing 21, arrested 0）；最大 max 21

## 出生與死亡 / Births and deaths
- 創始 founders 16；子代出生 daughter births 12；分裂 divisions 6；親代退役 retired 6
- 生物死亡 biological death：未啟用 / disabled（GAP_DISABLED；帳本 ledger 0，不是量測到 0 / not a measured zero）
- 流出 outflow：未啟用 / disabled（ENG_DISABLED；帳本 ledger 0）
- 模擬死亡 simulated death（人工測試規則 ARTIFICIAL_TEST_RULE，不是生物學 / not biology；與分裂親代退役分開記帳 / separate from division retirement）：帳本 ledger 1（ARTIFICIAL_NOT_BIOLOGY）

## 步速 / Step rate
- 核心 steps_per_s：n=338 mean 1.0 median 1.0 p5 1.0 p95 1.0 min 1.0 max 13.1
- 獨立核對 independent ticks / wall s（首末 commit 的 tick 差 ÷ wall_time 差）：1.00
- metrics commit_ms：median —（核心 v1 原子 metrics 內為 null）
- SQLite 提交耗時（commit_telemetry.jsonl，POSTCOMMIT_AUDIT_ONLY）：n=339 median 27.04 ms p95 34.54 max 42.43

## 計數恆等式 / Count identities：違反 0 筆

## 抽樣時間序列 / Sampled series
| commit | sim h | wall UTC | alive | growing | arrested | births_total | divisions_total |
|---|---|---|---|---|---|---|---|
| 0 | 0.0 | 2026-12-05T15:45:57.750546Z | 16 | 16 | 0 | 0 | 0 |
| 14 | 0.0389 | 2026-12-05T15:46:10.829921Z | 16 | 16 | 0 | 0 | 0 |
| 28 | 0.0778 | 2026-12-05T15:46:24.825556Z | 18 | 18 | 0 | 4 | 2 |
| 42 | 0.1167 | 2026-12-05T15:46:38.829664Z | 18 | 18 | 0 | 4 | 2 |
| 56 | 0.1556 | 2026-12-05T15:46:52.829758Z | 18 | 18 | 0 | 4 | 2 |
| 70 | 0.1944 | 2026-12-05T15:47:06.829928Z | 19 | 19 | 0 | 6 | 3 |
| 84 | 0.2333 | 2026-12-05T15:47:20.830005Z | 19 | 19 | 0 | 6 | 3 |
| 98 | 0.2722 | 2026-12-05T15:47:34.830000Z | 19 | 19 | 0 | 6 | 3 |
| 112 | 0.3111 | 2026-12-05T15:47:48.829094Z | 19 | 19 | 0 | 6 | 3 |
| 126 | 0.35 | 2026-12-05T15:48:02.830112Z | 19 | 19 | 0 | 6 | 3 |
| 140 | 0.3889 | 2026-12-05T15:48:16.830008Z | 19 | 19 | 0 | 6 | 3 |
| 154 | 0.4278 | 2026-12-05T15:48:30.836721Z | 20 | 20 | 0 | 8 | 4 |
| 168 | 0.4667 | 2026-12-05T15:48:44.830660Z | 20 | 20 | 0 | 8 | 4 |
| 182 | 0.5056 | 2026-12-05T15:48:58.830250Z | 19 | 19 | 0 | 8 | 4 |
| 196 | 0.5444 | 2026-12-05T15:49:12.829205Z | 19 | 19 | 0 | 8 | 4 |
| 210 | 0.5833 | 2026-12-05T15:49:26.830402Z | 19 | 19 | 0 | 8 | 4 |
| 224 | 0.6222 | 2026-12-05T15:49:40.830025Z | 19 | 19 | 0 | 8 | 4 |
| 238 | 0.6611 | 2026-12-05T15:49:54.830014Z | 19 | 19 | 0 | 8 | 4 |
| 252 | 0.7 | 2026-12-05T15:50:08.828564Z | 20 | 20 | 0 | 10 | 5 |
| 266 | 0.7389 | 2026-12-05T15:50:22.829796Z | 20 | 20 | 0 | 10 | 5 |
| 280 | 0.7778 | 2026-12-05T15:50:36.830048Z | 20 | 20 | 0 | 10 | 5 |
| 294 | 0.8167 | 2026-12-05T15:50:50.830141Z | 20 | 20 | 0 | 10 | 5 |
| 308 | 0.8556 | 2026-12-05T15:51:04.830240Z | 21 | 21 | 0 | 12 | 6 |
| 322 | 0.8944 | 2026-12-05T15:51:18.829150Z | 21 | 21 | 0 | 12 | 6 |
| 336 | 0.9333 | 2026-12-05T15:51:32.830286Z | 21 | 21 | 0 | 12 | 6 |
| 338 | 0.9389 | 2026-12-05T15:51:34.830256Z | 21 | 21 | 0 | 12 | 6 |
