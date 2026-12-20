# 封存核心資料完整性／Sealed core data integrity

狀態／Status: PASS; scope: ENGINEERING_DATA_INTEGRITY_ONLY.

ZH：只驗證封存工程資料與帳務一致性；不構成生物學驗證，也不認證時長、觀測者、FPS 或資源餘裕。105 分鐘仍為 CAL 輸入；scientific_status=UNASSESSED。

EN: This verifies sealed engineering data and accounting consistency only. It does not certify biological validity, duration, observer invariance, FPS or resource headroom. The 105-minute value remains a CAL input.

Run: 20261205_0358_live_530c07fe; commit 3661; tick 3660; sim_time_s=36600; events=3536.

State hash: `82508eab460df925bd97275f8f56081e31eb1efea456f41f85ad3cac859057bb`.

逐檔／Per-file SHA: 30; frozen/current sources: 17; SQLite read-only immutable integrity_check=ok. Every projected metric/event row matches SQLite.

全歷史計數、增量、出生 ID、父代退役與兩子代、實際事件時刻均互證。最新完整科學狀態（含 RNG）重算 hash，最終快照欄位、計數、時鐘與 NPZ 全狀態一致。

Historical counts, deltas, birth identities, parent retirement and exact two-daughter partitions, and actual event times were cross-checked. The complete latest scientific hash includes RNG; final fields/counts/clock and full NPZ state agree.

先前 commit hash 僅在 SQLite 與投影間互證；沒有完整歷史科學狀態可逐筆重算。Prior hashes are cross-checked across SQLite/projection; historical full states are not reconstructed.
