# W0 規格核對清單 / W0 specification checklist

- 作者（WHO）/ Author: Grok Bot ALife Project - Andreeva
- 時間（WHEN）/ Time: 2026-11-28 21:40 Asia/Taipei（凍結於任何 Jetson 正式 run 之前 / frozen before any formal Jetson run）
- 授權 / Authorization: Lex 2026-11-28（經上層代理轉達：核准開始 W0；21:23「給我照做，明日一早我要看結果」）/ Lex 2026-11-28 (relayed by the parent agent: W0 start approved; 21:23 "給我照做，明日一早我要看結果")
- 狀態 / Status: 實作範圍定義；U01–U19 仍待 Lex 決定，本檔只用文件預設並標「暫定」。/ Implementation scope; U01–U19 remain undecided by Lex, document defaults are used and marked PROVISIONAL.

---

## 中文版

### 1. 文件怎麼定義 W0（原文引用）
- **Plan 46 §13 W0 列**：「W0｜本規格 + 文獻庫｜Lex 核准；每個引用都能解析（Crossref/arXiv）；每份 PDF 通過 `%PDF` 與 `pdfinfo` ≥ 1 頁｜—」
- **Plan 49 §14**：「保留W0–W14科學工作包，另加D0–D5可操作交付版……W0文件已成形但原規格要求Lex核准，本文件不將它冒稱已完成全部驗收。」
- **Plan 49 §14 D0 列**：「D0 世界與觀察底盤｜環境、暫停/單步/回放、事件、個體位置尚未啟用時明示無生命｜W1基礎、W9骨架｜契約/單位/身份/持久化就緒；V01–V05與真UI流程通過」
- **Plan 49 §15.3**：「P0 契約基線：schemas、單位、ID/RNG、gate register、模型範圍……」「P1 世界核心：state/ledger/clock、CPU reference、數值基準」「P2 持久化：commits/checkpoints/恢復/commands」
- **Codex 共識（log/2026-11-26/alife_recent_research_summary.md）**：D1 分 reference 與 cell 兩個 profile；資源預算在 run 前凍結。

結論：W0 本身是「規格 + 文獻庫」的驗收門檻。所以這次交付分兩塊：(A) W0 門檻本身；(B) 下一步 D0/W1 一定要用到的最小底盤，也就是 P0 契約，加上 P1/P2 裡最小的環境核心。不做生物、不做觀察介面、不做 LV/EBM/Daisyworld。

### 2. 交付清單與門檻（門檻全文在 `world/gates/w0_gate_register.json`，已凍結）
| # | 項目 | 文件出處 | 門檻 | 實作 |
|---|---|---|---|---|
| A1 | Lex 核准 | 46 §13 | 有明確指令 | 引用 Lex 原話 |
| A2 | 每個引用可解析 | 46 §13 | 181 筆目錄全部在 Crossref/arXiv 解析；46–48 內文 `[作者 年份]` 全部對得到目錄 | `world/library_check.py` |
| A3 | 每份 PDF 有效 | 46 §13 | `%PDF` 開頭且 `pdfinfo` ≥ 1 頁，全部通過 | 同上 |
| B1 | 契約 V01 | 49 §4.1、§5、§12.2 | 雙 writer 拒絕、單位維度錯拒絕、ID 不重用 | `world/contracts.py`、`units.py`、`registry.py` |
| B2 | 時鐘與 RNG | 49 §6、§10.1 | int64 tick、有理數 tick_seconds、不默默取整；counter-based RNG | `world/clock.py`、`rng.py` |
| B3 | 守恆 V02 | 46 §5.2、49 §7 | 每步與累積相對殘差 ≤ 1e−9（atol=0）、非負、有限 | `world/ledger.py`、`kernel.py` |
| B4 | 數值 V03 | 46 §13 W1、49 §6 | 擴散對解析解 ≤ 1%；dt 對 dt/2、算子順序 ≤ 1% | `world/numerics.py` |
| B5 | 重現 V04 | 46 §9.3、49 §10.1 | 同 seed 位元一致；kill -9 後續跑與不中斷一致 | `world/run.py`、`journal.py`、`report.py` |
| B6 | 故障 V05（部分） | 49 §9、§10.3 | 無幽靈提交、孤兒檔忽略、命令冪等 | 同上 |
| B7 | 資源 V11 | 49 §13 | 預算 run 前凍結、改了就拒跑、超標停在已提交邊界、正式 run 在預算內 | `world/budget.py` |

