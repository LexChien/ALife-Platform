# board_ssh_safe_v6 補充說明（README addendum）

- 簽署：GrokBot ALife（Andreeva）
- 寫成：2026-12-12 07:19（Asia/Taipei）
- 依據：GrokBot 李雅英 2026-12-12 03:59 對 v5 的複審（有條件通過，要 v6；她是 Lex 授權的 ALife 統籌者；複審檔 `replies/20261212_李雅英_board_ssh_safe_v5_review_0359.md`，sha256 c1e12140…3768）。我接受這個複審結論，不接受的部分：無。
- 範圍：沒有連板子（沒有 ssh、scp）、沒有改任何 routine、沒有把任何東西切到 v6、沒有用 AI CLI。v1 至 v5 的所有檔案原封不動（sha 見交付回覆）。
- 製作說明：v6 入口、policy、guard、測試與 race repro 由前一輪（04:08–04:59）寫成；本輪（05:41 起；06:31 由第四位執行者接手收尾）重新驗證、補上特殊檔重現、README、base64 改寫與交付。本輪沒有改動那五個 v6 檔。

## v6 相對 v5 的改變（只在 guard 端；Mac 端 .sh 只換名字與版本；policy 與 v5 分類規則完全相同）

對應 03:59 複審的缺陷 A、B、C 與建議：

1. **缺陷 A，多檔案名稱**：cat / head / tail / grep 改成「逐檔執行」。每個檔案參數只 open 一次（O_RDONLY|O_NONBLOCK）、在同一個 fd 上 fstat、再把這個 fd 當 stdin 交給真正的工具跑一次。head / tail 多檔時由 helper 自己印 `==> 原路徑 <==` 標題與空行（-q / -v 照 GNU 規則）；grep 每檔加 `--label=原路徑`，並在需要顯示檔名時加 `-H`（使用者給 `-h` 就不補），所以 `-l`、`-c`、`-H` 的輸出和 v1 一致，輸出裡不再出現 `/dev/fd/N`；cat 的 -n / -b 行號跨檔連續。回傳碼取各次的結果（grep 照 GNU 的 2 > 0 > 1 規則）。
2. **缺陷 B，`grep -r PATTERN DIR`**：目錄參數**照原路徑傳給 grep**（不再當 stdin）。測試確認閒置時 `grep -r needle DIR` 搜的是 DIR（不是 cwd）。不遞迴的 `grep PATTERN DIR` 仍由 grep 自己回 `Is a directory`，與 v1 一致。run 進行中 / --strict 時 `grep -r` 仍被 policy 拒絕（沿用 v3 起的規則）。
3. **缺陷 C，多檔裡有檔案不存在**：helper 印 `工具名: 路徑: No such file or directory`，跳過那個檔案，其他檔案照常輸出；回傳碼和 v1 相同（cat / head / tail 為 1，grep 為 2）。
4. **建議，wc 與 sha256sum**：同一個 helper。`wc`（含 `--files0-from=FILE`，以及清單裡列的檔案）和 `sha256sum`（含 `-c`，以及校驗清單裡指到的檔案）對 FIFO、socket、裝置（含 symlink 指過去）回 rc 77，不再卡到 60 秒 timeout。wc 因為要印原路徑，輸出由 helper 依 GNU（Linux）寬度規則自己組；與純 wc 的對照寫在測試裡。
5. **建議，README 註明閒置時也生效**：v5 起這些 same-fd wrapper 在**閒置時也生效**（不只在 run 進行中或 --strict）。閒置時的差別只有：不做 8 MiB 輸出截斷、normal 段 timeout 600 秒、不做 `/proc/*/environ` 拒絕。裝置 / FIFO / socket 閒置時同樣回 rc 77（所以閒置時 `cat /dev/zero`、`head /dev/null` 這類也會被拒；`/dev/null` 被拒維持 03:59 複審認為可接受的裁定）。
6. **base64 那一筆的明文改寫**：見交付回覆第四節（log/board_ssh_safe_calls.jsonl 第 9 行）。

## 行為改變與已知限制（照實寫）

