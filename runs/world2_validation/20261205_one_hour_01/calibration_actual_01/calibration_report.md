# CAL 輸出描述／Descriptive CAL output

Run: 20261205_0358_live_530c07fe；commit 3661；state hash 82508eab460df925bd97275f8f56081e31eb1efea456f41f85ad3cac859057bb

ZH：這是單一 run 的描述性分析，不是獨立生物學驗證。6300 秒（105 分鐘）是模型 CAL 輸入；時窗在執行中指定，標為 IN_RUN_DEFINED_DESCRIPTIVE，不冒稱事前註冊 gate。沒有調參或挑選 seed。

EN: This describes one run, with no independent biological acceptance. The 105-minute reference is a CAL input. The window was defined during the run, not preregistered; no parameter tuning or seed selection occurred.

- 族群／Population OLS: n=2971; requested window=[6300.0, 36000.0] s; observed window=[6300.0, 36000.0] s; slope=0.00010958478707120832 s^-1; doubling=6325.213554592549 s (105.42022590987582 min); R²=0.9981532455567927.
- 觀測量界線／Observable boundary: Breuer Fig14 measures population DNA fluorescence; this estimate uses living individual count. Their equivalence has not been established.
- 完整子代週期／Complete daughter cycles: n=864; mean=6300.000000000002 s; median=6300.000000000004 s; sample SD=1.1173740370353274e-11 s; CV=1.7736095825957574e-15; min/max=6299.9999999999745/6300.000000000029 s.
- 排除／Exclusions: founder divisions=16 (left truncation); right-censored daughters=896. Cycle time is recomputed from birth/division event times; payload age is diagnostic only.
- CV 界線／CV boundary: the model CV is not an experimental P04 CV or a pass criterion.
- 時間／Time: populations sampled every 10 s; events retain their within-step offsets, without 10 s rounding.
- CI=null; tolerance=null; scientific_status=UNASSESSED. Single run and related descendants do not supply independent samples for a confidence interval. 單一 run 與親緣個體不提供獨立取樣，故不編信賴區間。

逐檔校驗／Per-file verification: 30 sealed files; manifest/state/index run and commit/event watermarks checked. Invalid complete JSONL, regressions, conflicting duplicates and missing sequences are errors. Details are in calibration_report.json.
