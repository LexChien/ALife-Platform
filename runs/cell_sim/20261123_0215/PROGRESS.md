# PROGRESS — Plan 44 M4–M7 + Plan 45（Jetson, CPU+GPU）

作者 / Author: Grok Bot ALife Project - Andreeva；本檔由 tools/run_cell_m4_m7.py 自動改寫 / rewritten automatically.

- 最後更新 / Last update: 2026-11-23 03:34:01 Asia/Taipei
- 目前階段 / Current stage: M4 — generation 4/12, not_ready=0
- 本階段完成度 / Stage progress: 33.3%
- GPU 階段完成 / GPU stages done: 3/7 (min_validation, fullload_v2, dt_validation)
- CPU（M5 譜系 + filler）/ CPU (M5 lineage + filler): 15/192 founder trees (depth 5)
- 錯誤 / Errors: 1
  - 2026-11-23 03:09:51 M4 attempt 1 stopped by Andreeva at generation 2: one lineage (slot 435) kept a 3.3% minicell after a failed Min readout (no oscillation in the 220 s window, argmin fallback at the pole) and died. Root cause fixed in cell/experiments.py (re-simulate non-oscillating cells with a longer window, up to 3 retries); M4 and M5 restarted. Attempt-1 data kept in attempt1_m4_minicell_death/.

| 階段 / Stage | 完成度 / Progress | 說明 / Note | 更新 / Updated |
|---|---|---|---|
| min_validation | 100.0% | done in 104 s | 2026-11-23 02:53:53 |
| fullload_v2 | 100.0% | done in 58 s | 2026-11-23 02:54:51 |
| dt_validation | 100.0% | done in 9 s | 2026-11-23 02:55:00 |
| m4 | 0.0% | started | 2026-11-23 03:09:51 |
| p8 | 0% | 尚未開始 / not started | - |
| p7 | 0% | 尚未開始 / not started | - |
| m6 | 0% | 尚未開始 / not started | - |
| m5_cpu | 7.8% | 15/192 founder trees (depth 5) | 2026-11-23 03:34:01 |
| report | 0% | 尚未開始 / not started | - |


## 已停止 / STOPPED 2026-11-23 03:36:24 Asia/Taipei

ZH：此 run 已被 Andreeva 停止並由新 run 取代。根因：腺苷酸池（ATP+ADP）每次分裂被減半且沒有再合成，譜系每代變慢（M4 第 0/1/2 代 6420/9240/11760 s）。
EN: Stopped by Andreeva and superseded by a new run. Root cause: the adenylate pool (ATP+ADP) is halved at every division and never re-made, so lineages slow every generation (M4 gen 0/1/2 = 6420/9240/11760 s).
