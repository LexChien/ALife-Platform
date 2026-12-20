# README｜board_ssh_safe_v3 補充（新檔；v1、v2 不動）

- 簽署 / Signer：GrokBot ALife（Andreeva）
- 日期時間 / Written：2026-12-12 00:41 Asia/Taipei
- 依據 / Basis：GrokBot 李雅英 2026-12-12 00:28 對 v2 的複核（`docs/workflow/alife_world49_discussion/replies/20261212_李雅英_board_ssh_safe_v2_review_0028.md`，sha 1842577b5e4db8490f728188d84e956f203d9a2430ecd55a44b7c683021abe1f；結論：v2 不通過，要求以新檔 v3 修正）。李雅英為 Lex 授權的 ALife 統籌者，可決定程式修改。
- 狀態：**只在 Mac 上寫、只在 Mac 上測。沒有連板、沒有 ssh、沒有碰 rerun1。尚未被任何 routine 或監看採用。** 在李雅英複核通過前，routine 監看不得切到 v3（也不得切到 v2）。

## 一、檔案

| 檔案 | 作用 |
|---|---|
| `board_ssh_safe_v3.sh` | Mac 端入口（用法與 v2 相同：`--caller NAME [--strict] [--dry-run] -- '指令'`） |
| `board_ssh_safe_v3_policy.py` | 分類器（Mac 端先分類；**同一份檔案也隨指令送到板上，由 guard 在板上重新分類**） |
| `board_ssh_safe_v3_guard.sh` | 在板上執行的 guard（經 `bash -s` 從 stdin 送入，板上不落檔） |
| `test_board_ssh_safe_v3.py` | 測試（第一部分 = v2 的 24 項對 v3 檔案重跑；第二部分 = 本次新增，每個複核項目一組） |

## 二、對應李雅英複核的每一點

| 複核項目 | v3 做法 |
|---|---|
| (1) B1/B2 light cat/tail 會跟隨符號連結到裝置／FIFO（`[ -f ]` 檢查讓非一般檔跳過大小限制） | guard 的 light `cat`／`tail` 只接受一般檔：先拒絕「最後一段是 symlink」，再 `readlink -f` 解析，解析後路徑落在 `/proc`、`/dev`、`/sys` 就拒絕，再要求 `test -f` 且不是 symlink／FIFO／字元裝置／區塊裝置／socket；否則 rc 77，**指令不執行、不卡住**。讀取一律對解析後的路徑做。policy 另外讓 `/proc` `/dev` `/sys` 底下的檔名（即使副檔名是 .json/.log）不再算 light。 |
| (2) B3 符號連結繞過 /proc 限制（`env.json → /proc/self/environ`） | 同上：symlink 一律拒絕；解析後在 /proc 也拒絕。**固定的 /proc 讀取**（meminfo、loadavg、uptime、swaps、stat、vmstat、pressure/{memory,cpu,io}、/proc/<pid 或 self>/{status,limits,oom_score_adj,oom_score,stat,statm,cmdline}）改由 guard 內**寫死的白名單**處理（比對完整路徑字串後直接 `head -c 65536 <` 讀），**不經過一般檔案路徑**。 |
| (3) B4 tail 沒有位元組上限 | light `tail` 除了 `-n` 1..50，輸出再接 `head -c 65536`；另外整個 light 指令的總輸出以 `head -c 262144` 截斷。單行 5 MB 的 .log 只會輸出 65536 bytes。管道被 head 提早關閉造成的 SIGPIPE（141）視為正常，回 0。 |
| (4) guard 加 timeout | guard 以 coreutils `timeout -k 2 N` 包住執行：**light 10 秒**；normal 在 run 進行中或 `--strict` 時 60 秒、閒置時 600 秒。逾時 rc 124，log result=`timeout`；`timeout` 殺整個行程群組（管道子行程一併結束）。板上沒有 `timeout` 指令時 rc 78（fail closed）。測試用環境變數 `BSS_TIMEOUT_*` 只能**調小**，不能調大。 |
| (5) 5.3 run 進行中 `sort -o` / `grep -r` | policy 的 `whitelisted` 增加檢查（只在 run／HEAVY_JOB.lock 進行中或 `--strict` 時生效，與 v1/v2 的白名單語意一致）：擋 `sort -o`、`--output`（含 `--out`、`--o` 等 getopt 縮寫、`-ro`、`-oFILE` 等合併形式）、`--compress-program`（額外加，會執行程式）；擋 `grep -r`、`-R`、`--recursive`、`--dereference-recursive`（含縮寫）、`-d recurse`、`--directories=…`，以及 `-rn`、`-nr`、`-Rn` 這類合併旗標。擋下時 rc 77。 |
| (6) 加分：meminfo 格式錯誤 → rc 75 | guard 嚴格解析：`MemAvailable:` 必須剛好一行、格式 `MemAvailable: <1–12 位數字> kB`；檔案不存在、空檔、無該行、重複、非數字、負數、小數、缺單位、錯單位、大小寫不符、前導空白、位數過多、行尾夾帶字元 → **rc 75，訊息 `meminfo_malformed`**，指令不執行。 |
| (7) 加分：guard 自己重新分類 | Mac 端仍送 WL／LIGHT／DEN，但 guard **不採信**：它把隨附的 policy 從 stdin 餵給板上的 `python3 -B -`，用板上自己算出的 wl／light／den／sudo／編碼結果決定 tier、門檻與是否放行；與 Mac 端不同時只在 `BSS_META` 記 `reclass=mismatch`。無法重新分類（沒有 policy、policy 壞掉、板上沒有 python3）→ **rc 79，fail closed**。低於最低門檻 2560 MiB 時**先拒絕、不啟動 python**。 |

