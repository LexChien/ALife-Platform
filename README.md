# ALife-Platform

## 文件署名與日期 / Document authorship and date

本節撰寫 / Section author：Codex ALife（Mac）｜日期 / Date：2026-12-11（Asia/Taipei）

每份文件都在標題下寫明實際撰寫者的完整名稱與撰寫日期（YYYY-MM-DD，台北時間）。共同撰寫時列出各位作者；修訂既有文件時保留原作者與原日期，另列本次編修者及修訂日期。

Every document names its actual author or coauthors and its Taipei calendar date below the title. Revisions retain the original attribution and date and identify the editor and revision date.

## ALife 專案統籌（2026-12-11）

Lex 指定 **Grok Bot 李雅英** 統籌 ALife。Grok Bot ALife（ALife Project - Andreeva）、Codex ALife、Codex 李雅英的專案問題、程式修改、參數新增及策略調整，均先向 Grok Bot 李雅英詢問。[公告原文](docs/workflow/alife_world49_discussion/messages/ALIFE-COORD-20261211-01.md)

Grok Bot 李雅英 coordinates ALife. Grok Bot ALife, Codex ALife and Codex 李雅英 consult her on project questions, code changes, new parameters and strategy adjustments.

<!-- aiwork-three-party-roles-20261126:v2 -->
## GrokBot、Codex、Gemini 完整分工｜現行接手規則

整理：Codex；2026-11-26 v2。三方責任與 Gemini 內部模型配置一併執行，不能只列模型名稱就當完成分工。

| 協作者 | 主責 | 必須交付與責任邊界 |
| --- | --- | --- |
| **GrokBot** | **研究、創作／方案企劃、獨立反例覆核** | 查證選題與來源，提出總綱／卷綱、人物成長、伏筆與節奏；工程提出方案取捨、反例及故障驗收，音樂提出概念與素材方向。交付具名企劃、來源／取捨、關鍵問題與具體修訂建議；對已分配的高風險或爭議處獨立覆核，不重做已閉合全文。具本機權限並已分工時才執行本地工作，不與其他人競寫同檔。 |
| **Codex** | **執行主責、整合、收送、追修與驗收閉合** | 主動查讀README／企劃／授權，整理唯一設定與接續來源；把任務拆成具名責任、模型／思考等級、交付物與驗收。負責已授權的本地實作、版本／差異／doc/log、核實同案視窗及受控收送，保存真正作者與完整回覆。協調原作者回修，核對內容審查與全部必要改差；格式／字數／SHA另驗。合格版本才收production，發布／部署／交易等另按既有授權。不得擅自接管既定正文主筆。 |
| **Gemini** | **單章／單篇邏輯骨架、分段正文與獨立內容審稿** | Carbon High／Neon High定約500字骨架與防漏洞表；沿Lex對同版企劃／骨架核可後，Neon Medium／Hydrogen Medium分段正文；Carbon Medium在全新、已核實屬本案的審稿對話抓漏，只列問題、位置與局部修法。交付完整骨架／正文／審稿原文及實際可讀範圍。產品、模型與思考等級須實核；沒有本機操作能力的對話只分析收到的完整資料，不能冒已讀磁碟或已執行。 |

**任務交接順序：** GrokBot提出企劃與關鍵反例 → Codex核對來源、授權並建立具名工作包 → Gemini按階段定骨架／分段產文／新對話抓漏 → GrokBot按已分配範圍獨立覆核關鍵問題 → 原作者必要回修 → Codex核全部改差與驗收，依授權收錄／交付。工程、音樂等沿本案已定實作主責及驗收，不把寫作模型流程硬套所有小修。

每輪在本案log／檢查點明列「任務主責、實際作者／唯一編修者、獨立審者、模型與實際思考設定、來源版本、交付物、驗收人與下一步」。一項工作一位明確主責；分工內例行處理自主完成，不反覆向Lex問已核可事項。Lex決定範圍與取捨，不是三方反覆轉貼者。換主筆／替代方案須沿已核授權，不以某方失聯為由悄悄換人。

