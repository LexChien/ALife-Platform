# 工作紀錄索引 / Worklog index

更新／Updated: 2026-10-02（Asia/Taipei）；2026-10-02 新增 18 筆（Plan 37 14 筆、Plan 38 4 筆）

ZH：共 **88** 份 Markdown 紀錄：平台 **78**、匯入歷史 **10**。按來源與日期由新到舊排列；根目錄規範／總結另列未註日期。

EN: **88** Markdown records: **78** platform and **10** imported history. Grouped by source, newest date first; root-level guides/summaries are undated.

入口／Start: [STATUS](STATUS.md) · [文件導覽 / Docs](README.md) · [9/21 證據核對 / Audit](../log/2026-09-21/progress_evidence_audit.md) · [JSON](WORKLOG_INDEX.json)

ZH：索引描述供定位；舊日誌保留當時聲明，最新品質結論以原始產物與 9/21 核對為準。尤其 E3 的 mock、LoRA 未完成與合成 live 狀態不可從舊標題判定成功。

EN: Catalog summaries aid navigation. Historical logs retain their original claims; use saved artifacts and the September 21 audit for current quality conclusions, especially E3 mock provenance, unfinished LoRA and synthesized live state.

搜尋／Search: `python3 tools/query_worklog.py mock_gemma --limit 10`；即時掃描兩個 log 根目錄，並非索引產生器。 / Scans both log roots live; does not generate this catalog.

## 平台紀錄 / Platform logs


### 2026-10-05


- [gemma_web Whisper 反重複 n-gram 過濾器修復 / gemma_web Whisper anti-repetition n-gram filter fix](../log/2026-10-05/gemma_web_ngram_filter_fix.md)
  - 路徑／Path: `log/2026-10-05/gemma_web_ngram_filter_fix.md`
  - 摘要／Summary: 修復固定 ngram=12：改掃 4..64；dd1b1ae；Ubuntu 282 OK(skip 9)；Mac 13 OK；61/61 折疊；zh 704→41、en 751→55；PID 76452；煙測 0 .ips。 / Fix fixed ngram=12: scan 4..64; dd1b1ae; Ubuntu 282 OK; Mac 13 OK; 61/61 collapse; zh 704→41 en 751→55; PID 76452; smoke 0 .ips.
  - 標籤／Tags: gemma_web, whisper, fix, ngram, plan38


- [gemma_web 當機修復測試驗證 / gemma_web crash-fix test verification](../log/2026-10-05/gemma_web_crash_fix_test_verification.md)
  - 路徑／Path: `log/2026-10-05/gemma_web_crash_fix_test_verification.md`
  - 摘要／Summary: Ubuntu 273 OK(skip 9)；Mac 目標 23 OK；真模型壓測 voice 16/16、chat 5/5、PID 31683 不變、0 .ips；MPS 8 執行緒 200/200，鎖等待 mean 0.558 s/p95 1.084 s；profile 0.002 s 回應、雅英 ack 106.6 s ready；長音 56.6/73.6 s 轉錄正常；collapse_repeated_ngrams 只折疊週期 4/6/12（FAIL，未改碼）；工具 84e8bb8；原始 log runs/tests/gemma_web_crash_fix_20261005_1459/ / 273 OK; Mac 23 OK; stress 16/16+5/5, PID stable, 0 .ips; MPS 8-thread lock wait mean 0.558 s; profile 0.002 s; long transcribe OK; ngram filter only collapses periods 4/6/12 (FAIL, no code change); harness 84e8bb8.
  - 標籤／Tags: gemma_web, test, verification, torch-mps, whisper, plan38

- [gemma_web 當機修復實作（P0/P1/P2）/ gemma_web crash-fix implementation (P0/P1/P2)](../log/2026-10-05/gemma_web_crash_fix_implementation.md)
  - 路徑／Path: `log/2026-10-05/gemma_web_crash_fix_implementation.md`
  - 摘要／Summary: MPS encode 鎖+faulthandler、mlx_worker、背景 ack、whisper 反重複；5c533d3/f8bd8e0；Ubuntu 273 OK；並行壓測 PID 不變；profile 切換 0.002–0.027 s。 / MPS lock+faulthandler, mlx_worker, async ack, whisper anti-rep; 273 OK; stress stable; fast profile switch.
  - 標籤／Tags: gemma_web, incident, fix, mlx, torch-mps, plan38


### 2026-10-03

- [2026-10-03 工作紀錄索引 / Daily worklog index](../log/2026-10-03/INDEX.md)
  - 路徑／Path: `log/2026-10-03/INDEX.md`
  - 摘要／Summary: 01:30 檢查點導航。 / 01:30 checkpoint navigation.
  - 標籤／Tags: index, plan39

- [檢查點 01:30：文獻語料最終、精讀進度、Git、同步 / Checkpoint 01:30: final corpus, deep-read, git, sync](../log/2026-10-03/checkpoint_0130_literature_deepread_git_sync.md)
  - 路徑／Path: `log/2026-10-03/checkpoint_0130_literature_deepread_git_sync.md`
  - 摘要／Summary: 語料 6130 篇兩台一致（v2 新增 4178、被擋取回 33）；精讀 227 篇（tier 0 Lenia/NCA 完成）；gemma_web 01:31 以 daemon 重啟；commit 83d01ad、36e4efc，HEAD 36e4efc；測試 254×2。 / Final corpus 6130 on both; 227 deep-reads; gemma_web restarted via daemon; HEAD 36e4efc; 254 tests on both.
  - 標籤／Tags: checkpoint, plan39, literature, deep-read, git, sync

