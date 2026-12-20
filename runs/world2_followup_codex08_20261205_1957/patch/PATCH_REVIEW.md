# PREPARED_PATCH_ONLY / 僅準備的可審補丁

ZH：現行可審版本為prepared_reader_fixes_02.patch與prepared_patch_manifest_02.json。先前diff與18-test結果保留為歷史；不要把它們當目前副本驗證。23個全新小型synthetic測試於0.122秒exit0，只驗證準備副本；舊22-test套件未重跑，不是原工具新版驗收。原tools/tests/web未被本agent修改；viewer/core未啟動，active DB/WAL未讀，finalsync未啟動。

EN: Current review artifacts are prepared_reader_fixes_02.patch and prepared_patch_manifest_02.json. The previous diff and 18-test result are retained as historical preparation. The 23 new tiny synthetic tests exited0 in0.122s against prepared copies only. The older22 suite was not rerun and is not installed-version acceptance. This agent changed no original tools/tests/web, started no viewer/core, read no active DB/WAL and performed no final sync.

ZH：修補三工具。serve增量掃描整個published bound，在after/cursor/segment metadata skip前驗退序與衝突；多段重疊用有界heap merge比payload。archive要求canonical seal/schema/run/commit/event/hash與manifest/state/index一致，0是有效commit，按index visible bytes讀。measure要求commit0起完整metric、event1起完整事件、每commit事件衍生total/delta、terminal metric和snapshot hash/count/time一致，未知life event type報ERROR。

EN: The three-tool patch validates every published prefix before cursor/metadata skips, comparing multi-segment overlaps using a bounded heap merge. Archive requires canonical seal identity and matching manifest/state/index, preserves commit0, and reads index-visible bytes. Measure checks complete metric/event sequences, per-commit event-derived totals/deltas, terminal snapshot equality, and rejects unknown life event types.

ZH：同一segment內k<前一k先ERROR，不能被identical舊row去重吞掉；相鄰同seq同payload可去重。跨不同segment的歷史前綴，僅已見過且payload完全相同者可去重；未知倒退或衝突仍ERROR。此例外明示並有正例。舊22測試fixture省略commit0/founder/retirement/row身份和sealed segment SHA，需依契約修正假資料，再判斷strict檢查是否回歸；不要放寬新契約來遷就假資料。

EN: A regression within one segment errors before dedup; adjacent identical duplicates may deduplicate. Across different segments, only already-seen exact historical payloads may deduplicate; unseen regressions or conflicts error. This explicit exception has a positive test. Older22 fixtures omit commit0/founders/retirements/row identities/sealed segment hashes; align those fixtures before judging stricter checks as regressions.

ZH：交Andreeva先審diff與base SHA，再由其在所屬檔案整合；不可把本補丁自動套到已修改版本。科學驗收仍由root獨立處理，這裡只有讀者一致性的synthetic工程證據。

EN: Andreeva should review the diff and base SHAs before integrating in owned files; do not automatically apply this patch to independently changed sources. Root handles scientific acceptance independently; these are synthetic reader-consistency checks only.