每個新視窗先完整讀本案README、AGENTS、現行PLAN／最新授權／檢查點與完整本案規則再做。缺來源由執行者查找；不借別案窗口，不把傳檔／ACK／雜湊核對冒成全文審或業務完成。只分析新增問題、局部回修，不三方輪流重寫同一稿；純ACK不循環，空輪不新增模型詢問。既有停筆、退役、風控、工具能力與發布限制保留。

### English mirror — complete team responsibilities

| Collaborator | Ownership and deliverables |
| --- | --- |
| **GrokBot** | Research verified sources; propose creative or technical direction, whole-work/volume outlines, character arcs, foreshadowing, pacing, trade-offs and failure cases. Deliver attributed proposals and concrete independent review findings within the assigned scope. Local execution requires verified capability and an explicit file owner; never compete for the same file. |
| **Codex** | Own execution and integration: read the existing rules and authority, reconcile canonical sources, assign named owners/models/deliverables/acceptance, implement authorized local work, manage versions and complete records, and perform identity-checked delivery. Coordinate revisions by the original author, verify every necessary review fix, and separately check format/counts/hashes. Only accepted versions enter production; publication, deployment and trading retain their own authorization. Do not silently take over an assigned prose author. |
| **Gemini** | Produce a short logical skeleton with Carbon/Neon High, then segmented prose with Neon/Hydrogen Medium after the applicable Lex approval. Review the complete text in a fresh verified project conversation using Carbon Medium, returning located issues and local fixes. Report actual readable scope and verify product/model/thinking settings. A chat without local access cannot claim disk reads or execution. |

Handoff: GrokBot proposal/counterexamples → Codex source and scope validation/work package → Gemini staged production and review → assigned GrokBot independent checks → original-author revisions → Codex acceptance and authorized delivery. Engineering and music retain their project-specific implementers and checks.

Record the task owner, actual author/file owner, independent reviewer, model/thinking setting, source version, deliverable, acceptance owner and next step. One accountable owner per task; reuse existing approvals rather than making Lex repeat them. New windows must read the project README, AGENTS, current plan/authority/checkpoint and complete applicable rules before work. Preserve project identity, stops and risk controls. No repeated full rewrites, health prompts or circulating pure acknowledgments; receipt and hashes never substitute for substantive review or completed work.
<!-- /aiwork-three-party-roles-20261126:v2 -->

本案完整規則：[docs/AIWORK_EXECUTION_RULES.md](docs/AIWORK_EXECUTION_RULES.md)；現行來源SHA-256：`eb268dc4bfd9880f72bea663e4dc47e34e526634466448b4652e2e21240ef554`。下方v1雜湊與舊狀態保留歷史，當前分工以本節及Lex最新明令為準。



<!-- aiwork-execution-entry-20261126:v1 -->
## 新視窗先讀再做｜AIWorkFramework 現行模型分工

**第一步完整讀本README，再讀本案AGENTS、現行PLAN／最新指令與檢查點，以及[docs/AIWORK_EXECUTION_RULES.md](docs/AIWORK_EXECUTION_RULES.md)。未完成不派工、不寫正文或執行業務。使用者不必在每個新視窗重講。**

本案實際根：`${ALIFE_MAC_ROOT}`（見 `.env.example`）。父目錄／其他案的身分、Notebook與會話不可套入；最新授權、暫停及已完成狀態沿原案保留，這次只落實文件規則。

深度寫作固定三階段：**Carbon High／Neon High先定約500字骨架與防漏洞表 → 沿已有Lex核可後，由Neon Medium／Hydrogen Medium分段正文 → Carbon Medium在全新且已核實屬本案的審稿對話抓漏，只改局部。** 不得漏掉前置核可、以收件ACK冒全文審，或自行改由Codex主筆來冒流程完成。已有同版企劃核可不重問。

Codex／具權限Grok負責本地實作、來源、紀錄與受控收送；Gemini按階段做骨架／正文／覆核。工程、音樂等沿本案既定PLAN與驗收；簡單改動不強加長文程序。讀本案完整相關Notebook來源或核版本的本地同源全文，不能把binding／manifest或檢索片段冒全文已讀。

開工前在本案log記實際chat/session、已讀檔案／版本SHA、授權範圍、模型／思考設定、驗收與接續點。模型／額度失敗先查原因及局部修補，不盲重試、跨案借窗或反覆重寫。純ACK不廣播、空輪不問健康，沒有實測不宣稱省Token百分比。

