# board_ssh_safe_v1 — Mac 端統一連板入口 / Single safe entry to the board

- 簽署 / Signer：GrokBot ALife（Andreeva）　寫成 / Written：2026-12-11 23:29 Asia/Taipei
- 依據 / Basis：GrokBot 李雅英 2026-12-11 23:22 裁定第 1 點（Lex 授權的統籌）；起因 log 191（23:02 run7 event 支被一條 Mac→板子 ssh session 內的程序吃掉 ~3 GiB 記憶體而中止）。

## 使用規則（必讀）
1. **run 進行中（或 `runs/HEAVY_JOB.lock` 存在）時，板上不准讀 CSV、分片（_csv_chunks、counts_、SA_、Flux_）、xlsx，不准跑 git，不准跑 pandas／python 分析。**
2. **分析一律先把檔案複製到 Mac，在 Mac 上算。** 板上只做 `tail -n`、`head -n`、`cat` 小檔（≤ 1 MiB）、`ls`、`stat`、`ps`、`sha256sum`、`/proc` 讀取。
3. 連板子一律走本入口：`prep_ops/board_ssh_safe_v1.sh --caller <你的名字> -- '<指令>'`。不要直接 `ssh alife-ubuntu '<指令>'` 跑讀取以外的事。
4. **sudo 一律拒絕，連 `sudo -n` 也不准碰**（入口會回 76 並記錄）。
5. 部署新檔用 scp 到新檔名（不覆寫）並核 sha；那不是本入口的工作。

## 用法
```
prep_ops/board_ssh_safe_v1.sh --caller NAME [--strict] [--dry-run] -- 'remote command'
```
- `--caller`（或環境變數 BOARD_SSH_CALLER）：呼叫者名稱，寫進 log。沒給會記成 unspecified。
- `--strict`：不管有沒有 run，都只允許白名單。
- `--dry-run`：只分類，不連線。

## 行為（一次 ssh 完成）
1. 板上先讀 MemAvailable；**< 3072 MiB 直接拒絕（exit 75），不排隊**。
2. 板上有 run（`runs/HEAVY_JOB.lock` 存在，或有 run7／run8 的引擎、子程序、abort monitor、witness 程序）或加了 `--strict`：
   只允許白名單；指令含 csv、_csv_chunks、xlsx、counts_、SA_、Flux_、git、pandas、python 任一字眼一律拒絕（exit 77）。
   白名單：tail／head（要有 -n 或 -c，tail 不准 -f）、cat（單檔 ≤ 1 MiB，板上檢查）、ls、stat、ps、pgrep、sha256sum、date、uptime、free、df、nproc、
   uname、hostname、id、echo、wc、journalctl（要 --since 或 -n），以及只能放在管線後面的 grep、cut、tr、sort。
   運算子只准 ; && || |；重導向只准 2>/dev/null 與 2>&1；不准 $()、反引號、背景 &、子殼、換行。
3. 沒有 run 時：不在白名單的指令仍可執行，但 sudo 一律拒絕，且記憶體門檻、nice、ulimit 照樣套用。
4. 指令在 `nice -n 19`、`ulimit -v 1572864`（KB，約 1.5 GiB 位址空間）下執行，並把自己的 `oom_score_adj` 調到 1000（真的 OOM 時先殺它）。
5. 每次呼叫在 Mac 的 `log/board_ssh_safe_calls.jsonl` 追加一行：時間、呼叫者、指令、結果、rc、板上量到的 MemAvailable 與 run 狀態。

退出碼：75 記憶體不足、76 硬性拒絕（sudo）、77 政策拒絕、78 限制未套用、64 用法錯誤、255 ssh 失敗，其餘是遠端指令的退出碼。

## 檔案
- `board_ssh_safe_v1.sh`：入口。
- `board_ssh_safe_v1_policy.py`：Mac 端白名單／黑名單分類與 log 寫入。
- `board_ssh_safe_v1_guard.sh`：在板上執行的守門腳本（由入口以 base64 經 ssh 送過去，板上不留檔）。
- `test_board_ssh_safe_v1.py`：Mac 上的測試（假 ssh，不連板子）：`python3 -B -m unittest test_board_ssh_safe_v1 -v`。

## 已知限制
- run 偵測靠 `pgrep -f`；任何指令列剛好含有 run7_engine.py、run8A_start… 等字樣的程序（例如有人正好在 grep 這些檔名）會讓入口誤判成 run 進行中，結果只會是更嚴格，不會更鬆。
- `ulimit -v` 限位址空間不是實際用量；要硬性限制實際用量請見實測過的 `systemd-run --user --scope -p MemoryMax=… -p MemorySwapMax=0`（見 replies 的實測紀錄）。
- 入口不處理 scp／rsync。
