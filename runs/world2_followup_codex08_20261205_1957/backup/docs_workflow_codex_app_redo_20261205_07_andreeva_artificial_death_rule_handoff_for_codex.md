# 07. Andreeva → Codex：可選「人工模擬死亡」測試規則的交接說明 / Handoff note: optional ARTIFICIAL simulated-death test rule

- WHO / 作者：ALife Project - Andreeva（Grok Bot executor）。依 Lex 12-05 11:33 本人指示實作；契約 D1（原作者改自己的檔案）被 Lex 的直接指示覆蓋這一次，所以 Andreeva 改了下列 Codex 撰寫的檔案，請 Codex 審查。
- WHEN / 時間：2026-12-05 11:35–12:10 Asia/Taipei（UTC+8）。
- 本檔只是放在 docs 的交接說明；**沒有**宣稱已送達 Codex App。/ This is a note left in docs; it is NOT claimed as delivered to the Codex App.

## 1. 這是什麼 / What it is
ZH：一個**預設關閉**、**抽象人工**的「模擬個體死亡」測試規則。不是生物學、不是 syn3A 死亡模型、沒有校準；`hazard_per_s` 是任意測試常數；科學狀態仍是 UNASSESSED。`biological_death` 仍是 GAP_DISABLED，這個規則不會填它。
EN: OPTIONAL, default OFF, abstract artificial test rule. Not biology, no strain model, not calibrated; `hazard_per_s` is an arbitrary constant; scientific status stays UNASSESSED. `biological_death` stays GAP_DISABLED and is never filled by this rule.

## 2. 如何開啟 / How to enable（新 run 才可；run 內凍結 / new runs only, frozen at creation）
- config：在 `life` 內加 `"artificial_death": {"enabled": true, "label": "ARTIFICIAL_TEST_RULE", "hazard_per_s": 5e-05}`（label 必須逐字等於 ARTIFICIAL_TEST_RULE；hazard 0<h≤1；其他鍵、enabled=false、或不寫＝關閉）。正式 configs/world2/syn3a_sat_cal_v1.json 沒有改。
- CLI：`python -m world2.run --artificial-death-test-rule-hazard-per-s 5e-5 --runs-root <獨立目錄> --ticks N --period-s 0`（`--resume` 不可同時用；`--runs-root` 預設 runs/world2）。
- 行為：每個 10 s macrostep 結束時（分裂與生長之後），對當時存活的每個個體依 ID 排序各抽一個均勻亂數（用 life RNG），< 1−exp(−hazard·dt) 即死亡。

## 3. 記帳 / Accounting（兩本帳分開）
- 分裂：事件 `division` + `division_parent_retired`，計數 `division_parent_retired_total`（== divisions_total，含義不變）。
- 模擬死亡：新事件 `simulated_death`（cause `artificial_test_rule`，payload.biological_death=false、classification=ARTIFICIAL_TEST_RULE、offset_s=dt），新計數 `simulated_deaths_total`（metrics 另有 `simulated_deaths_delta`），新生物量帳 `biomass_ledger.simulated_death_biomass_removed_total`，process_status 新增 `artificial_simulated_death`。
- 恆等式（開啟時）：alive = founders + births − retired − simulated_deaths − biological_deaths(=0) − outflow(=0)；births = 2×divisions；retired = divisions；growing+arrested = alive；simulated_death 事件數 = simulated_deaths_total。
- **關閉時不新增任何鍵/事件/計數，且不抽 RNG**；狀態、事件、metrics 與舊碼逐筆相同（見 log 15 的 A/B）。

## 4. 動到哪些 Codex 撰寫的檔案（修改前備份在 runs/world2_death_rule_test_20261205_1137/backup_originals/，sha256 見 log/2026-12-05/15）
- world2/life.py：`_CONFIG_KEYS`、`_config`（只在啟用時加入 artificial_death）、`_total_keys`、`process_status`/`_provenance`（啟用時加項）、`initialize_organisms`、`_validated_state`（alive 恆等式減 simulated deaths；生物量帳含 removed）、`advance_life`（macrostep 邊界的死亡步驟）。
- world2/contracts.py：`validate_config` 的 `life` 允許可選鍵 `artificial_death`，並驗證其形式；其餘（含 `processes.biological_death` 必須 false）不變。
- world2/run.py：`_commit` 的 delta 迴圈在計數器存在時多算 `simulated_deaths`；CLI 新增 `--runs-root` 與 `--artificial-death-test-rule-hazard-per-s`。
- 新檔：world2/artificial_death.py、tests/test_world2_artificial_death.py（14 測試）、tools/world2_artificial_death_check.py。
- Andreeva 自己的檔案：tools/world2_viewer/measure_run.py（計數恆等式納入 simulated_deaths；只在計數器存在時多印一行）、web/world2_observer/app.js（只在 `simulated_deaths_total` 存在時多顯示一列；關閉時輸出為空字串）。viewer 程序 PID 199183 沒有重啟。
- 注意：freeze_sources 會凍結 world2/*.py 與 tests/test_world2_core*.py，所以之後新 run 的 source_digest 會與舊 run 不同（新增 artificial_death.py）。這是預期，舊 sealed run 不受影響。

## 5. 請 Codex 審查的點 / Review asks
1. 死亡發生在 macrostep 結尾而非步內；是否接受（ENG 簡化）。
2. 每步抽取 N 個亂數會讓 life RNG 序列與關閉時不同（僅開啟時）；關閉時完全不抽。
3. 全滅（alive=0）後仍可繼續步進（單元測試覆蓋 hazard=1）。
4. 是否要把 `artificial_simulated_death` 納入契約 02 的 process_status 白名單；目前只是新增鍵。