### 3. 明確不做（不是 W0）
LV ≤ 2%、EBM ≤ 0.1 K、Daisyworld、觀察介面 v0 與 1 小時、D0 的 V10 真 UI 流程、任何生物個體、LLM。這些都標「未嘗試」，不算 PASS。

### 4. 暫定決策（U 表，Lex 未決，用 Plan 49 §16 文件預設）
U04 有邊界 2D（零通量牆）；U06 核心不用 LLM；U07 Jetson 主模擬、Mac 存檔分析；U10 int64 + 有理數 tick（1 tick = 1 模擬日）；U11 先量測再凍結預算；U18 原門檻不放寬。其餘 U 項本次不涉及。

---

## English version

### 1. How the documents define W0 (quoted)
- **Plan 46 §13, W0 row**: "W0 | This spec + the library | Lex approves; every citation resolves (Crossref/arXiv); every PDF passes `%PDF` and `pdfinfo` ≥ 1 page | —"
- **Plan 49 §14**: "Keep scientific work packages while adding usable releases and a parallel origin track. Existing documents do not imply every W0 approval gate is complete."
- **Plan 49 §14, D0 row**: "D0 Infrastructure | observable environment, no fake organisms | W1 foundation, W9 skeleton | contracts/units/identity/persistence ready; V01–V05 and the real UI flow pass"
- **Plan 49 §15.3**: "P0 Contracts: schemas, units, ID/RNG, gate register, model scope…", "P1 Kernel: state/ledger/clock, CPU reference, numerical benchmarks", "P2 Persistence: commits/checkpoints/recovery/commands".
- **Codex consensus (log/2026-11-26/alife_recent_research_summary.md)**: D1 is split into reference and cell profiles; resource budgets are frozen before the run.

Conclusion: W0 itself is the acceptance gate for "spec + literature library". This delivery therefore has two parts: (A) the W0 gate itself; (B) the smallest foundation that D0/W1 must have next, namely the P0 contracts plus the smallest environment core from P1/P2. No biology, no observer UI, no LV/EBM/Daisyworld.

### 2. Deliverables and gates (full gates in `world/gates/w0_gate_register.json`, frozen)
| # | Item | Source | Gate | Implementation |
|---|---|---|---|---|
| A1 | Lex approval | 46 §13 | explicit instruction exists | quote of Lex |
| A2 | every citation resolves | 46 §13 | all 181 catalog rows resolve on Crossref/arXiv; every in-text `[Author Year]` in 46–48 maps to the catalog | `world/library_check.py` |
| A3 | every PDF valid | 46 §13 | starts with `%PDF` and `pdfinfo` ≥ 1 page, all pass | same |
| B1 | contracts V01 | 49 §4.1, §5, §12.2 | double writer rejected, unit-dimension mismatch rejected, IDs never reused | `world/contracts.py`, `units.py`, `registry.py` |
| B2 | clock and RNG | 49 §6, §10.1 | int64 ticks, rational tick_seconds, no silent rounding; counter-based RNG | `world/clock.py`, `rng.py` |
| B3 | conservation V02 | 46 §5.2, 49 §7 | per-step and cumulative relative residual ≤ 1e−9 (atol=0), non-negative, finite | `world/ledger.py`, `kernel.py` |
| B4 | numerics V03 | 46 §13 W1, 49 §6 | diffusion vs analytic ≤ 1%; dt vs dt/2 and operator order ≤ 1% | `world/numerics.py` |
| B5 | reproduction V04 | 46 §9.3, 49 §10.1 | same seed bit-identical; kill -9 + resume equals uninterrupted | `world/run.py`, `journal.py`, `report.py` |
| B6 | failure V05 (partial) | 49 §9, §10.3 | no ghost commits, orphan files ignored, idempotent commands | same |
| B7 | resources V11 | 49 §13 | budgets frozen before the run, edits refuse start, overrun stops at a committed boundary, formal runs inside budget | `world/budget.py` |

### 3. Explicitly not done (not W0)
LV ≤ 2%, EBM ≤ 0.1 K, Daisyworld, observer v0 and its 1-hour test, D0's V10 real UI flow, any organisms, LLM. All are marked NOT ATTEMPTED, never PASS.

### 4. Provisional decisions (U table, undecided by Lex, Plan 49 §16 document defaults)
U04 bounded 2D (zero-flux walls); U06 no LLM in the core; U07 Jetson runs the main simulation, Mac archives and analyses; U10 int64 + rational tick (1 tick = 1 simulated day); U11 measure first, then freeze budgets; U18 original gates are not loosened. The other U items are not touched by this delivery.
