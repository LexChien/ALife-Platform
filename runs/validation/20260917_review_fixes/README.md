# Review Fix Validation Artifacts / 審查修復驗證產物

ZH：本目錄保留兩個 9/17 程式時點的證據；9/16 產物仍在相鄰的 `20260916_review_fixes/`。較早來源被後續工作改動後，最終驗證改用固定副本。請以 `validation_manifest.json` 與 `frozen/` 為本輪收尾依據。

EN: This directory preserves evidence from two 9/17 source points; 9/16 artifacts remain in the adjacent `20260916_review_fixes/`. After other work changed the earlier source, final validation used a frozen copy. Use `validation_manifest.json` and `frozen/` for final repair acceptance.

| Path / 路徑 | Meaning / 意義 |
| --- | --- |
| validation_manifest.json | 彙整範圍、測試、實驗與歷史核對／Combined scope, tests, experiments, and history checks |
| frozen/source_snapshot.json | 172 份保存檔案的來源／雜湊清單／Origin and hashes for 172 saved files |
| frozen/source/ | 固定程式／設定／測試；資產與環境為本機連結／Frozen source/config/tests; local asset/environment links |
| frozen/repair_tests.json, repair_tests.txt | 96 通過；3 項服務測試明確排除／96 passed; three service tests explicitly excluded |
| frozen/unit_tests.txt | 含服務的全套嘗試停滯後中止，非成功證據／Interrupted expanded-suite attempt; not success evidence |
| frozen/experiments/ | 真實 OpenCLIP、兩次 RD 與 Boids；原始影格、影片及重播／Real OpenCLIP, two RD runs, Boids; raw frames, videos, replay |
| frozen/standalone_replay.json | 固定版本獨立 CLI 重播成功／Successful standalone replay from frozen source |
| unit_tests.txt, experiments.json | 較早 90 項回歸及較早實驗，保留版本脈絡／Earlier 90-test suite and experiments, retained as version context |
| dataset_validation.json | 三種範例與 clone 128/24/24 分割驗證／Three examples and clone 128/24/24 split validation |
| environment.json, lineage_validation.json | 本機套件與 bootstrap metadata factory 傳遞／Local packages and bootstrap lineage propagation |
| history_integrity.json | 既有日誌與規則雜湊未變；既有空白警告／Unchanged existing log/rule hashes; preexisting whitespace warnings |
| SHA256SUMS.json | 產物雜湊，來源副本另由 source_snapshot 核對／Artifact hashes; source copy checked separately by source_snapshot |

ZH：重播 frozen 實驗時須由 `frozen/source/` 啟動。其他工作仍可能變更主工作樹，故不要把固定版成功宣稱為任意後續版本成功。Boids 只驗證 seed 11／48 幀的 birth/split/fusion；新感染敘事、更多 seed、真實 LLM 引用／漂移及新增服務驗收仍需各自處理。

EN: Launch frozen-experiment replay from `frozen/source/`. Other work may continue changing the main worktree; frozen success does not establish success for arbitrary subsequent versions. Boids validation covers birth/split/fusion at seed 11/48 frames. New infection narratives, broader seeds, real-LLM grounding/drift, and new service acceptance need separate work.

ZH：完整雙語說明與重現命令見 [收尾日誌](../../../log/2026-09-17/review_fixes_completion.md)。本輪沒有改寫歷史日誌規範、commit 或 push。

EN: See the [completion log](../../../log/2026-09-17/review_fixes_completion.md) for bilingual details and reproduction commands. This work does not rewrite historical log rules, commit, or push.