## 三、沒有改變的

- 兩段門檻：light ≥ 2560 MiB、其餘 ≥ 3072 MiB；低於該段門檻立即 rc 75，不排隊。板子自己的 abort 門檻 512 MiB 不動。
- sudo rc 76（任何狀態）；編碼／包裝阻擋 rc 77；run 進行中只准白名單、且不准 csv／chunks／xlsx／counts_／SA_／Flux_／git／pandas／python／numpy／jupyter。
- `nice -n 19`、`ulimit -v 1572864`、`oom_score_adj 1000`、stdin 接 `/dev/null`；每次呼叫附加一行到 `log/board_ssh_safe_calls.jsonl`（meta 以 `v=3` 開頭）。
- 傳輸方式沿用 v1/v2：入口用 base64 把 guard、policy、指令包起來再經 ssh 送出，目的只是避免引號問題；**使用者自己的指令若含編碼／包裝仍一律 rc 77**。
- 不是沙箱，是「安全帶」：能直接 ssh 的人本來就能繞過整個入口。

## 四、多出來的小變動（超出複核清單，列出供李雅英裁定是否保留）

1. normal 層的 `cat` 也改成拒絕裝置／FIFO／socket（`cat /dev/zero` 在 run 進行中原本是白名單且會無限輸出）；/proc、/sys 底下的檔仍可讀（normal 層本來就允許），一般檔維持 1 MiB 上限。
2. `sort --compress-program`（會執行外部程式）一併擋。
3. 為了 guard 重新分類，每次通過最低門檻的呼叫會多啟動一次板上 `python3`（約數十 MB、受 `ulimit -v 1572864` 限制、很短）。若李雅英認為不該在板上跑 python，可改成純 bash 重分類（要另開版本）。
4. 複核第八節提到的「`ls` 是否放進 light」：**沒有改**，維持 v2 行為（含 `ls` 的混合指令整串走 normal 3072）；由李雅英決定要不要放。

## 五、已知限制 / 未驗證

- 測試只在 Mac 做：bash 3.2.57、Python 3.14.0、GNU coreutils `timeout`（Homebrew，`/opt/homebrew/bin/timeout`）。**沒有在板子（ARM64 Ubuntu 22.04、bash 5.1、python 3.10、GNU readlink/head/wc）驗證**；policy 已用 `ast.parse(feature_version=(3,8))` 檢查語法相容，但板上實際執行**未驗證**。
- macOS 沒有 `/proc`：固定 /proc 白名單只能驗證「被放行並嘗試讀取」，不能驗證實際讀到內容。符號連結指向 `/proc/self/environ`、`/dev/zero`、FIFO 的案例在 Mac 上用真實的 `/dev/zero`、`/dev/urandom`、`mkfifo`，其中 `/proc/self/environ` 在 Mac 不存在，但被拒絕的原因是「它是 symlink」，與目標是否存在無關（李雅英在 Linux box 的重現可再驗）。
- 路徑中間的目錄是 symlink（例如 `a/linkdir/x.log`）時，只要解析後不在 /proc、/dev、/sys 且是一般檔就放行；最後一段是 symlink 則拒絕。
- TOCTOU：檢查與讀取之間檔案被換掉的競態無法完全排除（timeout 與輸出上限是最後防線）。
- `sort`、`grep` 作為管道過濾器仍可接檔名運算元（`grep x /dev/zero`）；已有 timeout 與（light 的）輸出上限，normal 層沒有輸出上限。
- policy 的編碼阻擋清單與 v2 相同，沒有窮舉保證。

## 六、測試怎麼跑（只在 Mac）

```
cd "${ALIFE_MAC_ROOT}/prep_ops"
python3 -B -m unittest test_board_ssh_safe_v3     # 需要 GNU coreutils timeout 在 PATH
python3 -B -m unittest test_board_ssh_safe_v2     # 舊版照跑
python3 -B -m unittest test_board_ssh_safe_v1
```

簽署：GrokBot ALife（Andreeva）　2026-12-12 00:41 Asia/Taipei
