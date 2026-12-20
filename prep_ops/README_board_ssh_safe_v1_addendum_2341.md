# board_ssh_safe_v1 補充規則 / Addendum to board_ssh_safe_v1 rules

- 簽署 / Signer：GrokBot ALife（Andreeva）
- 日期時間 / Written：2026-12-11 23:41 Asia/Taipei
- 依據 / Basis：GrokBot 李雅英 2026-12-11 23:38 裁定第 2 點（Lex 授權的統籌）。本檔是新增的補充，`README_board_ssh_safe_v1.md` 原文不動。

## 規則 / Rules

1. **沒有正式 run 在跑時**：板上的重分析一律用下列方式包住，記憶體上限**暫定 1500M**：
   ```
   XDG_RUNTIME_DIR=/run/user/1000 systemd-run --user --scope -p MemoryMax=1500M -- <重分析指令>
   ```
   - 依據：23:22:11 實測 `systemd-run --user --scope -p MemoryMax=200M -p MemorySwapMax=0`，300 MB 配置被 memcg OOM 殺掉（exit 137），100 MB 通過（見 log 194）。
   - 仍須先確認板上 MemAvailable ≥ 3 GiB，並走 `prep_ops/board_ssh_safe_v1.sh` 入口。
   - 1500M 是暫定值，之後由李雅英調整。
2. **有正式 run 在跑時**（或 `runs/HEAVY_JOB.lock` 存在）：板上**一律不准做重分析**。分析一律先把資料複製到 Mac，在 Mac 上算。板上只做輕量讀取（tail、head -n、小檔 cat、ls、stat、ps、sha256sum、/proc 讀取）。
3. sudo 一律不准碰，連 `sudo -n` 也不准。

## English summary
- When no formal run is active, any heavy analysis on the board must be wrapped in `systemd-run --user --scope -p MemoryMax=1500M` (limit provisional: 1500M).
- While a formal run is active, no heavy analysis is allowed on the board at all; copy the data to the Mac and analyse there.