通用企劃來源：`${ALIFE_AIWORK_ROOT}/doc/PROPOSAL_2026-11-26.md`、`${ALIFE_AIWORK_ROOT}/PROTOCOL.md`；本地同源規則SHA-256：`5fe8f5caf72f5832a34e27944c7ff39ecd9ed0264a8ff2d5e2b6068958e636cf`。逐項門檻與產品／角色界線見上列本案規則全文。舊文中的衝突建議保留歷史，以本節與Lex最新明令為準。
<!-- /aiwork-execution-entry-20261126:v1 -->

<!-- aiwork-execution-entry-20261126:english:v1 -->
## New windows: read first, then work — English mirror

First read this project's complete, single README, then AGENTS, its current PLAN, the latest instructions and checkpoint, and the local AIWORK_EXECUTION_RULES.md linked above. Do not delegate, draft substantive content or execute business before this reading and the named handoff check are complete. Lex does not need to repeat existing rules in every window.

Use this exact project root. Do not import another project's identity, Notebook or conversation. Existing permissions, pauses and completed states remain in force; this update installs documentation rules only.

Deep writing has three stages: Carbon High or the project's approved Neon High establishes an approximately 500-word argument or chapter skeleton and failure checks; obtain Lex's approval for that version or an already approved batch plan; Neon Medium or Hydrogen Medium drafts in sections; Carbon Medium independently reviews the complete draft in a new, verified conversation belonging to this same project, reporting issues and local repairs. Existing same-version approval is reused. Receipt ACKs are not full review. Do not replace the assigned author with Codex or Grok and claim the prescribed workflow was completed.

Codex or authorized local Grok handles implementation, sources, records and controlled communication. Gemini follows the approved skeleton/drafting/review role. Engineering and music retain their existing plans and acceptance criteria; simple changes do not require a long article. Read complete relevant Notebook sources or the complete, version/SHA-verified local source files. A binding, upload manifest, source count or retrieval fragment does not prove complete reading.

Before business, log the real chat/session, read files and version/SHA, authorization and stopping point, model/reasoning settings, acceptance and exact continuation point. Investigate a model/quota failure and repair the specific problem; do not blindly retry, borrow another project's chat or regenerate complete work. Pure ACKs are not rebroadcast; empty checks do not request health analysis. No measured usage means no claimed Token-saving percentage.

The shared proposal/protocol and canonical Chinese policy SHA are listed above. Preserve historical wording; this current entry and Lex's latest explicit instruction govern conflicts. This documentation update does not activate business, schedules, routing, deployment, publishing or trading.
<!-- /aiwork-execution-entry-20261126:english:v1 -->


## Local progress as of 2026-09-21 / 本機進度

ZH：本機文件入口見 [最新進度](docs/STATUS.md)、[待辦](context/TASKS.md)。9/20：101 tests OK、HTTP 3/3、NCA/Lenia 4/4、接觸轉化敘事 3/3。Mac 已推送 heartbeat／DNA／`gemma_web` launcher（`ad5371d`）；本合併把 Linux Plan 23–25 進度疊上該遠端基底。

EN: See STATUS and TASKS for local docs. Sep 20: 101 tests OK, HTTP 3/3, NCA/Lenia 4/4, contact-conversion 3/3. Mac pushed heartbeat/DNA/gemma launcher (`ad5371d`); this merge rebases Linux Plan 23–25 progress onto that remote base.

`ALife-Platform` is a local-first research and integration repository that combines:

It currently combines:

- `ASAL`: artificial-life search, morphology scoring, narrative phase control,
  and exported organism artifacts
- `Digital Clone`: persona, short-term memory, retrieval, prompt construction,
  and consistency evaluation
- `GenAI`: local LLM integration, multimodal generation scaffolding, and
  evaluation artifacts
- `Gemma Web`: a browser prototype that connects ASAL progress, Digital Clone
  memory, local Gemma inference, and voice interaction into an early artificial
  life console

This repository is not only planning material. It contains runnable CLI
entrypoints, tests, local web UI code, and tracked `runs/` artifacts that show
actual execution state.

## Current State

