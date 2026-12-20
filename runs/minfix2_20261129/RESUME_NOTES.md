# RESUME_NOTES minfix2 20261129
- 12:28 backup done (Lex 12:27 "調整參數 給我重跑")
- 12:37 probe_continuation (gen0 replay, Jetson, lock taken+released): persistent failures after C1-C3 = ~28 never-onset + ~26 sub-threshold amp95 0.16-0.19 with clear period ~33 s; extensions don't rescue them. In 220 s ok cells have p50 3.56 periods -> 4-period rule needs a longer first window.
- 12:40 params edited (window 300, avg_periods 4, continue 4 x extend 180, reseed 1020, max_attempts 5, amp kept 0.2); code: min_attempt_plan in min_system.py, experiments.py uses it; tests: new tests/test_min_param_tuning_20261129.py (6), updated test_established_oscillation to 300 s
- 12:3x tests: Mac ./tools/run_tests.sh 361 OK (skipped 2); Jetson 361 OK (skipped 9, 83.4 s); Jetson venv cell_sim 5 modules 62 OK (53.4 s). code_changes.patch (5 files, +103/-19 lines). report.py unchanged.
- 12:45 deploy: 5 files sha256 match; full code tree 93 files match. Board idle (no lock, no run_cell/supervisor; a grok-bot process uses ~1 core, not mine, untouched).
- 12:45 LAUNCHED runs/cell_sim/20261129_1245 via runs/minfix2_20261129/launch.sh; lock taken. PIDs: supervisor 59183, tegrastats 59182, rss 59236, finisher 59239 (removes lock when supervisor exits).
- ETA (estimate before data): first pass 300 s at 1024 cells ~346 s wall (probe: 220 s -> 253.8 s), extensions ~4 x 60 s, re-seed 1020 s on ~50 cells ~350 s -> ~900-950 s per generation x 12 = ~3.0-3.2 h for M4; whole run ~3.3 h -> about 16:00-16:15 Asia/Taipei. Will refine from m4_generations.jsonl.
## Next
1. Monitor PROGRESS.md / m4_generations.jsonl; refine ETA.
2. When stage_m4.done: gate_m4 read-only + compare vs 20261128_2120 and 20261129_0941 (runs/minfix_20261129/m4_compare.py).
3. Log log/2026-11-29/min_param_tuning_m4_rerun2.md, INDEX, WORKLOG (135 -> 136), STATUS; sync + sha256.
- 16:05 pulled run dir + minfix2 Jetson->Mac; next: write log
- 16:06 log written; next: indexes + sync
- 16:07 indexes appended (136 entries); next: sync + sha256
- 16:07 all synced + sha256 verified; log section 3 appended; DONE except final report
