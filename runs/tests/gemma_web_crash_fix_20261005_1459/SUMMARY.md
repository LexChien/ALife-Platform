# gemma_web crash-fix verification — raw test run 2026-10-05 14:57–15:12 (Asia/Taipei)

- Fix under test: commits `5c533d3` + `f8bd8e0` (LexChien/ALife-Platform). Code under test at HEAD `f8bd8e0` on both machines during all runs.
- Harness: `tools/test_gemma_web_concurrency.py` (committed afterwards as `84e8bb8`; sha256 `f71430eb…7c18`, identical file used for every run here except the first, superseded `ngram` run — see note 3).
- Mac: MacBookPro (M1 Pro, macOS 15.3.1, Python 3.14.0 venv). Ubuntu: Jetson `ubuntu` (aarch64, Python 3.10 venv).
- Live server: gemma_web PID **31683** (tmux `gemma_web`, started 13:08:52), 127.0.0.1:8080, config `digiclone_jarvis.yaml`, memory embedding BAAI/bge-m3 on **mps**.
- Every check has raw logs in this folder (`*.log` = human-readable with timestamps, `*.json` = full machine-readable records, `*_stdout_stderr.log` = full process output with rc).

## Results / 結果

| # | Check | Result | Measured numbers | Raw files |
|---|---|---|---|---|
| 1a | Ubuntu full unit suite (`env -u LD_LIBRARY_PATH ./tools/run_tests.sh -v`) | **PASS** | Ran **273** tests in 32.658 s · **OK (skipped=9)** · 264 `ok` lines · rc=0 · 14:57–14:58 | `ubuntu/ubuntu_full_unittest.log` |
| 1b | Ubuntu targeted (mlx_worker, whisper_repetition_guard, memory_embeddings, clone_profiles) via run_tests.sh `-p` | **PASS** | 2+4+5+12 = **23** run · **20 ok, 3 skipped** (MultilingualMemoryTests: no sentence-transformers/chromadb on Ubuntu) · ConcurrentEncodeLockTests ok | `ubuntu/ubuntu_targeted_unittest.log` |
| 1c | Mac targeted (same 4 modules, `.venv/bin/python -m unittest -v`) | **PASS** | Ran **23** in 8.204 s · **OK, 0 skipped** (the 3 real sentence-transformers tests run on Mac) | `mac_targeted_unittest.log` |
| 2a | Real-model concurrency stress vs running gemma_web | **PASS** | 5 rounds, concurrency 2,3,4,4,3 + 1 `/api/chat` per round → **voice 16/16** HTTP 200 ok=True, **chat 5/5**; PID **31683 → 31683**; new python*.ips: **0**. voice `prep_retrieve_s` min 0.242 / mean **0.300** / p95 0.351 / max 0.429; `stt_s` min 1.927 / mean **4.734** / p95 8.369 / max 8.554; `total_s` min 13.154 / mean **16.366** / p95 18.942 / max 20.429; chat `total_s` mean 21.306 (13.783–26.722); round wall 18.194 / 19.328 / 23.769 / 23.277 / 27.145 s; 16/16 transcripts match the spoken prompt (only 臺/台, 選單/菜單 zh-TW normalisation) | `stress.log`, `stress.json`, `stress_wavs/` |
| 2b | Separate-process MPS embedding hammer (bge-m3, 8 threads × 25 = 200 `_encode`, timed `_ENCODE_LOCK`) | **PASS** | 200/200 calls, **0 errors**, **0 vectors** with cos < 0.999 vs single-thread reference, no crash; load 14.841 s; wall 16.209 s (12.34 calls/s); serial per call mean 0.0663 s (p95 0.1142); **lock wait mean 0.558 s, p50 0.441, p95 1.084, max 1.154 s**; lock hold mean 0.081 s (p95 0.169); concurrent per-call latency mean 0.639 s (p95 1.227) | `embed.log`, `embed.json` |
| 3 | Profile switch digiclone → yaying → digiclone | **PASS** | start = digiclone (ack ready). yaying: HTTP 200, **return 0.002 s**, ack regenerating → ready at **106.6 s**. digiclone: HTTP 200, **return 0.002 s**, ready at **1.01 s**. End = digiclone, ack ready, PID unchanged (poll interval 1 s) | `profile.log`, `profile.json` |
| 4a | Long-audio `/api/transcribe` (varied zh-TW text, Meijia voice) | **PASS** | 56.64 s audio → HTTP 200, wall **14.64 s**, transcript **242** chars vs 246 source (0.984), max repeated 8-gram run = 1. 2nd run at `say -r 120`: **73.57 s** audio → wall **18.457 s**, **258** chars (1.049), run = 1. PID unchanged, 0 new .ips | `transcribe.*`, `transcribe_rate120/` |
| 4b | `collapse_repeated_ngrams` on synthetic hallucination strings (production defaults ngram=12, min_repeats=3) | **FAIL (finding)** | normal text unchanged ✔; 50 000-char string capped to 17 ✔; **17-char zh loop ×40: 704 → 704 chars (not collapsed)**; **24-char en loop ×30: 751 → 751 (not collapsed)**. Period sweep 4..32: only periods **4, 6, 12** collapse (periods dividing 12). The existing unit test passes only because it calls `ngram=len(unit)`. Upload and stream STT both call it with defaults, so real loops of other lengths are only limited by the 4000-char cap | `ngram.log`, `ngram.json` |
| 5 | End state | **PASS** | tmux `gemma_web` present; HTTP **200** for `/`, `/api/health`, `/avatar.jpg`, `/generated_video-3.mp4`, `/mic_check`; avatar.jpg sha256 `afa001b3…176d` ✔, generated_video-3.mp4 `4635265b…1daf` ✔; PID 31683 unchanged (elapsed 02:02:34 at 15:11); deepread0 (12925) / deepread1 (12927) python alive; deepread_llm llama-server 12894 :8092 /health 200; gemma_llm 12045 :8091 /health 200; v6guard memguard 13671 alive; `gemma_web_exits.log` still 12 lines, last exit 2026-10-05 12:33:55 (none after 13:08); python*.ips since 14:59:19: none | `final_checks.log`, `endpoints.*` |

