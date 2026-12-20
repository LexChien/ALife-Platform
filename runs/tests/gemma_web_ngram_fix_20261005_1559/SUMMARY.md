# gemma_web n-gram filter fix verification — raw test run 2026-10-05 15:59–16:00 (Asia/Taipei)

- Fix under test: commit `dd1b1ae` (LexChien/ALife-Platform). Mac HEAD == origin/main == `dd1b1ae`.
- Cross-ref FAIL: `runs/tests/gemma_web_crash_fix_20261005_1459/SUMMARY.md` row 4b (periods only 4/6/12 collapsed).
- Harness: `tools/test_gemma_web_concurrency.py` (updated period sweep 4..64 in same commit).
- Live server: gemma_web PID **76452** (tmux `gemma_web`, restarted after deploy), 127.0.0.1:8080.
- Every check has raw logs in this folder.

## Results / 結果

| # | Check | Result | Measured numbers | Raw files |
|---|---|---|---|---|
| 1a | Mac targeted `tests.test_whisper_repetition_guard` | **PASS** | Ran **13** in 0.038 s · OK | (unittest console) |
| 1b | Ubuntu full `env -u LD_LIBRARY_PATH ./tools/run_tests.sh` | **PASS** | Ran **282** tests in 33.009 s · **OK (skipped=9)** · HEAD `dd1b1ae` | ubuntu via machineId |
| 2 | `collapse_repeated_ngrams` synthetic (defaults min_period=4..max_period=64) | **PASS** | zh 17-char ×40: **704→41**; en 24-char ×30: **751→55**; normal unchanged 246→246; huge 50k capped →5; period sweep 4..64 collapsed **all 61** periods; not collapsed=[] | `ngram.log`, `ngram.json` |
| 3 | Timing on 4000-char no-repeat input | **PASS** | worst-case mean **175.41 ms** · p50 179.46 · max 213.33 (O(n·max_period), n≤4000) | `timing_4000.json` |
| 4 | Endpoints after restart | **PASS** | codes={'/': 200, '/api/health': 200, '/avatar.jpg': 200, '/generated_video-3.mp4': 200, '/mic_check': 200}; tmux=True; pid=76452 expect=76452 | `endpoints.*` |
| 5 | Live `/api/transcribe` short normal clip (Meijia) | **PASS** | audio 56.64 s → HTTP 200, wall **15.212 s**, transcript 242 vs source 246 (ratio 0.984), max 8-gram run=1; PID 76452→76452 | `transcribe.*` |
| 6 | 2-concurrent `/api/voice_chat` smoke (+1 chat) | **PASS** | voice **2/2**, chat **1/1**; PID 76452→76452 unchanged; new python*.ips: **0** | `stress.*` |
| 7 | End state | **PASS** | PID=76452 / pid_end=76452; ips_before=6→ips_after=6 ips count; new_ips empty=True; media hashes:
```
afa001b33a616e1bd64e5e9606d77849cf67700295bfdd47ada62cc49b25176d  web/gemma_chat/avatar.jpg
4635265b7d8dcae52e1892b4903465ee9ea45b1fdc06d77cc44aa3fc71e81daf  web/gemma_chat/generated_video-3.mp4
afa001b33a616e1bd64e5e9606d77849cf67700295bfdd47ada62cc49b25176d  web/gemma_chat/avatar.jpg
4635265b7d8dcae52e1892b4903465ee9ea45b1fdc06d77cc44aa3fc71e81daf  web/gemma_chat/generated_video-3.mp4
``` | `pid_*.txt`, `ips_*.txt`, `media_hashes.txt`, `new_ips.txt` |

## Notes / 注意
1. Stress `--rounds 2` = one round at concurrency 2 (harness treats the value as a concurrency list).
2. Protected peers (deepread0/1, deepread_llm, gemma_llm, v6guard) left untouched; still alive at restart verification.
3. Prior FAIL evidence retained at `runs/tests/gemma_web_crash_fix_20261005_1459/` (not rewritten).

## Not measured / 未量測
- Mac full unit suite (only whisper_repetition_guard + prior 4-module set during development).
- Incident-grade real-audio Whisper hallucination (synthetic loops + clean speech only).
