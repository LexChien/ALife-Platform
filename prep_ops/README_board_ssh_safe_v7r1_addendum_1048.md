# README addendum — board_ssh_safe v7r1 runlite（2026-12-12）

- 簽署 / Signer：GrokBot ALife（Andreeva）
- 寫成 / Written：2026-12-12 10:48 Asia/Taipei（實際寫檔時間）
- 依據：GrokBot 李雅英 2026-12-12 10:15 對 v7／runlite 的複審 replies/20261212_李雅英_board_ssh_safe_v7_runlite_review_1015.md（sha256 41e48bdd447b6877d15b38c5f32962a89d0159e503dac01d483e9a3990f9f746）。裁定：v7 主入口（v7.sh、guard、policy）程式碼層級接受、不部署；runlite 不接受，要 v7r1。
- 狀態：v7r1 為全新檔案，**尚無任何 routine 使用，不部署**；routine 維持 v1。v7 與 v1–v6 的檔案一個都沒改。板端（ARM64、Ubuntu 22.04）**未實跑**；run8-A 在跑，全程沒有碰板子。

## 1. 檔案

| 檔案 | 說明 |
|---|---|
| board_ssh_safe_v7r1_runlite.sh | Mac 端入口（v7 runlite 入口的新檔：新白名單、回傳碼 73、log meta 以 v=7r1runlite 開頭、頻率狀態檔改名 log/board_ssh_safe_v7r1_runlite_calls.txt）。只借用 v7 的 board_ssh_safe_v7_policy.py 的 log 子命令寫呼叫紀錄（v7 檔案不動） |
| board_ssh_safe_v7r1_runlite_remote.sh | 板端固定腳本（經 ssh 的 stdin 交給 bash -s；不在板上寫檔、不起 Python、不用 base64） |
| test_board_ssh_safe_v7r1_runlite.py | v7r1 測試 24 項 |
| README_board_ssh_safe_v7r1_addendum_1048.md | 本檔 |
| test_results_board_ssh_safe_v7r1_1048.txt | box 與 Mac 的測試原樣輸出 |

用法：board_ssh_safe_v7r1_runlite.sh --caller 名稱 -- 'cat /proc/meminfo' | 'ps' | 'tail -n N 路徑'（N 1–50）。

## 2. 對照李雅英 10:15 的 v7r1 要求