- [同步帶回舊 STOP 旗標、同步設定與驗證 / Stale STOP flag via sync; sync config and verification](../log/2026-10-03/sync_stop_flag_incident_0215.md)
  - 路徑／Path: `log/2026-10-03/sync_stop_flag_incident_0215.md`
  - 摘要／Summary: Mac 發起同步 02:14 EXIT=0（docs 18972、log 227、runs 17828；LIVE-SKIP 20 皆為精讀/即時檔）；加排除 runs:deep_read/partial/*；22:36 的 STOP 經同步回到 Mac 致精讀中斷 02:10–02:15（已改名修復）；gemma_web 02:16 daemon 重啟。 / Sync EXIT=0; partial exclude; stale STOP incident fixed; gemma_web restarted via daemon.
  - 標籤／Tags: sync, incident, deep-read, gemma_web, plan39

- [gemma_web 死亡根因：NCA 記憶體洩漏 → macOS 低 swap 終止（已修復）/ gemma_web root cause: NCA memory leak → low-swap kill (fixed)](../log/2026-10-03/gemma_web_leak_root_cause_fix.md)
  - 路徑／Path: `log/2026-10-03/gemma_web_leak_root_cause_fix.md`
  - 摘要／Summary: 核心日誌 7/7 次死亡皆為 low swap 終止（~345 GB 壓縮）；substrates/nca.py NCA.step 加 @torch.no_grad()（dc76987）；daemon 每次啟動獨立日誌與結束紀錄（10957cc）；修正版運行 41 分 52 秒記憶體持平、端點全 200；測試 254×2。 / 7/7 deaths were kernel low-swap kills; no_grad fix; daemon instrumentation; 41m52s soak OK.
  - 標籤／Tags: gemma_web, incident, memory-leak, nca, plan38

- [雅英 DigiClone：同意、擷取、聲音資料集 / 雅英 DigiClone: consent, ingest, voice dataset](../log/2026-10-03/yaying_clone_consent_ingest_voice_dataset.md)
  - 路徑／Path: `log/2026-10-03/yaying_clone_consent_ingest_voice_dataset.md`
  - 摘要／Summary: Consent recorded; 8/8 videos ingested; anchor-seeded WavLM selection 11 segments 52.9 s; voice and motion profiles measured.
  - 標籤／Tags: digiclone, voice, consent, dataset

- [雅英：聲音克隆量測、設定檔切換、動作片段 / 雅英: voice-clone eval, profile switch, motion clips](../log/2026-10-03/yaying_clone_tts_clips_integration.md)
  - 路徑／Path: `log/2026-10-03/yaying_clone_tts_clips_integration.md`
  - 摘要／Summary: F5 beats Meijia/Sandy on ECAPA similarity (0.459 vs 0.342/0.386) but p50 38.7 s latency and lower UTMOS; default stays digiclone, 雅英 selectable; ArcFace-guarded LivePortrait clips.
  - 標籤／Tags: digiclone, tts, voice-clone, avatar, plan40

- [雅英 demo v2：退件 LivePortrait、原影片＋克隆聲音 / 雅英 demo v2: LivePortrait rejected, original footage + clone voice](../log/2026-10-03/yaying_demo_v2_original_footage.md)
  - 路徑／Path: `log/2026-10-03/yaying_demo_v2_original_footage.md`
  - 摘要／Summary: Lex rejected the LivePortrait clips (stiff, dumb-looking face); clips archived, manifest restored. Demo v2 uses only the original video: forward-only RIFE A2 (no clean loop, zero seams, ArcFace min 0.968) and mouth-only MuseTalk B (237/237 gate PASS, ArcFace min 0.9011, SSIM outside mouth min 0.99999).
  - 標籤／Tags: digiclone, avatar, lipsync, rife, musetalk, plan40

- [雅英 demo v3–v5 退件與 v6 生成式路線 / 雅英 demo v3–v5 rejections and the v6 generative route](../log/2026-10-03/yaying_v3_v6_generative.md)
  - 路徑／Path: `log/2026-10-03/yaying_v3_v6_generative.md`
  - 摘要／Summary: v3/v4/v5 rejected by Lex; v6 generative route on M1 MPS. EMV3 chained drifted (ArcFace min 0.348); EMV3 anchored 45-frame at 352x528 min 0.695-0.711; Wan2.2-TI2V-5B min 0.307 (rejected; export_to_video uint8 bug fixed); EMV3 native 464x688 21-frame double-anchored window PASS min 0.891 / median 0.939; 14:20 Mac outage from concurrent heavy models. Full anchored result (10-05): variant B (f0/f10 anchors) yaying_v6_emv3_anchB.mp4 ArcFace min 0.8547 / median 0.9525, 433/435 >=0.88; head sweep of ping-pong variant A removed; lip sync weak (LSE-C 0.41); LatentSync blocked by memory, MuseTalk pass rejected (identity drop).
  - 標籤／Tags: digiclone, avatar, echomimic, wan22, arcface, plan40

### 2026-10-02

- [Plan 38 J0–J4 恢復執行 / Plan 38 J0–J4 resume after Mac reconnect](../log/2026-10-02/plan38_j0j4_resume_1448.md)
  - 路徑／Path: `log/2026-10-02/plan38_j0j4_resume_1448.md`
  - 摘要／Summary: `435ed43` barge-in+MPS；50-turn TTFT p50 0.433；WS E2E ack 0.442 / barge 221 ms / 內容首句 2.513；單元測試 254；片段渲染。 / Barge-in+MPS commit, latency, WS E2E, 254 tests, clip render.
  - 標籤／Tags: plan38, j0, j1, j2, j3, j4, digiclone, voice, latency


- [2026-10-02 工作紀錄索引 / Daily worklog index](../log/2026-10-02/INDEX.md)
  - 路徑／Path: `log/2026-10-02/INDEX.md`
  - 摘要／Summary: Plan 37 啟動日導航。 / Plan 37 kick-off navigation.
  - 標籤／Tags: index, plan37

- [現況盤點與 Plan 37 啟動 / State inventory and Plan 37 kick-off](../log/2026-10-02/state_and_plan37_kickoff.md)
  - 路徑／Path: `log/2026-10-02/state_and_plan37_kickoff.md`
  - 摘要／Summary: 兩機 git、基準測試、llama-cli banner 與 thinking 來源發現。 / Dual-machine state, baseline tests, leak root causes.
  - 標籤／Tags: plan37, git, inventory, llama_cpp

- [G0 Thinking/banner 外洩修正 / Leak fix](../log/2026-10-02/g0_thinking_banner_leak_fix.md)
  - 路徑／Path: `log/2026-10-02/g0_thinking_banner_leak_fix.md`
  - 摘要／Summary: reasoning.py、截斷回顯、llama-cli 優先；真模型 0 外洩。 / Hygiene module; zero leaks on real model.
  - 標籤／Tags: plan37, g0, llama_cpp, thinking, clone

- [DigiClone D2 真模型重驗 / Real-model revalidation](../log/2026-10-02/digiclone_d2_real_revalidation.md)
  - 路徑／Path: `log/2026-10-02/digiclone_d2_real_revalidation.md`
  - 摘要／Summary: 對話寫入、新程序回憶 4/4×4 seeds；web 重啟後回憶；跨 session 滲漏修正。 / Cross-process recall, web restart recall, memory scope fix.
  - 標籤／Tags: plan37, clone, d2, real_model, mock_separated, memory

- [DNA 基因組演化與遺傳 / DNA genome evolution and inheritance](../log/2026-10-02/dna_genome_evolution_inheritance.md)
  - 路徑／Path: `log/2026-10-02/dna_genome_evolution_inheritance.md`
  - 摘要／Summary: Genome/GA/Store/expression；Lenia 4 seeds；遺傳進 gemma_web。 / DNA package, Lenia evolution, clone inheritance.
  - 標籤／Tags: plan37, dna, lenia, asal, evolution

- [語音往返與情感對話 / Voice loop and emotional conversation](../log/2026-10-02/voice_emotion_web_integration.md)
  - 路徑／Path: `log/2026-10-02/voice_emotion_web_integration.md`
  - 摘要／Summary: faster-whisper medium + macOS say；/api/voice_chat；情緒 5/5；語音 2/3（合成語音）。 / Offline voice loop and emotion modulation on the real model.
  - 標籤／Tags: plan37, voice, stt, tts, emotion, gemma_web, openclip

- [Plan 38 DigiClone J.A.R.V.I.S. 規格書與落地實驗 / Plan 38 spec and hands-on experiments](../log/2026-10-02/plan38_digiclone_jarvis_plan.md)
  - 路徑／Path: `log/2026-10-02/plan38_digiclone_jarvis_plan.md`
  - 摘要／Summary: 18 組 Mac 真實實驗支撐 Plan 38 選型：`-rea off` 0 外洩、邊說邊想 TTFT 0.36 s、語言鎖 24/24、mlx turbo STT 0.47 s、Meijia 中英同聲、bge-m3 跨語言 1.0、2D 嘴部 warp ArcFace ≥ 0.90；tmux 中 say 靜默換聲音已更正。 / Real-model experiments behind the Plan 38 spec.
  - 標籤／Tags: plan38, digiclone, jarvis, llm, stt, tts, vad, wake, memory, lipsync, appearance

- [Plan 37 首輪收尾 / Wrap-up](../log/2026-10-02/session_wrapup.md)
  - 路徑／Path: `log/2026-10-02/session_wrapup.md`
  - 摘要／Summary: commits、同步、gemma_web 狀態與待辦。 / Commits, sync, web status, open items.
  - 標籤／Tags: plan37, git, sync, gemma_web

- [私有同步驗證 live 檔案策略 / Sync live-file verify policy](../log/2026-10-02/sync_live_file_verify.md)
  - 路徑／Path: `log/2026-10-02/sync_live_file_verify.md`
  - 摘要／Summary: 只容忍 runs/ 內 3 分鐘內改寫的檔案；Mac sync exit 0；嚴格模式 exit 1。 / Tolerate only recently rewritten runs/ files.
  - 標籤／Tags: plan37, sync

- [DNA R2：Lenia 防作弊 fitness + 基因 A/B / Anti-gaming fitness + genome A/B](../log/2026-10-02/dna_r2_localized_fitness_ab.md)
  - 路徑／Path: `log/2026-10-02/dna_r2_localized_fitness_ab.md`
  - 摘要／Summary: v2 fitness 局部化 3/4 seeds（靜態團塊，非滑翔體）；A/B 真模型 溫暖/好奇顯著、正式度未表達。 / Localized but static; traits change replies except formality.
  - 標籤／Tags: plan37, dna, lenia, ab_test

- [DigiClone R2：人稱/事實/嵌入/32 題 / Perspective, facts, embeddings](../log/2026-10-02/digiclone_r2_e5_identity_eval.md)
  - 路徑／Path: `log/2026-10-02/digiclone_r2_e5_identity_eval.md`
  - 摘要／Summary: e5 30/32×3 seeds；persona facts 未進 prompt 的根因修正；跨語言改 bge-m3。 / 30/32 x3; facts root cause; bge-m3.
  - 標籤／Tags: plan37, clone, embedding, eval

- [Voice R2：Eddy STT、分段 TTS、喚醒度校準、mic_check / Voice R2](../log/2026-10-02/voice_r2_stt_chunked_tts_mic_check.md)
  - 路徑／Path: `log/2026-10-02/voice_r2_stt_chunked_tts_mic_check.md`
  - 摘要／Summary: MLX large-v3 修正 Eddy；RAVDESS AUC 0.734→0.930；live 3/3 CER 0。 / Eddy fixed; arousal calibrated.
  - 標籤／Tags: plan37, voice, stt, tts, arousal

- [Emotion R2：獨立評測 / Independent emotion eval](../log/2026-10-02/emotion_r2_independent_eval.md)
  - 路徑／Path: `log/2026-10-02/emotion_r2_independent_eval.md`
  - 摘要／Summary: 公開 zh-TW 集 lexicon 0.45 → LLM 0.83；hard 0.31 → 0.762；LLM 評審過寬。 / Lexicon 0.45 vs LLM 0.83.
  - 標籤／Tags: plan37, emotion, eval, llm_judge

- [D1 ASAL 深度（Ubuntu） / D1 ASAL depth](../log/2026-10-02/asal_d1_depth_r2.md)
  - 路徑／Path: `log/2026-10-02/asal_d1_depth_r2.md`
  - 摘要／Summary: 12 seeds：controlled strict 12/12、baseline 0/12；負對照拒絕；人工目視紀錄。 / 12 paired seeds + manual review.
  - 標籤／Tags: plan37, asal, d1, ubuntu

- [Plan 37 第二輪收尾 / Round-2 wrap-up](../log/2026-10-02/round2_wrapup.md)
  - 路徑／Path: `log/2026-10-02/round2_wrapup.md`
  - 摘要／Summary: commits、雙機回歸、同步、gemma_web 狀態、阻礙。 / Commits, regression, sync, service, blockers.
  - 標籤／Tags: plan37, wrapup

- [2026-10-02 全日開發紀錄 / Full-day development record](../log/2026-10-02/day_full_development_record.md)
  - 路徑／Path: `log/2026-10-02/day_full_development_record.md`
  - 摘要／Summary: Plan 37 R1/R2、Plan 38 規格 18 實驗、J0–J4、Mac 斷線 10:17–14:37、恢復（TTFT p50 0.433 FAIL、內容首句 2.513 FAIL、片段 3/3、254 OK @172821a 兩機重驗）、待辦與手測。 / Whole-day synthesis with open items and manual tests.
  - 標籤／Tags: plan37, plan38, day_record, wrapup

- [Ubuntu 單元測試 254 OK @172821a / Ubuntu regression](../log/2026-10-02/ubuntu_unittest_172821a_1555.txt)
  - 路徑／Path: `log/2026-10-02/ubuntu_unittest_172821a_1555.txt`
  - 摘要／Summary: Ran 254 OK（skipped 9）。 / Raw output.
  - 標籤／Tags: unittest, ubuntu, plan38

- [Mac 單元測試 254 OK @172821a / Mac regression](../log/2026-10-02/mac_unittest_172821a_1604.txt)
  - 路徑／Path: `log/2026-10-02/mac_unittest_172821a_1604.txt`
  - 摘要／Summary: Ran 254 OK（skipped 1）。 / Raw output.
  - 標籤／Tags: unittest, mac, plan38

- [文獻語料建置 / Literature corpus build](../log/2026-10-02/literature_corpus_build.md)
  - 路徑／Path: `log/2026-10-02/literature_corpus_build.md`
  - 摘要／Summary: 1964 OA PDFs (6.34 GB, 38 topics), 2068 trials, not-OA 143, OA-blocked 612, off-topic 167; PDFs excluded from LAN sync
  - 標籤／Tags: literature, corpus, sync

- [逐篇筆記與 Plan 39 / Notes and Plan 39](../log/2026-10-02/literature_notes_gap_analysis_plan39.md)
  - 路徑／Path: `log/2026-10-02/literature_notes_gap_analysis_plan39.md`
  - 摘要／Summary: 1964 notes (1954 full-text, 10 abstract-only), 97 deep-read; Plan 39 written
  - 標籤／Tags: literature, notes, plan39

- [Plan 39 文獻差距分析與加速計畫](../docs/PLAN/39_LITERATURE_GAP_ANALYSIS_AND_ACCELERATION_PLAN.md)
  - 路徑／Path: `docs/PLAN/39_LITERATURE_GAP_ANALYSIS_AND_ACCELERATION_PLAN.md`
  - 摘要／Summary: Gaps G1–G13, root causes R1–R6, roadmap L0–L9 + L2.6–L7.4, citing catalog ids
  - 標籤／Tags: plan, literature

- [文獻語料同步結果 / Literature sync result](../log/2026-10-02/literature_sync_result_1735.md)
  - 路徑／Path: `log/2026-10-02/literature_sync_result_1735.md`
  - 摘要／Summary: Mac-initiated sync exit 0, VERIFY OK docs 2180/log 222/runs 17455; PDFs, text and off-topic quarantine excluded
  - 標籤／Tags: sync, literature

- [文獻 v2：Mac 可見、深度爬取、LLM 全文精讀 / Literature v2: Mac visibility, deep crawl, LLM deep-read](../log/2026-10-02/literature_v2_mac_visibility_crawl_deepread.md)
  - 路徑／Path: `log/2026-10-02/literature_v2_mac_visibility_crawl_deepread.md`
  - 摘要／Summary: 移除 PDF 同步排除；合法來源爬取（21:10 目錄 5572、新增 3620、被擋取回 28）；Mac :8092 全文精讀 68 篇、抽查 10 篇；自動收尾腳本。 / PDF sync exclude removed; legal crawl; full-text LLM deep-read; self-finalizers.
  - 標籤／Tags: literature, plan39, corpus, deep-read, sync

- [精讀佇列優先序、數字檢查 v2、英文輸出 / Deep-read queue priority, numeric check v2, English output](../log/2026-10-02/deep_read_queue_priority_numcheck_v2_english.md)
  - 路徑／Path: `log/2026-10-02/deep_read_queue_priority_numcheck_v2_english.md`
  - 摘要／Summary: 核心主題（Lenia/NCA/Flow-Lenia/ASAL/開放式/QD/人工化學/語音情緒）優先、跳過隔離區；pdftohtml 上標偵測抓 2^13→213；強制英文並標記語言；回填 74 篇。 / Core-first queue, superscript-aware numeric check, English enforcement, backfill of 74 results.
  - 標籤／Tags: deep-read, plan39, llm, quality

### 2026-09-21

- [2026-09-21 工作紀錄索引 / Daily worklog index](../log/2026-09-21/INDEX.md)
  - 路徑／Path: `log/2026-09-21/INDEX.md`
  - 摘要／Summary: 本日最新證據核對、較早清理紀錄與 STATUS／TASKS 入口。 / Navigation to today’s evidence audit, earlier cleanup and current status/tasks.
  - 標籤／Tags: documentation, index, audit

- [Linux Local Docs & Log Cleanup](../log/2026-09-21/linux_local_docs_log_cleanup.md)
  - 路徑／Path: `log/2026-09-21/linux_local_docs_log_cleanup.md`
  - 摘要／Summary: 本日較早文件整理及本機 Git 快照；完成聲明需搭配後續 progress_evidence_audit。 / Earlier cleanup and Git snapshot; read completion claims with the later audit.
  - 標籤／Tags: plan25, evolution, clone, asal, cancer, heartbeat, git, linux, mac, lora

- [Intentional change: docs/PLAN/00_INDEX.md](../log/2026-09-21/plan_00_index_update.md)
  - 路徑／Path: `log/2026-09-21/plan_00_index_update.md`
  - 摘要／Summary: 盤點期間另一項寫入新增的 PLAN 索引與紀錄規則說明；保留原文並納入索引。 / Concurrent PLAN-index and logging-rule note, preserved and cataloged.
  - 標籤／Tags: plan, index, linux, intentional-change

- [2026-09-21 本機文件、工作紀錄與進度核對 / Local documentation and progress audit](../log/2026-09-21/progress_evidence_audit.md)
  - 路徑／Path: `log/2026-09-21/progress_evidence_audit.md`
  - 摘要／Summary: 核對 101 tests、HTTP、ASAL；修正 Clone mock、LoRA 未完成與合成 live 狀態；同步文件與待辦。 / Audit saved results, correct provenance claims and synchronize documentation/tasks.
  - 標籤／Tags: documentation, audit, plan25, clone, mock_gemma, asal, lora, live, git

- [2026-09-21 工作進度紀錄完整性檢查 / Progress-record completeness review](../log/2026-09-21/record_completeness_check.md)
  - 路徑／Path: `log/2026-09-21/record_completeness_check.md`
  - 摘要／Summary: 完整性複查：既有 79 日誌全索引，補 ASAL probe／Clone v2 部分結果、24 檔案路徑對照與歷史連結；驗收缺口仍列待辦。 / Coverage review adds artifact and file references while keeping acceptance gaps open.
  - 標籤／Tags: documentation, completeness, audit, asal, clone, plan23

### 2026-09-20

- [log/2026-09-20 — Index / 當日索引](../log/2026-09-20/INDEX.md)
  - 路徑／Path: `log/2026-09-20/INDEX.md`
  - 摘要／Summary: Plan 25、敘事實驗與啟動日誌導航；品質及 live 聲明見 9/21 更正。 / Plan 25, narrative and startup navigation; quality/live claims are qualified by the September 21 audit.
  - 標籤／Tags: plan25, evolution, clone, asal, gemma, nca, lenia, git, linux, mac, unittest, prototype

- [Daily worklog 2026-09-20](../log/2026-09-20/daily_worklog.md)
  - 路徑／Path: `log/2026-09-20/daily_worklog.md`
  - 摘要／Summary: 原始日誌記錄 mock_gemma 與模擬回覆；其 100%／llama_cpp 標示不是真模型品質證明。 / Records mock_gemma responses; 100%/llama_cpp labels do not establish real-model quality.
  - 標籤／Tags: plan25, clone, unittest

- [Tonight first important evolution test / 今晚第一段重要演化測試](../log/2026-09-20/evolution_test_tonight.md)
  - 路徑／Path: `log/2026-09-20/evolution_test_tonight.md`
  - 摘要／Summary: 受控接觸轉化敘事 3/3 accepted；seed 21 narrative score 0.910，保存 GIF／MP4／PNG。 / Controlled narrative accepted for 3/3 seeds with saved media.
  - 標籤／Tags: evolution, asal

- [Full project start / 完整啟動](../log/2026-09-20/full_project_start.md)
  - 路徑／Path: `log/2026-09-20/full_project_start.md`
  - 摘要／Summary: 9/20 服務與展示啟動歷史；不能用作目前在線或持續 Gemma 推理證據。 / Historical startup notes, not proof of current uptime or continuous inference.
  - 標籤／Tags: evolution, asal, heartbeat, prototype

- [Linux Session Overview: Plan 25 + Evolution Test](../log/2026-09-20/linux_session_plan25_and_evolution_overview.md)
  - 路徑／Path: `log/2026-09-20/linux_session_plan25_and_evolution_overview.md`
  - 摘要／Summary: Linux 當日彙整與跨機歷史筆記；E3 與 live／Mac 現況須依 9/21 核對限縮。 / Daily Linux overview; later audit qualifies E3, live and cross-machine status.
  - 標籤／Tags: plan25, evolution, clone, asal, gemma, nca, lenia, cancer, heartbeat, git, linux, mac, unittest, prototype

- [Plan 25 created — relay development start](../log/2026-09-20/plan25_created_and_relay_start.md)
  - 路徑／Path: `log/2026-09-20/plan25_created_and_relay_start.md`
  - 摘要／Summary: **Date / 日期**: 2026-09-20 (Asia/Taipei)
  - 標籤／Tags: plan25

- [Plan 25 E1 — Service HTTP tests](../log/2026-09-20/plan25_e1_service_http.md)
  - 路徑／Path: `log/2026-09-20/plan25_e1_service_http.md`
  - 摘要／Summary: **Date**: 2026-09-20 (Asia/Taipei)
  - 標籤／Tags: plan25, unittest

- [Plan 25 E2 — ASAL NCA/Lenia multi-seed protocol](../log/2026-09-20/plan25_e2_substrate_protocol.md)
  - 路徑／Path: `log/2026-09-20/plan25_e2_substrate_protocol.md`
  - 摘要／Summary: **Date**: 2026-09-20 (Asia/Taipei)
  - 標籤／Tags: plan25, asal, nca, lenia

- [Plan 25 E3 — Clone grounding / drift measured re-eval](../log/2026-09-20/plan25_e3_clone_grounding_drift.md)
  - 路徑／Path: `log/2026-09-20/plan25_e3_clone_grounding_drift.md`
  - 摘要／Summary: E3 原始完成敘述；較早真 subprocess 僅有限指標，目前 report 已是 mock，見 9/21 核對。 / Historical E3 claim; bounded real results and current mock report are distinguished in the later audit.
  - 標籤／Tags: plan25, clone, gemma, git

- [Plan 25 Final Acceptance / 最終驗收包](../log/2026-09-20/plan25_final_acceptance.md)
  - 路徑／Path: `log/2026-09-20/plan25_final_acceptance.md`
  - 摘要／Summary: 保存 E1 HTTP 3/3、E2 4/4、101 tests OK 驗收包；E3 真模型品質聲明已於 9/21 限縮。 / Saved delivery pack; the September 21 audit qualifies E3 real-model quality claims.
  - 標籤／Tags: plan25, clone, asal, nca, lenia, cancer, git, mac, unittest, lora

- [ALIFE Prototype UI restored / 網站與 CLI log 觀察復原](../log/2026-09-20/prototype_ui_restored.md)
  - 路徑／Path: `log/2026-09-20/prototype_ui_restored.md`
  - 摘要／Summary: 9/20 Prototype 展示復原紀錄；live 狀態來源限制見 9/21 核對。 / Historical prototype restoration; see the later audit for live-state provenance limits.
  - 標籤／Tags: evolution, asal, gemma, heartbeat, prototype

- [Re-test → Develop → Verify → Docs / 全功能重測後文件](../log/2026-09-20/reverify_all_features_then_docs.md)
  - 路徑／Path: `log/2026-09-20/reverify_all_features_then_docs.md`
  - 摘要／Summary: 9/20 重測與修復紀錄；101 OK 保存，E3 all-True 需區分歷史真模型與後續 mock。 / Regression/fix log; distinguish historical real sessions from the later mock aggregate.
  - 標籤／Tags: plan25, clone, asal, gemma, nca, lenia, cancer, git, unittest

### 2026-09-17

- [Multicohort cancer proliferation (1→2→3→4)](../log/2026-09-17/cancer_cell_multicohort_run.md)
  - 路徑／Path: `log/2026-09-17/cancer_cell_multicohort_run.md`
  - 摘要／Summary: **Date**: 2026-09-17 (Asia/Taipei)
  - 標籤／Tags: asal, cancer

- [Cancer cell complete-process narrative run](../log/2026-09-17/cancer_cell_narrative_run.md)
  - 路徑／Path: `log/2026-09-17/cancer_cell_narrative_run.md`
  - 摘要／Summary: **Date / 日期**: 2026-09-17 (Asia/Taipei)
  - 標籤／Tags: asal, cancer

- [Malignant contact-conversion narrative](../log/2026-09-17/cancer_infection_conversion_run.md)
  - 路徑／Path: `log/2026-09-17/cancer_infection_conversion_run.md`
  - 摘要／Summary: **Date**: 2026-09-17 (Asia/Taipei)
  - 標籤／Tags: asal, cancer

- [GIF / keyframes packaging under runs/asal](../log/2026-09-17/cell_gif_keyframes_packaging.md)
  - 路徑／Path: `log/2026-09-17/cell_gif_keyframes_packaging.md`
  - 摘要／Summary: **Date / 日期**: 2026-09-17 (Asia/Taipei)
  - 標籤／Tags: asal

- [Cell rerun comparison — 目前 vs 先前（Q1 / Q2）](../log/2026-09-17/cell_rerun_vs_q1_q2.md)
  - 路徑／Path: `log/2026-09-17/cell_rerun_vs_q1_q2.md`
  - 摘要／Summary: **Date / 日期**: 2026-09-17 (Asia/Taipei) **Protocol / 協定**: `configs/asal/target_cell_fusion_narrative.yaml` + profile `cpu_tiny` **Seeds this run / 本次**: 11, 21, 31
  - 標籤／Tags: asal

- [Clone resumed behavioral validation / Clone 續作行為驗收](../log/2026-09-17/clone_behavior_quality_validation.md)
  - 路徑／Path: `log/2026-09-17/clone_behavior_quality_validation.md`
  - 摘要／Summary: EN: Continued from the 2026-09-16 implementation checkpoint documented in `log/2026-09-16/clone_behavior_quality_delivery.md`. No prior work was reverted. The dummy preflight alrea…
  - 標籤／Tags: clone, gemma, git

- [2026-09-17 Clone LoRA delivery / Clone LoRA 完整交付](../log/2026-09-17/clone_lora_delivery.md)
  - 路徑／Path: `log/2026-09-17/clone_lora_delivery.md`
  - 摘要／Summary: 完整 LoRA 目標、pipeline 修改與 8 項前置測試；尚未追加完整訓練／test／export／reload 結果。 / Full-pipeline work and preflight tests, without completed model acceptance evidence.
  - 標籤／Tags: clone, nca, lora

- [2026-09-17 Daily Work Log / 當日工作日誌](../log/2026-09-17/daily_worklog.md)
  - 路徑／Path: `log/2026-09-17/daily_worklog.md`
  - 摘要／Summary: **Date / 日期**: 2026-09-17 (Asia/Taipei) **Agent**: ALife Project - Andreeva **Scope / 範圍**: ALife-Platform ASAL cell narrative verification + cancer-process visual metaphors
  - 標籤／Tags: asal, cancer

- [2026-09-17 Review Fixes Completion / 審查修復接續與收尾](../log/2026-09-17/review_fixes_completion.md)
  - 路徑／Path: `log/2026-09-17/review_fixes_completion.md`
  - 摘要／Summary: ZH：接續 2026-09-16 修復進度，完成使用者已授權的修正、整合驗證與雙語文件。使用者最新指示逐字為「從中斷地方，繼續工作」。跨日後新增本日誌，不改写前一日或匯入的歷史日誌。
  - 標籤／Tags: clone, asal, nca, lenia, git, openclip

### 2026-09-16

- [2026-09-16 ASAL Foundational Fixes](../log/2026-09-16/asal_foundational_fixes.md)
  - 路徑／Path: `log/2026-09-16/asal_foundational_fixes.md`
  - 摘要／Summary: This work implements and verifies the first three priority items on the ASAL roadmap to repair critical execution, reproducibility, and physical simulation issues:
  - 標籤／Tags: evolution, asal, nca, lenia, openclip

- [2026-09-16 ASAL Narrative Acceptance Improvements](../log/2026-09-16/asal_narrative_improvements.md)
  - 路徑／Path: `log/2026-09-16/asal_narrative_improvements.md`
  - 摘要／Summary: This work implements and verifies the fourth priority item on the ASAL roadmap: **Improving cell division/fusion narrative acceptance criteria**. Previously, the narrative evaluati…
  - 標籤／Tags: asal

- [Digital Clone behavioral quality delivery / Digital Clone 行為品質交付](../log/2026-09-16/clone_behavior_quality_delivery.md)
  - 路徑／Path: `log/2026-09-16/clone_behavior_quality_delivery.md`
  - 摘要／Summary: EN: Replace wrapper-based self-scoring with evidence from actual model generation; verify cross-process memory recall, stable identity after rename, memory isolation, and resistanc…
  - 標籤／Tags: clone, gemma, git

- [2026-09-16 Digital Clone Memory Recovery and Isolation](../log/2026-09-16/clone_memory_recovery.md)
  - 路徑／Path: `log/2026-09-16/clone_memory_recovery.md`
  - 摘要／Summary: This work implements and verifies the fifth priority item on the roadmap: **Repairing Digital Clone cross-session memory retrieval and persona data isolation**. Previously, there w…
  - 標籤／Tags: clone, git

- [2026-09-16 Full Platform Delivery / 完整平台開發](../log/2026-09-16/full_platform_delivery.md)
  - 路徑／Path: `log/2026-09-16/full_platform_delivery.md`
  - 摘要／Summary: ZH：依使用者全權授權開始計畫 24，完成驗收收尾、ASAL 品質、真實 Clone、tiny LoRA，並涵蓋環境／部署、真實圖像／語音與完整雙語文件。完成判定以實測為準。
  - 標籤／Tags: clone, asal, lora

- [2026-09-16 Latest Changes Validation / 最新修改測試與審查](../log/2026-09-16/latest_changes_validation.md)
  - 路徑／Path: `log/2026-09-16/latest_changes_validation.md`
  - 摘要／Summary: ZH：核對最新開發日誌、實際修改與驗收結果，測試最新六項工作的行為，挑出可改進之處，保存可接續的進度節點。此文件是新審查總結，修正先前日誌中證據不足的完成判定；原始日誌與既有程式均保留。
  - 標籤／Tags: clone, asal, git, unittest

- [Latest changes validation artifacts / 最新修改驗證產物](../log/2026-09-16/latest_changes_validation_artifacts/README.md)
  - 路徑／Path: `log/2026-09-16/latest_changes_validation_artifacts/README.md`
  - 摘要／Summary: ZH：此目錄保存 2026-09-16 審查的重現腳本、完整測試輸出、小型實驗產物及指紋。主紀錄位於 latest_changes_validation.md。既有程式、原始日誌與既有 runs 未覆寫。
  - 標籤／Tags: gemma, git, openclip

- [2026-09-16 Next Milestone Plan 23 Added / 新增第 23 號下一里程碑計畫](../log/2026-09-16/next_milestone_plan_23.md)
  - 路徑／Path: `log/2026-09-16/next_milestone_plan_23.md`
  - 摘要／Summary: ZH：在讀完 `docs/`（含 `PLAN/00–22`、`STATUS.md`、`MODEL_LINEAGE.md`、`WORKLOG_INDEX.md/.json`）、根目錄 `README.md`、`context/*`，以及 `log/READ_WORK_LOG.md` 規範後，依專案文件規則新增下一階段可執行計畫。
  - 標籤／Tags: clone, asal, lora

- [2026-09-16 Owned-Model Specialization Engineering](../log/2026-09-16/owned_model_engineering.md)
  - 路徑／Path: `log/2026-09-16/owned_model_engineering.md`
  - 摘要／Summary: This work implements and verifies the sixth priority item on the roadmap: **Completing owned-model specialization engineering (M5-M9)**. Previously, while model specification schem…
  - 標籤／Tags: evolution, clone, mac, lora

- [2026-09-16 PLAN 23 Q0–Q5 Completion Summary / 完成總結](../log/2026-09-16/plan23_q0_q5_completion_summary.md)
  - 路徑／Path: `log/2026-09-16/plan23_q0_q5_completion_summary.md`
  - 摘要／Summary: ZH：使用者授權離席期間完成 PLAN 23 的 Q0→Q5；每項需測試與雙語真實日誌；禁止改寫舊實驗紀錄。
  - 標籤／Tags: plan23, clone, gemma, lora

- [2026-09-16 PLAN 23 Q0-Q5 Final Delivery / PLAN 23 Q0-Q5 最終交付](../log/2026-09-16/plan23_q0_q5_final_delivery.md)
  - 路徑／Path: `log/2026-09-16/plan23_q0_q5_final_delivery.md`
  - 摘要／Summary: ZH：依使用者授權完整執行 Q0→Q5；每項留存雙語日誌、真實測試與新增 artifacts；不改寫歷史實驗紀錄。
  - 標籤／Tags: plan23, clone, asal, gemma, nca, unittest, lora

- [2026-09-16 Project State Review / 專案現況總結](../log/2026-09-16/project_state_review.md)
  - 路徑／Path: `log/2026-09-16/project_state_review.md`
  - 摘要／Summary: ZH：本次依使用者要求，完整讀取 `docs/` 的 26 份文字文件及 `PLAN.zip`、根層 `log/` 原有的 23 份文件，並補讀 `research/asal_engine/history/log/` 的 10 份歷史文件。另對照 README、context、主要程式碼、現有測試、Git 狀態與實驗產物。本檔是新的綜合分析；未修改舊日誌、既…
  - 標籤／Tags: asal, git, prototype, openclip

- [2026-09-16 Q0 Documentation Truth Sync / Q0 文件真相同步](../log/2026-09-16/q0_documentation_truth_sync.md)
  - 路徑／Path: `log/2026-09-16/q0_documentation_truth_sync.md`
  - 摘要／Summary: ZH：執行 PLAN 23 task group Q0：同步 docs/STATUS.md，消除與 2026-09-16 實測日誌矛盾的過期現況敘述；不修改歷史實驗日誌與舊 runs。
  - 標籤／Tags: asal

- [2026-09-16 PLAN 23 Q0–Q5 Final Delivery / PLAN 23 Q0–Q5 最終交付](../log/2026-09-16/q0_q5_final_delivery.md)
  - 路徑／Path: `log/2026-09-16/q0_q5_final_delivery.md`
  - 摘要／Summary: ZH：依使用者授權完成 PLAN 23 Q0–Q5。每項均需測試、雙語日誌與真實結論；舊實驗紀錄不覆寫。
  - 標籤／Tags: clone, asal, gemma, unittest, lora

- [2026-09-16 Q1 Multi-Seed Narrative Quality Evidence / Q1 多 seed 敘事品質證據](../log/2026-09-16/q1_multiseed_narrative_quality.md)
  - 路徑／Path: `log/2026-09-16/q1_multiseed_narrative_quality.md`
  - 摘要／Summary: ZH：執行 PLAN 23 Q1。在固定設定與等預算 `cpu_tiny` 下，對 5 個 search seed 收集敘事結構／驗收證據；區分「結構 phase_order_valid」與「narrative_accepted／視覺可信」。不修改舊 runs，只新增本次產物與本日誌。
  - 標籤／Tags: asal, mac, unittest

- [2026-09-16 Q2 Narrow Dynamic Control / Q2 窄化動態控制](../log/2026-09-16/q2_dynamic_control_narrow.md)
  - 路徑／Path: `log/2026-09-16/q2_dynamic_control_narrow.md`
  - 摘要／Summary: ZH：執行 PLAN 23 Q2。在不放寬 Q1 敘事驗收準則的前提下，降低碎裂與 centroid teleport，並用與 Q1 相同的 5-seed `cpu_tiny` 協議重測。
  - 標籤／Tags: asal, unittest

- [2026-09-16 Q3 Clone Real-LLM Validation / Q3 Clone 真實 LLM 驗證](../log/2026-09-16/q3_clone_real_llm_validation.md)
  - 路徑／Path: `log/2026-09-16/q3_clone_real_llm_validation.md`
  - 摘要／Summary: ZH：執行 PLAN 23 Q3。用真實 `llama_cpp` 路徑驗證跨 session 記憶檢索，並記錄漂移壓力案例；同時保留 dummy 對照與既有 ChromaDB 跨程序單元測試。不修改舊實驗日誌。
  - 標籤／Tags: clone, unittest

- [2026-09-16 Q4 Clone LoRA Smoke / Q4 Clone LoRA 冒煙訓練](../log/2026-09-16/q4_clone_lora_smoke.md)
  - 路徑／Path: `log/2026-09-16/q4_clone_lora_smoke.md`
  - 摘要／Summary: ZH：執行 PLAN 23 Q4。使用版本化 synthetic clone dataset 進行第一條真實 LoRA SFT smoke，保存 adapter 與 lineage；不宣稱 production Clone 模型。
  - 標籤／Tags: clone, gemma, lora

- [2026-09-16 Q4 Clone SFT + LoRA Smoke / Q4 Clone 資料集與 LoRA smoke](../log/2026-09-16/q4_clone_sft_lora_smoke.md)
  - 路徑／Path: `log/2026-09-16/q4_clone_sft_lora_smoke.md`
  - 摘要／Summary: ZH：執行 PLAN 23 Q4。驗證 `clone_smoke_v1` 資料契約，並跑真實（精簡）LoRA smoke，輸出 adapter 與 lineage。不宣稱這是 Gemma 正式 clone 權重。
  - 標籤／Tags: clone, gemma, lora

- [2026-09-16 Q5 Environment Reproducibility / Q5 環境可重現](../log/2026-09-16/q5_environment_reproducibility.md)
  - 路徑／Path: `log/2026-09-16/q5_environment_reproducibility.md`
  - 摘要／Summary: ZH：執行 PLAN 23 Q5。對齊 `requirements.txt` 與實際研究依賴，並在 STATUS 記錄已驗證環境；不宣稱單一 `pip install -r` 等於完整可重現。
  - 標籤／Tags: gemma, lora

- [2026-09-16 Review Fixes Implementation / 審查問題修復](../log/2026-09-16/review_fixes_implementation.md)
  - 路徑／Path: `log/2026-09-16/review_fixes_implementation.md`
  - 摘要／Summary: ZH：依最新驗證日誌修復敘事驗收、persona 記憶隔離、LLM prompt profile、NCA 亂數與無損重播，以及訓練資料規格；追加可重現測試並保留進度節點。原始審查日誌與歷史紀錄保持不變。
  - 標籤／Tags: nca, openclip

### 2026-04-28

- [2026-04-28 ASAL Narrative Status Carryover](../log/2026-04-28/asal_narrative_status_carryover.md)
  - 路徑／Path: `log/2026-04-28/asal_narrative_status_carryover.md`
  - 摘要／Summary: 本檔承接 2026-04-24 的 `ASAL narrative cell fusion` 工作， 把目前已經驗證過的結果、仍未解的技術問題、以及後續開發焦點 整理成新的日誌入口。
  - 標籤／Tags: asal

### 2026-04-24

- [2026-04-24 New Architecture Rollout Alignment](../log/2026-04-24/new_architecture_rollout_alignment.md)
  - 路徑／Path: `log/2026-04-24/new_architecture_rollout_alignment.md`
  - 摘要／Summary: 本日主要工作分成兩條：
  - 標籤／Tags: asal, git

### 2026-04-23

- [2026-04-23 LLM Extractor And Eval Follow-up](../log/2026-04-23/llm_extractor_and_eval_followup.md)
  - 路徑／Path: `log/2026-04-23/llm_extractor_and_eval_followup.md`
  - 摘要／Summary: EN: Create a new day-level work log that captures the current state of the Gemma 4 postprocess/extractor path, evaluation instrumentation, and the recommended manual verification w…
  - 標籤／Tags: gemma

### 2026-04-22

- [2026-04-22 ALife-Platform Local Venv CUDA Repair / 2026-04-22 ALife-Platform 本地虛擬環境 CUDA 修復](../log/2026-04-22/alife_platform_venv_cuda_repair.md)
  - 路徑／Path: `log/2026-04-22/alife_platform_venv_cuda_repair.md`
  - 摘要／Summary: Repair the Python environment used by `ALife-Platform` itself so ASAL can run from this repository without depending on the bare system interpreter, and verify that the local proje…
  - 標籤／Tags: asal, openclip

- [2026-04-22 ASAL OpenCLIP Target Search Verification](../log/2026-04-22/asal_openclip_verification.md)
  - 路徑／Path: `log/2026-04-22/asal_openclip_verification.md`
  - 摘要／Summary: The user requested a verification run of the newly upgraded ASAL engine using the OpenCLIP foundation model to prove that the resulting image generation genuinely improves and conv…
  - 標籤／Tags: evolution, asal, openclip

- [2026-04-22 Handover Summary / 2026年4月22日交接總結](../log/2026-04-22/handover_summary.md)
  - 路徑／Path: `log/2026-04-22/handover_summary.md`
  - 摘要／Summary: To provide a comprehensive handover summary of all completed tasks, architectural upgrades, and verification results from the current session (April 22, 2026), ensuring a smooth co…
  - 標籤／Tags: clone, asal, git, openclip

- [2026-04-22 LLM Phase A Execution Log](../log/2026-04-22/llm_phase_a_execution.md)
  - 路徑／Path: `log/2026-04-22/llm_phase_a_execution.md`
  - 摘要／Summary: Execute the LLM integration work according to: - `docs/PLAN/11_LLM_integration_execution_spec.md` - `docs/PLAN/12_Codex_TASKLIST_LLM_PHASE_A.md`
  - 標籤／Tags: gemma

- [2026-04-22 OpenCLIP Device Auto Fix](../log/2026-04-22/openclip_device_auto_fix.md)
  - 路徑／Path: `log/2026-04-22/openclip_device_auto_fix.md`
  - 摘要／Summary: Record the diagnosis and fix for the ASAL target-search run that still showed mostly CPU activity even after the project `.venv` regained CUDA access on the Jetson Orin environment…
  - 標籤／Tags: asal, openclip

- [Phase 0 Architecture Completeness and Algorithmic Upgrades Analysis / Phase 0 架構完整度與演算法升級分析](../log/2026-04-22/phase0_completeness_and_algorithmic_upgrades.md)
  - 路徑／Path: `log/2026-04-22/phase0_completeness_and_algorithmic_upgrades.md`
  - 摘要／Summary: Based on the architecture assessment, the Phase 0 (ph0) foundation is approximately 75% complete. It successfully achieved "module decoupling" and "interface unification" (e.g., Re…
  - 標籤／Tags: evolution, clone, asal, git, openclip

- [2026-04-22 Phase 0 Remaining Checklist and Closure](../log/2026-04-22/phase0_remaining_checklist_and_closure.md)
  - 路徑／Path: `log/2026-04-22/phase0_remaining_checklist_and_closure.md`
  - 摘要／Summary: Re-check the remaining Phase 0 platform gaps against the actual repository state, convert the findings into a concrete closure checklist, implement the missing foundational pieces …
  - 標籤／Tags: clone, asal

- [2026-04-22 Summary Schema Normalization](../log/2026-04-22/summary_schema_normalization.md)
  - 路徑／Path: `log/2026-04-22/summary_schema_normalization.md`
  - 摘要／Summary: Normalize output summary schema across ASAL, Digital Clone, and GenAI to ensure consistent experiment tracking and log generation.
  - 標籤／Tags: clone, asal, gemma, git

- [2026-04-22 Worklog Query Workflow Update](../log/2026-04-22/worklog_query_workflow_update.md)
  - 路徑／Path: `log/2026-04-22/worklog_query_workflow_update.md`
  - 摘要／Summary: Upgrade `tools/query_worklog.py` into a fully usable log-aware workflow to ensure historical continuity and effective contextual searching.
  - 標籤／Tags: asal, gemma, git, openclip

### 2026-04-21

- [alife-platform 專案命名與目錄標準](../log/2026-04-21/alife-platform_naming_and_structure_standard.md)
  - 路徑／Path: `log/2026-04-21/alife-platform_naming_and_structure_standard.md`
  - 摘要／Summary: **主專案 / 主 repo 名稱：`alife-platform`**
  - 標籤／Tags: clone, asal, git, openclip

- [2026-04-21 GitHub Public History Cleanup](../log/2026-04-21/github_public_history_cleanup.md)
  - 路徑／Path: `log/2026-04-21/github_public_history_cleanup.md`
  - 摘要／Summary: Clean the public GitHub repository state so sensitive or intentionally local-only paths are not present in the remote repository history.
  - 標籤／Tags: asal, git

- [2026-04-21 Phase 0 Architecture Completeness Assessment](../log/2026-04-21/phase0_architecture_completeness_assessment.md)
  - 路徑／Path: `log/2026-04-21/phase0_architecture_completeness_assessment.md`
  - 摘要／Summary: Assess the current structural completeness of the `core/` foundation (Phase 0/0.5) against the project's original architectural plan (`docs/PLAN/02_PHASE0_FOUNDATION.md`) and docum…
  - 標籤／Tags: clone, asal, git

- [2026-04-21 Phase 1 Real Modules Implementation](../log/2026-04-21/phase1_real_modules_implementation.md)
  - 路徑／Path: `log/2026-04-21/phase1_real_modules_implementation.md`
  - 摘要／Summary: Accelerate the transition from Phase 0.5 to Phase 1 by implementing real logic for three core stubs across the platform, as requested: 1. Foundation Models: Real OpenCLIP Adapter.
  - 標籤／Tags: evolution, clone, asal, git, openclip

- [2026-04-21 Project Naming Update](../log/2026-04-21/project_naming_update.md)
  - 路徑／Path: `log/2026-04-21/project_naming_update.md`
  - 摘要／Summary: Apply the project naming standard defined in: - `log/2026-04-21/alife-platform_naming_and_structure_standard.md`
  - 標籤／Tags: asal, gemma

- [2026-04-21 Project State Summary](../log/2026-04-21/project_state_summary.md)
  - 路徑／Path: `log/2026-04-21/project_state_summary.md`
  - 摘要／Summary: Consolidate the current known repository state by combining: - `docs/PLAN/` architecture and roadmap documents - `docs/WORKLOG_INDEX.md` - imported ASAL historical logs under `rese…
  - 標籤／Tags: clone, asal, git

- [2026-04-21 Substrate Registry Update](../log/2026-04-21/substrate_registry_update.md)
  - 路徑／Path: `log/2026-04-21/substrate_registry_update.md`
  - 摘要／Summary: Create a unified registry for artificial life substrates as outlined in Phase 1 tasks. The goal is to move away from hardcoding `ReactionDiffusion` and allow dynamic loading of var…
  - 標籤／Tags: asal, gemma, nca, lenia

- [2026-04-21 Validation Rounds Summary](../log/2026-04-21/validation_rounds_summary.md)
  - 路徑／Path: `log/2026-04-21/validation_rounds_summary.md`
  - 摘要／Summary: Record the validation work completed today after the initial repository cleanup.
  - 標籤／Tags: evolution, clone, asal, git, lora

### 未註日期 / Undated

- [How To Update Project Work Logs](../log/READ_WORK_LOG.md)
  - 路徑／Path: `log/READ_WORK_LOG.md`
  - 摘要／Summary: This directory is the project-level work-log center for `alife-platform`. Use it as the default convention when adding or updating future project notes.
  - 標籤／Tags: clone, asal, git

- [Codex 工作整理](../log/codex_log.md)
  - 路徑／Path: `log/codex_log.md`
  - 摘要／Summary: 截至 `2026-04-22`，這個 repo 的工作日誌可以分成兩段：
  - 標籤／Tags: clone, asal, nca, lenia, git, openclip

- [Gemini Agent Session Log: Handover Summary / Gemini 代理會話日誌：交接總結](../log/gemini_log.md)
  - 路徑／Path: `log/gemini_log.md`
  - 摘要／Summary: The primary objective of this session was to advance the `alife-platform` project by addressing the identified gaps in its Phase 0 foundational architecture and integrating real al…
  - 標籤／Tags: clone, asal, git, openclip

## 匯入歷史 / Imported ASAL history

### 2026-04-13

- [2026-04-13 Latest Progress Update](../research/asal_engine/history/log/2026-04-13/latest_progress_update.md)
  - 路徑／Path: `research/asal_engine/history/log/2026-04-13/latest_progress_update.md`
  - 摘要／Summary: Read prior work logs without modifying them, then consolidate the current known
  - 標籤／Tags: cuda, gpu, jetson, json, model, openclip, runtime, summary, warning, wrapper

- [2026-04-13 Previous Work Summary](../research/asal_engine/history/log/2026-04-13/previous_work_summary.md)
  - 路徑／Path: `research/asal_engine/history/log/2026-04-13/previous_work_summary.md`
  - 摘要／Summary: Summarize the key work already completed before today so the current ASAL
  - 標籤／Tags: cuda, gpu, jetson, json, model, openclip, power, runtime, summary, warning, wrapper

### 2026-04-03

- [2026-04-03 aggressive](../research/asal_engine/history/log/2026-04-03/aggressive.md)
  - 路徑／Path: `research/asal_engine/history/log/2026-04-03/aggressive.md`
  - 摘要／Summary: › 系統出現 system throttled due to over-current
  - 標籤／Tags: gpu, jetson, model, openclip, power

- [2026-04-03 local model](../research/asal_engine/history/log/2026-04-03/local_model.md)
  - 路徑／Path: `research/asal_engine/history/log/2026-04-03/local_model.md`
  - 摘要／Summary: • 本機目前快取到的是這個模型：
  - 標籤／Tags: model

- [2026-04-03 Python Wrapper And Warning Fix](../research/asal_engine/history/log/2026-04-03/warning_fix_and_python_wrapper.md)
  - 路徑／Path: `research/asal_engine/history/log/2026-04-03/warning_fix_and_python_wrapper.md`
  - 摘要／Summary: Restore the original plain command style:
  - 標籤／Tags: cuda, openclip, warning, wrapper

### 2026-04-02

- [2026-04-02 Summary JSON Runtime Field Update](../research/asal_engine/history/log/2026-04-02/json_runtime_field_update.md)
  - 路徑／Path: `research/asal_engine/history/log/2026-04-02/json_runtime_field_update.md`
  - 摘要／Summary: Record per-run wall-clock duration directly inside each generated `summary.json`.
  - 標籤／Tags: json, runtime, summary

### 2026-04-01

- [2026-04-01 Jetson Environment Progress Log](../research/asal_engine/history/log/2026-04-01/jetson_env_progress.md)
  - 路徑／Path: `research/asal_engine/history/log/2026-04-01/jetson_env_progress.md`
  - 摘要／Summary: Goal:
  - 標籤／Tags: cuda, gpu, jetson, json, model, openclip, runtime, summary, warning, wrapper

- [2026-04-01 Jetson GPU Runtime Recovery Checklist](../research/asal_engine/history/log/2026-04-01/jetson_gpu_runtime_recovery.md)
  - 路徑／Path: `research/asal_engine/history/log/2026-04-01/jetson_gpu_runtime_recovery.md`
  - 摘要／Summary: Resolve the remaining system-level Jetson GPU runtime failure after Python package repair.
  - 標籤／Tags: cuda, gpu, jetson, openclip, runtime

- [2026-04-01 Jetson Recovery Checklist](../research/asal_engine/history/log/2026-04-01/jetson_recovery_checklist.md)
  - 路徑／Path: `research/asal_engine/history/log/2026-04-01/jetson_recovery_checklist.md`
  - 摘要／Summary: Restore a usable Jetson Python/CUDA environment for ASAL on:
  - 標籤／Tags: cuda, gpu, jetson, json, model, openclip, runtime, summary, warning

### 未註日期 / Undated

- [How To Update Work Logs](../research/asal_engine/history/log/READ_WORK_LOG.md)
  - 路徑／Path: `research/asal_engine/history/log/READ_WORK_LOG.md`
  - 摘要／Summary: This file records the working rules for updating entries under `log/`.
  - 標籤／Tags: jetson, runtime, summary

### 2026-11-22

- [2026-11-22 人工細胞流程文獻彙編、模擬計畫與生命體過程定義 / Artificial cell survey, simulation plan and life-form process definition](../log/2026-11-22/artificial_cell_survey_and_plan.md)
  - 路徑／Path: `log/2026-11-22/artificial_cell_survey_and_plan.md`
  - 摘要／Summary: Plan 43/44/45 added (survey C, simulation plan B for review, life-form process definition); 59 citations verified via Crossref/arXiv/Europe PMC (47 local OA PDFs + 12 non-OA DOIs); 10 new OA PDFs downloaded (4 off-topic removed same day), library 6,130 -> 6,140, mirrored to Ubuntu with 11/11 sha256 match; no simulation code written, nothing run on the Jetson.
  - 標籤／Tags: plan43, plan44, plan45, artificial-cell, literature, survey, simulation-plan, life-form

- [2026-11-22 人工細胞模擬 M0–M3（Jetson, CPU+GPU 全頻）/ Artificial cell simulation M0–M3 on the Jetson](../log/2026-11-22/artificial_cell_sim_m0_m3.md)
  - 路徑／Path: `log/2026-11-22/artificial_cell_sim_m0_m3.md`
  - 摘要／Summary: Plan 44 M0-M3 implemented on the Jetson Orin (JetPack 6.2.x, CUDA 12.6, torch 2.8.0 jetson wheel, GPU proven at 642.3 GFLOP/s). Commits 626283b/a4ffdc1/6765bd5 pushed via the Mac (dd1b1ae..6765bd5). Jetson suite 302 OK / 10 skipped (was 282/9), 20 new tests. Gates measured: M1 1.12% error and CV ratio 1.085; M2 closure 0.0 and 1 ATP/bp; M3 4,336 cells median 105.1 min, 100% inside 88-112 min, 0.31 s wall per CPU cycle, 27.2 s per 4,096-cell GPU batch. Full load: 50,052 cell cycles in 302.4 s, CPU 75.1% mean (100% peak per core), GPU GR3D 32.6% mean (99% peak), RAM peak 5,495/7,620 MB, tj 63.75 C, 18.3 W peak. k_lipid is CALIBRATED to the cited 105 min, so the M3 doubling gate is a dispersion check. jetson_clocks needs a sudo password and was not run. runs/ synced to the Mac with 11/11 sha256 match.
  - 標籤／Tags: plan44, cell-sim, jetson, cuda, gpu, m0-m3, gates, measured

- [2026-11-23 ALife 模擬世界規格書 W0（Plan 46–48）與分學科文獻庫 / ALife simulated world spec W0 (Plans 46–48) and discipline-sorted library](../log/2026-11-23/alife_world_spec_w0.md)
  - 作者・時間 / Author・time: Grok Bot ALife Project - Andreeva, 2026-11-23 09:59 Asia/Taipei
  - 路徑／Path: `log/2026-11-23/alife_world_spec_w0.md`（開工檢查點 / start checkpoint: `log/2026-11-23/alife_world_spec_start.md`）
  - 摘要／Summary: ZH：Lex 新構想（02:15–02:31）的模擬世界規格 W0：Plan 46（總覽、多尺度 R0–R6、世界層、計算預算、模組地圖、觀察介面、Codex/Gemini 協作與署名協定、W0–W14 門檻、決策 F1–F15）、Plan 47（前期：起源到死亡、疾病、免疫、醫療、延壽）、Plan 48（中後期：心理、群體、物種與種族、文化、經濟、國家），共 1,347 行，中英全文；181 個引用全部經 Crossref/arXiv 驗證（6 筆憑記憶的 DOI 錯誤已更正）；docs/PDF/World 13 個學科資料夾新增 34 份合法 OA PDF（797 頁），既有庫 8 份，無 OA 95、被擋 44；無程式、無模擬、無提交。EN: Spec W0 of Lex's simulated world (idea 02:15–02:31): Plan 46 (overview, multi-scale R0–R6, world layer, compute budget, module map, observation UI, Codex/Gemini collaboration and attribution protocol, W0–W14 gates, decisions F1–F15), Plan 47 (early phase: origin to death, disease, immunity, medicine, longevity), Plan 48 (mid/late: psychology, groups, species and races, culture, economy, nations); 1,347 lines, full Chinese and English; all 181 citations verified via Crossref/arXiv (6 DOIs from memory corrected); docs/PDF/World 13 discipline folders with 34 new legal OA PDFs (797 pages), 8 in the existing library, 95 no OA, 44 blocked; no code, no simulation, no commit.
  - 標籤／Tags: plan46, plan47, plan48, alife-world, spec, literature, observation-ui, collaboration

- [2026-11-23 人工細胞模擬 M4–M7 與 Plan 45 完成結果與交接 / Artificial cell simulation M4–M7 and Plan 45 results and handoff](../log/2026-11-23/artificial_cell_sim_m4_m7_results.md)
  - 作者・時間 / Author・time: Grok Bot ALife Project - Andreeva, 2026-11-23 09:25 Asia/Taipei
  - 路徑／Path: `log/2026-11-23/artificial_cell_sim_m4_m7_results.md`
  - 摘要／Summary: run 20261123_0516 完成（05:16–08:40，錯誤 0）：M0–M3 重驗 PASS（倍增中位 6,299 s）；M4 PASS（1,024×12 代，體積偏差 p95 0.0428，位置 p95 0.0214，倍增 6,304 s）；M5 PASS（12,096 筆，突變率 0.048702，蛋白倍數 2.000）；M6 PASS（削弱下降 0.2554，恢復 117%，上升 ≥318 SD；無代價上限為注意事項）；M7 重算 identical；P8 PASS（0 復活）；P7 無回應；全頻 v2 GPU 90.0%、585.5 cells/s vs 20261122_1854 32.6%、165.5 cells/s；整個 run CPU 97.8%、GPU 76.9%、tj 峰值 67.69 °C、RAM 峰值 5,425 MB / run 20261123_0516 complete (05:16–08:40, 0 errors): M0–M3 re-gate PASS (median doubling 6,299 s); M4 PASS (1,024×12 gens, volume dev p95 0.0428, site p95 0.0214, doubling 6,304 s); M5 PASS (12,096 records, mutation 0.048702, protein fold 2.000); M6 PASS (weakened drop 0.2554, recovery 117%, rise ≥318 SD; cost-free ceiling is a caveat); M7 recompute identical; P8 PASS (0 revivals); P7 no response; full-load v2 GPU 90.0%, 585.5 cells/s vs 20261122_1854 32.6%, 165.5 cells/s; whole run CPU 97.8%, GPU 76.9%, tj peak 67.69 °C, RAM peak 5,425 MB
  - 標籤／Tags: plan44, plan45, cell-sim, jetson, results, m4-m7, handoff

- [2026-11-23 細胞大小棘輪修正（adder）與第三次開跑 / Cell-size ratchet fix (adder) and third launch](../log/2026-11-23/artificial_cell_sim_adder_size_fix.md)
  - 作者・時間 / Author・time: Grok Bot ALife Project - Andreeva, 2026-11-23 05:20 Asia/Taipei
  - 路徑／Path: `log/2026-11-23/artificial_cell_sim_adder_size_fix.md`
  - 摘要／Summary: M6 無突變祖先族群倍增 30 代內 6,315→6,383 s：舊分裂規則（面積達出生 2 倍）在 dt=10 s 有大小棘輪（出生面積每代 +0.027%）；改 adder 規則（Taheri-Araghi 2015, PMC4323405），30 代倍增 6,290–6,320 s 無趨勢；32 測試 OK；提交 ab1da90、1d8520a；停 run 20261123_0340（M4/M5/P8 PASS 保留比較），05:16 新 run 20261123_0516 / M6 mutation-free ancestral doubling drifted 6,315→6,383 s in 30 generations: the old division rule (area reaches 2× birth) ratchets size at dt=10 s (+0.027% birth area per generation); switched to the adder rule (Taheri-Araghi 2015, PMC4323405), 30 generations at 6,290–6,320 s with no trend; 32 tests OK; commits ab1da90, 1d8520a; run 20261123_0340 stopped (M4/M5/P8 PASS kept for comparison), new run 20261123_0516 at 05:16
  - 標籤／Tags: plan44, plan45, cell-sim, jetson, fix, adder

- [2026-11-23 腺苷酸池不再生修正與 M4–M7 重新開跑 / Adenylate-pool regeneration fix and M4–M7 relaunch](../log/2026-11-23/artificial_cell_sim_adenylate_salvage_fix.md)
  - 作者・時間 / Author・time: Grok Bot ALife Project - Andreeva, 2026-11-23 03:45 Asia/Taipei
  - 路徑／Path: `log/2026-11-23/artificial_cell_sim_adenylate_salvage_fix.md`
  - 摘要／Summary: 腺苷酸池（ATP+ADP）每次分裂減半且不再生，譜系每代變慢（M4 每代 6,420→9,240→11,760 s）；03:36 停舊 run 20261123_0215，加入核苷酸回收與平衡生長創始蛋白、k_lipid 重校 0.1258；3 譜系×8 代倍增 102.1–108.3 分、蛋白倍數 1.95–2.03；31 測試 OK；提交 e1ba630、3acf6ce；03:40 新 run 20261123_0340 / Adenylate pool (ATP+ADP) halved every division and never re-made, lineages slowed each generation (M4 6,420→9,240→11,760 s per gen); old run 20261123_0215 stopped 03:36; nucleotide salvage + balanced-growth founder proteome, k_lipid recalibrated 0.1258; 3 lineages × 8 gens doubled in 102.1–108.3 min, protein fold 1.95–2.03; 31 tests OK; commits e1ba630, 3acf6ce; new run 20261123_0340 at 03:40
  - 標籤／Tags: plan44, plan45, cell-sim, jetson, fix, adenylate

- [2026-11-23 人工細胞模擬 M4–M7 開跑 / Artificial cell simulation M4–M7 run start](../log/2026-11-23/artificial_cell_sim_m4_m7_start.md)
  - 作者・時間 / Author・time: Grok Bot ALife Project - Andreeva, 2026-11-23 03:16 Asia/Taipei
  - 路徑／Path: `log/2026-11-23/artificial_cell_sim_m4_m7_start.md`
  - 摘要／Summary: ZH：M4–M7 與 Plan 45 在 Jetson tmux `cell_sim` 開跑；新版 CUDA graph 引擎全頻 GPU 平均 91.0%（舊版重跑 31.3%，且一個 GPU 行程 OOM）；M4 第一次嘗試的小細胞死亡已找出根因並重跑；重跑後 CPU 99.5%、GPU 97.5%。EN: M4–M7 and Plan 45 started in tmux `cell_sim` on the Jetson; the new CUDA-graph engine reached a 91.0% mean GPU load (old engine rerun 31.3%, one GPU process OOM); the M4 attempt-1 minicell death was traced to its root cause and rerun; after the restart CPU 99.5%, GPU 97.5%.
  - 標籤／Tags: plan44, plan45, cell-sim, jetson, m4, m5, m6, m7, gpu-full-load

- [2026-11-23 Mac↔Jetson 全量雙向同步完成 / Mac↔Jetson full bidirectional sync complete](../log/2026-11-23/mac_jetson_full_sync_result.md)
  - 作者・時間 / Author・time: Grok Bot ALife Project - Andreeva, 2026-11-23 17:0x Asia/Taipei
  - 路徑／Path: `log/2026-11-23/mac_jetson_full_sync_result.md`
  - 摘要／Summary: ZH：7 個資料夾（共 35,357 檔）雙向同步完成，sha256 全部一致；耗時 2h06m03s；腳本 DIFF 為排序差異，已用 LC_ALL=C 重驗。EN: 7 folders (35,357 files) synced both ways, all sha256 identical; 2h06m03s; script DIFFs were sort-order artifacts, re-verified with LC_ALL=C.
  - 標籤／Tags: sync, mac, jetson, sha256


## 2026-11-25 / Progress and collaboration review

- [1. 人工生命進度與協作 summary / ALife progress and collaboration summary](../log/2026-11-25/1.progress_collaboration_summary.md)：區分保存PASS、原文驗收落差、世界送審、Gemma/語音/Avatar限制、指定協作視窗及本輪同步證據。 / Separates recorded PASS, original-gate discrepancies, world specifications, model/voice/avatar limits, collaborator delivery and current sync evidence.

- [2. 模擬世界主軸補充與摘要更正 / World-scope supplement](../log/2026-11-25/2.simulated_world_scope_correction.md)：完整世界構想、三份規格、觀察與模擬時間、協作者核對；區分Lex要求與Andreeva提案。 / Full world concept, specifications, observation/clock and collaborator review, distinguishing requirements from proposals.

- [3. 完整世界架構與三方討論 / Complete-world architecture and actual joint discussion](../log/2026-11-25/3.world_architecture_triparty_review.md)：Lex明確授權Plan49；保留完整世界願景、科學與工程重審、primary查證、具名實際傳遞/待補、內部審查與真正三方分開。 / Authorized Plan49 draft, full-world scope, scientific/engineering review, primary sources and attributed delivery/pending evidence; internal aids are not the actual three-party discussion.

### 2026-11-26

- [2026-11-26 Mac↔Jetson 雙向全量同步 / Mac↔Jetson bidirectional full-project sync](../log/2026-11-26/mac_jetson_bidirectional_sync.md)
  - 作者・時間 / Author・time: Grok Bot ALife Project - Andreeva, 2026-11-26 14:20 Asia/Taipei
  - 路徑／Path: `log/2026-11-26/mac_jetson_bidirectional_sync.md`
  - 摘要／Summary: ZH：全專案雙向同步完成。Mac→Jetson 149,136 檔、69.770 GiB、1h04m31s、結束碼 0；Jetson→Mac 獨有 0.992 GiB／46 秒，另 209 個較新檔內容相同、1 秒更新時間戳；sha256 MATCH 229,121 + 目錄符號連結 28，DIFF 2（有意保留的 chroma），類型不符 12，無缺檔；未刪檔、未提交。EN: Full-project bidirectional sync complete. Mac→Jetson 149,136 files, 69.770 GiB, 1h04m31s, rc 0; Jetson→Mac 0.992 GiB Jetson-only in 46s plus 209 newer identical files in 1s; sha256 MATCH 229,121 + 28 directory symlinks, DIFF 2 (chroma left untouched), 12 type mismatches, no missing files; no deletes, no commit.
  - 標籤／Tags: sync, mac, jetson, sha256


- [2026-11-26 ALife 近期研究整理 / ALife recent research summary](../log/2026-11-26/alife_recent_research_summary.md)
  - 作者・時間 / Author・time: Grok Bot ALife Project - Andreeva, 2026-11-26 15:05 Asia/Taipei
  - 路徑／Path: `log/2026-11-26/alife_recent_research_summary.md`
  - 摘要／Summary: ZH：唯讀整理 11-15 至 11-26 的 ALife 近期研究（來源皆為檔案路徑）：細胞 run 20261123_0516 保存閘門 PASS 但嚴格原文 M4 不通過（最大體積偏差 0.924745、最大位點偏移 0.462373）；Plan 46–48 世界規格（1,347 行）與 Codex 的 Plan 49 草案（613 行）；文獻庫 181 筆（34 份新 PDF、797 頁）；Codex↔Andreeva 的 A–H、D1 兩 profile、預算凍結、體細胞基因治療移 D3 共識；Gemini T0001 尚未送達；4 組程式缺陷未修；等 Lex 決定 Q1–Q6、F1–F16（Plan 49 併為 U01–U19）；11-26 同步 sha256 MATCH 229,121。未改程式、未跑模擬、未 commit。 EN: Read-only consolidation of recent ALife research, 11-15 to 11-26 (every number sourced to a file path): cell run 20261123_0516 recorded gates PASS but strict original-wording M4 fails (max volume deviation 0.924745, max site offset 0.462373); Plans 46–48 world specification (1,347 lines) and Codex's Plan 49 draft (613 lines); literature library of 181 entries (34 new PDFs, 797 pages); Codex↔Andreeva agreements on A–H, two D1 profiles, frozen budgets, somatic gene therapy moved to D3; Gemini T0001 not yet delivered; 4 groups of code defects unfixed; Q1–Q6 and F1–F16 awaiting Lex (merged into U01–U19 by Plan 49); 11-26 sync sha256 MATCH 229,121. No code change, no simulation, no commit.
  - 標籤／Tags: research-summary, cell-sim, world-spec, plan49, collaboration, sync
