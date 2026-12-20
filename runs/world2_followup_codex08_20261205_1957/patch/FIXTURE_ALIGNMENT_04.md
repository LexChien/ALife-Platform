# PREPARED_PATCH_ONLY / 第四版fixture對齊與46項回歸

ZH：原test_world2_viewer.py完整副本保存在../read_only_review_sources/tests/，SHA241d4e2e4679555a6c341061303c0cbcc2f717cd2d32316533d3884a20e42064。本次prepared/tests/test_world2_viewer.py保留原22個測試名稱與60次assert呼叫，沒有刪assert或放寬reader檢查。依正式契約修正假資料如下；完整diff與SHA在prepared_reader_fixes_04.patch／prepared_patch_manifest_04.json。

EN: The full original test snapshot is retained in ../read_only_review_sources/tests/ (SHA241d4e2e4679555a6c341061303c0cbcc2f717cd2d32316533d3884a20e42064). The aligned copy preserves all22 test names and60 assertion calls; no assertion was removed and no reader check relaxed. The current diff/SHAs are in prepared_reader_fixes_04.patch and prepared_patch_manifest_04.json.

1. ZH：metrics納入commit0，初始delta0；EN: Include commit0 and initial zero deltas because the core starts0, one metric per commit.
2. ZH：初始兩founder、每division加parent_retired，事件schema/run；EN: Add the two initial founders and one parent-retirement per division, with canonical event row identity. These are distinct ledger types.
3. ZH：last_event_seq為2+4*seq、alive/growing為2+seq、snapshot時間對齊metric；EN: Correct event watermark, population identity and snapshot wall time to match one committed frame.
4. ZH：metric hash保留，加入process_status，commit_ms為null、初始steps_per_s為null；EN: Align F1 fields and initial timing semantics, preserving synthetic hashes.
5. ZH：封存snapshot為STOPPED，receipt完整帶seq/hash；index各segment為sealed並核整檔SHA；EN: Build canonical terminal sealed fixtures with sealed segment metadata/hashes; live test fixtures stay RUNNING until their synthetic seal copy.
6. ZH：僅三個精確預期值隨fixture調整：事件序1..22、archive22事件、metrics共6筆0..5；EN: Update only three exact expected counts to match corrected contents; coverage remains exact, not relaxed.
7. ZH：新24項另存可安裝test_world2_viewer_integrity.py；舊prepared測試檔保留歷史，discover pattern只選22+24。只將靜態web三檔複製到prepared供頁面測試；EN: Copy the new24 integrity suite under an installable name. The historical filename stays preserved but is excluded by discovery. Copy only the three static web files to the prepared root for fixture page reads.

ZH：新prepared source回歸：46項（對齊原22＋新24），8.891秒exit0。這是本候選副本的新驗證，不是沿用舊版22-test PASS，也不是installed/科學驗收。stdout/stderr/source SHA皆在synthetic_suite_04_*。未改原tools/web/tests，未讀active資料、未啟實際viewer/core、未做同步。最終sync仍待root正式freeze。

EN: New prepared-source regression:46 cases (aligned22 plus new24),8.891s, exit0. This is fresh validation of the candidate copies, not reuse of the old22 PASS and not installed/scientific acceptance. Outputs and source SHAs are in synthetic_suite_04_*. Original tools/web/tests and active data were untouched; no actual viewer/core or sync ran. Final sync awaits root freeze.