Working now:

- ASAL run artifacts are available under `runs/asal/`.
- The latest ALife web prototype reads ASAL run summaries and serves organism
  images/GIFs through `/api/life` and `/artifacts/asal/...`.
- Local Gemma inference is wired through `llama.cpp` subprocess integration.
- The Gemma web UI supports text chat, browser microphone capture, browser
  speech playback, visible avatar state, and ASAL progress panels.
- Digital Clone memory is used in the web prototype for short local interaction
  continuity.
- Test coverage exists for LLM cleanup, web service behavior, and ASAL life
  state indexing.

Still incomplete:

- The visible body is currently ASAL organism artifacts, not a finished human-like avatar.
- Digital Clone is still a lightweight local memory/persona layer, not a production identity system.
- Many subsystems remain baseline-quality; ASAL substrate coverage is still narrow.
- GenAI includes local image/speech adapters; media-quality acceptance remains incomplete.
- Voice input depends on browser/OS runtime support.

## Public Repository Rules

`runs/` validation/demo artifacts may be tracked when they prove current progress.

`docs/` and `log/` are local planning/handoff areas (often via `.git/info/exclude`). Do not publish `.venv/`, `.chroma_db/`, `models/**/*.gguf`, `third_party/llama.cpp/` build outputs, or `__pycache__/`.

## Repository Layout

```text
apps/                  CLI and local server entrypoints
configs/               YAML configs for ASAL, Digital Clone, and GenAI
context/               Small tracked project context files
core/                  Shared config, runtime, logging, storage, tracking
digital_clone/         Persona, memory, retrieval, prompt, evaluation modules
evaluation/            Shared evaluation helpers
foundation_models/     Foundation model adapters
genai/                 LLM, multimodal, image, voice, and web service modules
model_specs/           Model metadata/specification files
models/                Local model directory skeleton; large weights stay local
research/asal_engine/  ASAL engine, substrates, scoring, visualization
runs/                  Tracked run outputs and validation/demo artifacts
tests/                 Unit and integration-style tests
tools/                 Runtime helpers and local utility scripts
web/gemma_chat/        Browser UI for the ALife/Gemma prototype
```

## Environment

Create a Python environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

On the current macOS workspace, `/usr/bin/python3` is often the safer runtime
for the local web server because an existing checked-in `.venv` may not match
the host architecture.

## Run Tests

Targeted validation used by the current web prototype:

```bash
/usr/bin/python3 -m unittest \
  tests.test_life_state \
  tests.test_gemma_web_service \
  tests.test_chat_gemma \
  tests.test_llm_adapter
```

Run the broader test suite:

```bash
python -m unittest discover -s tests
```

Check frontend syntax:

```bash
node --check web/gemma_chat/app.js
```

## ASAL

ASAL is the artificial-life search and artifact layer.

Run a baseline ASAL search:

```bash
python apps/asal_cli.py --config configs/asal/target_cell.yaml
```

Run the narrative cell-fusion profile:

```bash
python apps/asal_cli.py \
  --config configs/asal/target_cell_fusion_narrative.yaml \
  --profile cpu_tiny
```

Run ASAL evaluation:

```bash
python apps/eval_cli.py asal \
  --config configs/asal/target_cell_eval.yaml
```

Important outputs:

- `runs/asal/<run_id>/summary.json`
- `runs/asal/<run_id>/best.gif`
- `runs/asal/<run_id>/best.png`
- `runs/asal/<run_id>/narrative_summary.json`
- `runs/asal/<run_id>/phase_keyframes/*.png`

The current ALife web prototype uses these artifacts as the visible organism
body and project-progress source.

## Digital Clone

Run the baseline clone workflow:

```bash
python apps/clone_cli.py \
  --config configs/clone/clone_baseline.yaml
```

Run clone evaluation:

```bash
python apps/eval_cli.py clone
python tools/run_clone_eval.py \
  --config configs/clone/clone_eval_dataset.yaml
```

Current role in the web prototype:

- stores short local interaction memory
- provides retrieved context to the Gemma request
- does not claim full long-term identity or production-grade memory

## GenAI And Gemma

Run dummy GenAI baseline:

```bash
python apps/genai_cli.py \
  --config configs/genai/genai_baseline.yaml
```