## Notes / 注意
1. **Stress attempt 1 aborted (not counted):** started 15:01:57 with `nohup` from the agent shell; the client process was killed when the launching shell returned (~15:02). The server did complete that round's 2 voice + 1 chat (sessions `stress-1791183717-r1-*` written 15:02). Re-run in the foreground at 15:06:00 → the numbers above. Log kept: `stress_attempt1_*`.
2. **Ubuntu targeted attempt 1 invalid (not counted):** called `.venv/bin/python` directly without run_tests.sh's cusparseLt `LD_LIBRARY_PATH` → torch ImportError in 3 modules (`ubuntu/ubuntu_targeted_unittest_attempt1_INVALID_no_cusparselt_path.log`). Re-run through run_tests.sh → row 1b.
3. The first `ngram` run (15:00:27, before the period sweep was added) gave the same 4 check results; its log was replaced by the 15:00:59 run.
4. Memory: before 55 % free, swap 14.05/15.36 GB; after 52 % free, swap 15.04/16.38 GB (macOS grew the swap file by 1 GB during the run).

## Not measured / 未量測
- Lock wait **inside live gemma_web** (no counter in the server); only the synthetic separate-process worst case (8 saturated threads) in 2b. Live `prep_retrieve_s` (encode + lock wait + Chroma query) mean 0.300 s.
- Before-fix latency baseline (none exists).
- Deliberate no-lock MPS crash reproduction (not run on purpose; it would crash a process and add .ips files).
- Incident-grade Whisper hallucination on real audio (original audio not kept); 4a used clean speech, so it shows no spurious repetition but does not exercise the anti-repetition path.
- `/api/health` responsiveness while yaying ack regenerated for 106.6 s (not polled).
- Mac full unit suite (only the 4 targeted modules were run on Mac).
