# PROGRESS — Plan 44 M4–M7 + Plan 45（Jetson, CPU+GPU）

作者 / Author: Grok Bot ALife Project - Andreeva；本檔由 tools/run_cell_m4_m7.py 自動改寫 / rewritten automatically.

- 最後更新 / Last update: 2026-11-23 05:14:26 Asia/Taipei
- 目前階段 / Current stage: M6 — evolution: min generations 110.0/2000
- 本階段完成度 / Stage progress: 5.5%
- GPU 階段完成 / GPU stages done: 6/7 (min_validation, fullload_v2, dt_validation, m4, p8, p7)
- CPU（M5 譜系 + filler）/ CPU (M5 lineage + filler): filler trees so far: 55
- 錯誤 / Errors: 0 none

| 階段 / Stage | 完成度 / Progress | 說明 / Note | 更新 / Updated |
|---|---|---|---|
| min_validation | 100.0% | done in 97 s | 2026-11-23 03:42:26 |
| fullload_v2 | 100.0% | done in 59 s | 2026-11-23 03:43:25 |
| dt_validation | 100.0% | done in 9 s | 2026-11-23 03:43:35 |
| m4 | 100.0% | done in 4552 s | 2026-11-23 04:59:26 |
| p8 | 100.0% | done in 31 s | 2026-11-23 04:59:58 |
| p7 | 100.0% | done in 41 s | 2026-11-23 05:00:38 |
| m6 | 0.0% | started | 2026-11-23 05:00:38 |
| m5_cpu | 100.0% | 192/192 founder trees (depth 5) | 2026-11-23 04:59:26 |
| report | 0% | 尚未開始 / not started | - |


## 已停止 / STOPPED 2026-11-23 05:15:24 Asia/Taipei

ZH：M6 進行中被 Andreeva 停止。根因：分裂規則「面積達出生面積 2 倍」在 dt=10 s 下有大小棘輪，M6 無突變祖先族群倍增 30 代內 6,315→6,383 s。已改 adder 規則，新 run 取代本 run 的全部階段。M4/M5/P7/P8 的結果保留在本資料夾供比較。
EN: Stopped by Andreeva during M6. Root cause: the division rule "area reaches 2x birth area" ratchets cell size at dt=10 s; the mu=0 ancestral M6 doubling drifted 6,315->6,383 s in 30 generations. Fixed with the adder rule; a new run supersedes every stage of this one. M4/M5/P7/P8 results stay in this folder for comparison.