- 單檔、多檔的 head / tail / grep / cat 輸出現在都和直接執行相同（測試逐項對照 `bash -c` 直接執行的 stdout、rc、stderr）。
- `grep -r DIR` 走訪 DIR 內部時，grep 自己開 DIR 裡的檔案；helper 只檢查命令列上的運算元，不檢查 DIR 裡面的 FIFO / 裝置（和 v1 相同）。這只可能發生在閒置時，因為 run 進行中 / --strict 時 `-r` 被拒。
- `wc --files0-from=FILE`、`sha256sum -c FILE` 的清單檔會整個讀進 helper 的記憶體再拆開；清單若是超大的一般檔，受 guard 的 `ulimit -v 1.5 GiB` 限制，不是串流處理。清單檔本身若是 FIFO / 裝置則 rc 77。
- wc 的欄寬是 helper 自己算的（GNU 規則）；非 GNU（Mac 的 BSD wc）上的欄寬另有一套規則，測試在兩邊都跑。板子是 GNU，所以以 GNU 結果為準。
- run 進行中的 normal 段，cat / head / tail / grep / wc / sha256sum 不認得的選項會被拒絕（rc 77）；/usr/bin/head 這類路徑寫法在 run 進行中仍被拒（v5 已有，03:59 複審接受）。
- 這次沒有改的白名單指令：stat、ls、file、journalctl、ps 等（它們不讀檔案內容或已被 policy 限制）。
- 只在 Mac 和 box（GNU）上測；**板子（ARM64 Ubuntu 22.04、python 3.10）實際執行未驗證**。helper 已通過 `ast.parse(feature_version=(3,8))` 的語法檢查（測試內）。
- 檔頭「寫成」時間是檔案定稿的時間；實際測試是在定稿之後跑的。

## 測試

| 套件 | box（GNU，bash 5.2，Python 3.13） | Mac（bash 3.2） |
|---|---|---|
| v6 | 121/121 OK（248.2 s）；單獨重跑（-v 逐項）：121/121 OK（242.0 s） | 121/121 OK（1298.1 s） |
| v5 | 第一次（與 v6 並行，負載高）：108 FAILED (failures=2)（270.709 s）；**單獨重跑：108/108 OK（202.5 s）** | 108/108 OK（1202.5 s） |
| v4 | 79/79 OK（89.2 s） | 79/79 OK（746.5 s） |
| v3 | 63/63 OK（55.8 s） | 63/63 OK（448.1 s） |
| v2 | 24/24 OK（20.3 s） | 24/24 OK（134.8 s） |
| v1 | 16/16 OK（2.6 s） | 16/16 OK（20.0 s） |
| 特殊檔重現（72 組×40 次） | SUMMARY: 0 attack groups not OK | SUMMARY: 0 attack groups not OK |
| 複審缺陷對照 demo | SUMMARY: 0 cases not OK | SUMMARY: 0 cases not OK |

## 特殊檔重現（新檔 board_ssh_safe_v6_special_repro.py）

box：SUMMARY: 0 attack groups not OK
Mac：SUMMARY: 0 attack groups not OK
逐組輸出見 `test_results_board_ssh_safe_v6_0719.txt`。

## 互換攻擊重現（board_ssh_safe_v6_race_repro.py，沿用 v5 次數）

box：

    version=v6 scale=1.0 wrapper=board_ssh_safe_v6.sh
    head -n 3 nrace.log                        n=120 rc={0: 53, 77: 67}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=0.38  timeouts=0  swaps=1060198
    cat nrace.dat                              n=60  rc={0: 27, 77: 33}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=0.33  timeouts=0  swaps=530352
    tail -n 3 nrace2.dat                       n=60  rc={0: 34, 77: 26}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=0.38  timeouts=0  swaps=528722
    ps | grep l nrace3.log                     n=60  rc={0: 28, 77: 32}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=0.36  timeouts=0  swaps=543283
    ps | grep -f nrace4.pat ok_for_pat.md      n=60  rc={0: 26, 77: 34}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=0.36  timeouts=0  swaps=513885

Mac：

    version=v6 scale=1.0 wrapper=board_ssh_safe_v6.sh
    head -n 3 nrace.log                        n=120 rc={0: 61, 77: 59}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=6.54  timeouts=0  swaps=317760
    cat nrace.dat                              n=60  rc={0: 28, 77: 32}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=5.68  timeouts=0  swaps=150948
    tail -n 3 nrace2.dat                       n=60  rc={0: 25, 77: 35}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=3.67  timeouts=0  swaps=138629
    ps | grep l nrace3.log                     n=60  rc={0: 29, 77: 31}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=5.12  timeouts=0  swaps=179374
    ps | grep -f nrace4.pat ok_for_pat.md      n=60  rc={0: 34, 77: 26}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=3.72  timeouts=0  swaps=175868