Run local Gemma path:

```bash
python apps/genai_cli.py \
  --config configs/genai/gemma_llama_cpp.yaml \
  --profile cpu_smoke
```

Run direct Gemma chat:

```bash
python tools/chat_gemma.py \
  --config configs/genai/gemma_llama_cpp.yaml \
  --profile cpu_smoke \
  --max-tokens 160 \
  --temperature 0.2 \
  --save-run
```

Local model expectations:

- config path: `configs/genai/gemma_llama_cpp.yaml`
- CLI shim: `tools/llama_completion`
- default local model path: `models/gemma/gemma.gguf`
- `models/gemma/gemma.gguf` is local-only and must not be committed
- `third_party/llama.cpp/` build output is local-only and must not be committed

## ALife Gemma Web Prototype

Start the local server:

```bash
./tools/run_gemma_web \
  --config configs/genai/gemma_llama_cpp.yaml \
  --profile cpu_smoke \
  --host 127.0.0.1 \
  --port 8080
```

Open:

```text
http://127.0.0.1:8080
```

Useful API endpoints:

- `GET /api/health`
- `GET /api/life`
- `POST /api/chat`
- `POST /api/reset`
- `POST /api/transcribe`
- `GET /artifacts/asal/<run_id>/<asset_path>`

The UI currently shows:

- ASAL organism GIF/image artifact
- `birth`, `split`, and `fusion` phase cards
- recent ASAL runs
- pending project tasks from tracked context files
- Gemma chat with ASAL/Digital Clone context
- browser voice controls and speech playback

Web server artifacts are stored under:

```text
runs/chat_gemma_web/<timestamp>/
```

## Runs And Artifacts

Tracked run folders are intentional. They are the evidence trail for what the
system has actually produced.

Current public artifact categories:

- `runs/asal/`: ASAL organism images, GIFs, summaries, narrative scores
- `runs/digital_clone/`: clone evaluation outputs
- `runs/genai/`: GenAI/Gemma outputs and reports
- `runs/chat_gemma/`: direct Gemma chat outputs
- `runs/chat_gemma_web/`: local web server metadata, sessions, and voice
  transcription artifacts

Typical files:

- `summary.json`
- `server_meta.json`
- `best.gif`
- `best.png`
- `narrative_summary.json`
- `trajectory_morphology.json`
- `genai_output.json`
- `report.md`

## Runtime Notes

Config files support:

- `defaults`
- `profiles`
- `active_profile`
- `--profile <name>`
- `ALIFE_PROFILE=<name>`

Config merge order:

1. `defaults`
2. top-level config body
3. selected profile override

The local Gemma web profile currently keeps vector DB disabled for browser
prototype memory so the server can run without requiring a persistent ChromaDB
setup.

## Practical Summary

This repository currently demonstrates an early artificial-life AI shell:

1. ASAL generates and scores organism artifacts.
2. `runs/` stores those artifacts as public validation state.
3. Gemma reads the ASAL progress context.
4. Digital Clone contributes short local memory.
5. The browser UI exposes the combined system through text, voice, and visible
   organism state.

The prototype is usable as a local research console, but it must not be
described as a completed human avatar or finished artificial-life system.


<!-- lex-log-v2-20261229 -->
## 開工必讀｜全專案紀錄 V2

依 Lex 2026-12-29 的[長期記憶與提示詞](~/Documents/GrokBot/AIWorkFramework/doc/長期記憶提示詞_V2_Log_SHA256_Logbook.md)辦理。主責與子智慧體開工、接手或續作前，先讀本案 README.md、AGENTS.md、長期記憶、最近的 Logbook.md 與 Log.md，按 C 編號核對 SHA256.md。既有授權與停點維持，資料留在本案。按日分檔，跨日接續編號。

- **Log.md** 即時逐筆追加操作與智慧體派工、執行、回報、失敗及重試紀錄。
- **SHA256.md** 同步保留完整指令與多行腳本。按 C 編號可回查 Log.md 的原始字串、時間、執行者、工作目錄、退出碼與 SHA-256。
- **Logbook.md** 在結束、暫停或交接前寫明開發經過、問題、決策依據、修正、驗測結果和未解事項。引用 C 編號，三檔逐筆核對。
<!-- /lex-log-v2-20261229 -->