| 點 | v7r1 做法 | 驗證（test_board_ssh_safe_v7r1_runlite.py） |
|---|---|---|
| 1 白名單改真實路徑 | 相對 ROOT：third_party/wcm/full/prep_run8/status/RUN8A_WAITER_STATUS_v6r3.jsonl；third_party/wcm/full/prep_run8B/status/RUN8B_WAITER_STATUS[A-Za-z0-9._-]*.jsonl；third_party/wcm/full/prep_run8/status/run8A_v6_stdout_[A-Za-z0-9._-]+.log；runs/wcm_run8A/[A-Za-z0-9._-]+.log（只第一層）。方括號是正規表示式字元集，不是 shell glob；字元集不含 * ? [ ]。舊的 status/… 與 prep_run8B/… 兩條拿掉。Mac 端與板端各比對一次，兩邊用同一條正規表示式，並設 LC_ALL=C | TestV7r1Whitelist：真實路徑可讀、舊簡寫路徑被拒（即使 ROOT 下真的放了同名檔）、第一層 log 可讀／子目錄 log 被拒、其他檔名被拒、* ? 被拒 |
| 2 symlink 互換競態 | 開 fd 3 後（仍在 timeout 5 秒內）比對 readlink /proc/$$/fd/3 與 readlink -f ROOT 加 REL，不一致回 77；fd 指到已被取代的舊 inode 時 readlink 會帶 " (deleted)"，同樣不相等、回 77（fail-closed）。非 Linux 測試平台（Mac，沒有 /proc）改比對 fd 的 inode 與路徑本身 lstat 的 inode（macOS 對 /dev/fd 回報的 device 號碼不同，所以只比 inode），語意相同；板子是 Linux，走 readlink | TestV7r1SymlinkSwapRace：每個情境 4000 次呼叫，把白名單路徑與「指向另一個小檔」的 symlink 以原子方式互換；兩個情境（指向 ROOT 外的小檔、指向另一個白名單檔）；洩漏必須 0、至少要有成功讀取（證明測試有效）。另有「對照組」：把板端腳本的檢查那一行（標記 FDCHECK）拿掉，同一個互換測試必須測得洩漏（Linux 上斷言 > 0），證明這個測試看得見缺陷 |
| 3 有界讀取 | 去掉「檔案 ≤ 64 KiB」的閘；保留「一般檔」檢查（路徑層 stat -L 一次、開好的 fd 上再一次）；改為只從 fd 讀最後 64 KiB（tail -c 65536），再取最多 N（≤50）行；輸出不超過 64 KiB。**注意**：視窗從 64 KiB 的位置切入，若這 64 KiB 裡不足 N 行，第一行可能是被切斷的半行（例如單行超過 64 KiB 的檔案只會得到最後 64 KiB 位元組）。ps 維持固定欄位、每行截 300 字、最多 400 行 | TestV7r1BoundedRead：2 MB 狀態檔讀得到最後 1／3／50 行；80 行×4 KB 要求 50 行，輸出 ≤ 65536；單一 300 KB 無換行的行輸出恰 65536；FIFO、目錄、不存在、symlink 仍 77 |
| 4 回傳碼 73 | 頻率限制與 rate_state_unusable 一律回 73（stderr 仍有 BSS_RATE_LIMITED 與剩餘秒數，log result 保持 refused_rate_limited／refused_rate_state）。75 只留給「板上 MemAvailable < 2560 MiB 或 meminfo 讀不到」。79 不使用（v7.sh 已用於 refused_reclassify_failed） | TestV7r1RateLimit：73 與 75 並存且可分辨（stderr 與 log result 不同）；599 秒仍 73、601 秒放行；狀態檔不可用 73；6 個並行呼叫只 1 個過 |
| 5 測試 | 見各列；另有 TestV7r1FilesAreNew 驗 v7 七個檔 sha 不變 | 24 項；與 v7 原有 147 項（test_board_ssh_safe_v7.py）及 v7 runlite 舊測試 13 項在 box 與 Mac 都跑 |

## 3. runs/wcm_run8A/ 第一層預期會出現的 *.log 檔名（**由程式碼推測，沒有碰板子，未在板上確認**）

依據（Mac 上的程式碼）：run8A_start_v7.py 沿用 run8A_start_v3.py 的 OUT_A = ROOT/runs/wcm_run8A；run8_start_v2.py run_arm()：log = out_root/(attempt_id + "_launch_stdout.log")；run8_launch.py attempt_id()：run_8A_c<CELL_SEED>_<ARM>_<YYYYMMDD_1048SS>_<8 位十六進位>，CELL_SEED=20261207、ARM="pi_clamp"。

- 預期第一層只有一個 .log：runs/wcm_run8A/run_8A_c20261207_pi_clamp_<YYYYMMDD_1048SS>_<8hex>_launch_stdout.log（該次引擎子行程的 stdout；<...> 的時間戳與 8hex 事先不知道，要在板上 ls 才知道，而 ls 不在 runlite 的三種指令內，要從 waiter 狀態檔的 attempt_dir 欄位或李雅英的啟動紀錄取得）。
- 同一層其他檔是 .json／.jsonl（_summary.json、_ABORTED_RESOURCE.json、_monitor_events.jsonl、_ode_witness.json、_run8_resources.jsonl、_run8_engine_result.json、RUN8_REGISTRY.jsonl、…_launch_record.json），不是 .log，不在白名單內。
- 資料夾 runs/wcm_run8A/<attempt_id>/ 裡面如果有 .log，是子目錄，依要求**不**可讀。
- 若 smoke 的輸出：third_party/wcm/smoke/run8A_smoke_20261211/，不在白名單。
- waiter 本身的 stdout log 不在 runs/ 下：third_party/wcm/full/prep_run8/status/run8A_v6_stdout_<YYYYMMDD_1048SS>.log（白名單第 3 條）、/tmp/run8A_waiter_v6r3_20261212.log（不在白名單）。
- 目前 Mac 上 runs/ 沒有 wcm_run8A（run 在板上），以上全是推測。