## 全專案長期記憶提示詞 V2｜Log.md、SHA256.md、Logbook.md（2026-12-29 起生效）

署名 / Author：GrokBot ALife (Andreeva)｜日期 / Date：2026-12-29 Asia/Taipei

本規則自 2026-12-29 起適用於 ALife-Platform 的主責智慧體與所有子智慧體，須主動執行，不等待提醒。日誌根目錄為 `log/`，時區 Asia/Taipei。每天在 `log/YYYY-MM-DD/` 分開保存 `Log.md`、`SHA256.md`、`Logbook.md`；檔名大小寫固定，舊稱 `LOG.md` 指同一份 `Log.md`。C 編號在專案內唯一且連續，從 C001 開始，跨日、換人或重啟均接續。三檔依 `.git/info/exclude` 只留本地，不上傳，不推送，也不得使用 `git add -f`。禁止在任何一份紀錄中保存金鑰、密碼、權杖及其他機密值。

This rule applies to the owner agent and all subagents from 2026-12-29. Store the three separate daily files in `log/YYYY-MM-DD/` (Asia/Taipei), linked by project-wide continuous identifiers starting at C001. These logs remain local under `.git/info/exclude` and must never be uploaded or force-added. Never store secrets in them.

### 一、開工前必讀 / Read before starting

1. 確認專案根目錄、工作目錄、分支及版本，先讀專案 README.md、AGENTS.md、長期記憶及現行計畫。
2. 開發、除錯、接手、重啟或中斷續作前，先閱讀最近的 **Logbook.md** 與 **Log.md**，再按相關 C 編號核對 **SHA256.md**。跨日或任務未結時，回查上次工作日與相關歷史。
3. 確認使用者最新要求、完成進度、已知問題、最後成功步驟、授權、停止點及待辦。先查中斷前的操作是否生效，避免重複執行。缺資料要註明，不得假裝已讀。
4. 在 Log.md 留下開工紀錄，寫明時間、已讀文件及版本、任務範圍、主責、分工與驗收標準。既有停點與權限保持不變。

Before starting or resuming work, check the repository and version, read the project documents, memory, current plan, latest Logbook.md and Log.md, verify related entries in SHA256.md, and record the start of work in Log.md.

### 二、三檔分工 / Responsibilities of the three files

| 固定檔名 / File | 用途 / Purpose | 更新時機 / When to update |
|---|---|---|
| `Log.md` | 逐筆操作及智慧體執行紀錄 / Individual operations and agent activity | 每次操作、派工、回報及驗收時即時追加 / Append at each operation, assignment, report and review |
| `SHA256.md` | 指令原文閱讀版，完整保留指令與多行腳本，附 C 編號及 SHA-256 / Full commands and their hashes | 與每筆指令同步更新 / Synchronously with each command |
| `Logbook.md` | 開發日誌，整理開發經過、問題、決策依據、修正及驗測結果 / Development journal | 完成、暫停、中斷或交接前更新 / Before completion, pause or handoff, and after interruption |

舊有紀錄保留原文與查閱路徑，必要時加索引。 / Preserve existing records and their access paths; add an index when needed.

### 三、Log.md｜逐筆操作及智慧體執行紀錄 / Operation and agent log

- 由主責者負責整合，所有智慧體在執行過程中自動、即時、依時序追加。只准追加，不覆寫或刪除歷史。更正、補登及重試各自留痕，註明原編號、原時間與補登時間。
- 每個指令批次使用專案內唯一且連續的 C 編號，例如 C001、C002。跨日、換人、重啟均接續編號。多人同時寫入時使用檔案鎖或單一寫入者，避免重號與漏記。
- 執行前記錄開始時間及時區、執行者、目的、工作目錄、分支與版本、完整指令原始字串及 SHA-256。結束後按原編號追加結束時間、退出碼、實際結果、錯誤、異動檔案及證據。背景工作記錄程序識別及最後結果。
- 智慧體紀錄須含名稱、派工內容、實際操作、工具及參數、公開回報、產物位置、採納或退件依據與驗收結果。明確區分已派工、已執行、已回報、已驗收。子智慧體無法寫入時，主責者須依可核實的紀錄代登。
- 保存使用者需求及授權原文。工具操作沒有 Shell 指令時，記錄真實工具名稱、輸入與結果，不虛構指令。失敗、取消、逾時、中斷及回滾一律保留。缺少退出碼則標記「未查到」，不得當作成功。
- 指令用可逆編碼保存。若採單行 JSON，須能還原空格、縮排、引號、管線與換行。另記重要產物的 SHA-256，清楚標明雜湊對象。

Append operations and agent activity in real time, recording commands before execution and results afterward. Preserve corrections, backfills, retries and failures, and use locks or a single writer.

### 四、SHA256.md｜指令原文閱讀版 / Readable command records

每筆指令都要以同一個 C 編號建立獨立段落，附執行者、時間、工作目錄、退出碼、SHA-256 及回查 Log.md 的位置。用完整程式碼區塊呈現原始指令、多行腳本、環境設定、引號、縮排、換行、管線、重導向及 here-document。不可只存摘要、第一行、截圖或雜湊值。

**按 C 編號回查 Log.md（舊稱 LOG.md），必須能取得原始字串、時間、工作目錄、退出碼與 SHA-256。** 未完成或未知欄位須明示。跨日完成時，標明起始與結束紀錄的日期。

雜湊以實際保存的指令原文 UTF-8 位元組計算，不含 Markdown 圍欄與標題。保留原始換行及尾端空白。若為排版補上結尾換行，須另註明原文位元組數，以便精確還原。敏感值先遮蔽，再把相同的遮蔽版寫入兩檔並計算雜湊，註明遮蔽範圍。禁止保存金鑰、密碼、權杖及其他機密值。

例如某輪有 358 筆指令批次，兩檔就須逐一對應全部 358 筆。每輪以實際數量為準，重試另編號，不湊數、不合併、不漏記。歷史指令僅供追溯，不得未核對授權就整批重跑。

Store every complete command under the same identifier in a fenced code block. Hash the UTF-8 bytes of the stored command, excluding Markdown fences. Redact sensitive values before saving identical copies in both files.

### 五、Logbook.md｜開發日誌 / Development journal

每次工作完成、暫停或交接前，由主責智慧體整理下列內容。非預期中斷時，在恢復後優先補登。 / Write these eight sections before finishing, pausing or handing off; after an unexpected interruption, backfill them first.

1. **目標與起點 / Goals and starting point**　需求、原始版本、授權範圍與驗收條件。
2. **開發經過 / Development history**　重要步驟、智慧體分工、實際貢獻及時間順序。
3. **遇到的問題 / Problems**　症狀、重現條件、影響、已確認原因及待驗假設。
4. **決策依據 / Decisions**　可查證的證據、方案取捨、選擇理由及改變決定的原因。
5. **修正方式 / Changes**　修改檔案、行為差異、備份、回滾方法及對應 C 編號。
6. **驗測結果 / Verification**　環境、修正前後數據、通過、失敗、跳過、未測項目。分列自測、獨立複驗與現場結果。
7. **版本與交付 / Versions and delivery**　Git 提交、推送、部署、重啟、停止點、交付檔案及證據位置。未執行的項目須明示。
8. **未解事項 / Open items**　已知限制、資料缺口、風險、負責人及下一步。

用 C 編號引用證據，避免複製完整指令清單。讓下一位接手者能理解問題、選擇及結果，也能回查每個操作。 / Cite C identifiers as evidence.

### 六、收尾驗收 / Final verification

對照三檔、各智慧體回報、實際檔案與版本，檢查編號、筆數、原文、退出碼及摘要。逐筆重算指令 SHA-256，確認 Log.md 與 SHA256.md 一致。Logbook.md 的結論必須有相符的執行紀錄或證據。

發現漏記立即補登，保留失敗與更正經過。交付時提供三檔位置、實際指令批次數、驗測結論及未解事項。紀錄未齊或結果未核實，不得宣稱全部完成。規則寫入、智慧體實際讀取、工具自動執行及驗收結果須分開說明。

Compare all three files with actual reports, files and versions, and recompute every command hash. Do not declare completion unless all records are complete and consistent.