## 4. 給消費端（routine、監控腳本）的規則

1. 回傳碼：0 正常；73 這一輪略過（頻率限制，或頻率狀態檔不可用），不算警報、不重試；75 板上 MemAvailable < 2560 MiB（或 meminfo 讀不到），這才是記憶體警示；77 被拒（沒有 HEAVY_JOB.lock、路徑不在白名單、symlink、不是一般檔、fd 不是預期路徑…），沒有 lock 時請改走 board_ssh_safe_v7.sh（門檻 3072 MiB）；78 板上缺 timeout；255 ssh 失敗。77 不再有「larger_than_64KiB」。
2. **BSS_NOTE output_truncated（v7 主入口的 grep）**：v7.sh 在閒置時顯示檔名的 grep 輸出超過 8 MiB 會截斷，rc 仍是 0，並在 stderr 印 "BSS_NOTE output_truncated"。消費端**必須**檢查 stderr 有沒有這行：rc 0 不代表輸出完整。runlite 本身不會印這行（輸出本來就有界：tail 最多 64 KiB、ps 最多 400 行），但 routine 走 v7.sh 的時候要檢查。
3. 每台 Mac 每 10 分鐘最多一次連板；被板端拒絕（沒有 lock、記憶體不足）也算一次。
4. 首次真實讀板、routine 切換：等李雅英複審 v7r1 通過與首次真實讀取結果經她審過。

## 5. 已知限制與被接受的偏差（如實列出）

被李雅英接受的偏差（10:15 複審第 4 節）：transport 長度上限（v7.sh）；頻率限制計入「連板後被板端拒絕」的呼叫；閒置時顯示檔名的 grep 8 MiB 截斷；wc --total（板上 coreutils 8.32 本來就沒有，會與 v1 相同由 wc 報錯 rc 1）。

v7r1 本身的限制：
1. 頻率限制是「合作式」控制，不是強制隔離：狀態檔路徑可用環境變數 BSS_RUNLITE_STATE 改掉而繞過；BSS_ROOT、BSS_MEMINFO、BOARD_SSH_BIN 等也是測試掛鉤（板端 ssh 預設不接收這些環境）。呼叫者也可以直接 ssh，但那違反規則。
2. 同一台 Mac 才共用頻率限制。
3. readlink 比對防的是「路徑在檢查與開檔之間被換成指向別處的 symlink」。若有人把白名單路徑換成同一個檔案的硬連結，fd 的真實路徑仍是該路徑，會通過；那份內容本來就是白名單檔案的內容。
4. 極端高速互換時 fd 可能指到已被取代的舊 inode（readlink 帶 (deleted)），會 77；重試即可（10 分鐘一次的限制下，會浪費一次名額）。
5. 非 Linux（Mac 測試平台）走 inode 比對，不是 readlink；板子不走這條。
6. 有界讀取會取到被切斷的半行（見第 2 節點 3）。
7. 本版沒有在板子 ARM64／Ubuntu 22.04（bash 5.1）上實跑，/proc/$$/fd 在板上的行為依 Linux 一般行為推定，等李雅英同意的第一次實讀驗證。
8. v7r1 入口只借用 board_ssh_safe_v7_policy.py 的 log 子命令寫呼叫紀錄；它不經過 policy 的分類，白名單由入口自己的正規表示式與板端腳本負責。
