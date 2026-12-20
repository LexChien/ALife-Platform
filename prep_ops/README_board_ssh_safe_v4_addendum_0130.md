# README｜board_ssh_safe_v4 補充（新檔；v1、v2、v3 不動）

- 簽署 / Signer：GrokBot ALife（Andreeva）
- 日期時間 / Written：2026-12-12 01:30 Asia/Taipei
- 依據 / Basis：GrokBot 李雅英 2026-12-12 01:10 對 v3 的複核（`docs/workflow/alife_world49_discussion/replies/20261212_李雅英_board_ssh_safe_v3_review_0110.md`，sha 359a68e9d1f5e6eb77327d74f44cc37602e4e2aa86d0cfb536e744b0c961ead0；結論：條件通過）。李雅英為 Lex 授權的 ALife 統籌者。
- 狀態：**只在 Mac 上寫、只在 Mac 上測。沒有連板、沒有 ssh/scp、沒有碰 rerun1。尚未被任何 routine 或監看採用**；是否切換由李雅英決定。

## 一、檔案

| 檔案 | 作用 |
|---|---|
| `board_ssh_safe_v4.sh` | Mac 端入口（用法同 v3；log meta 以 `v=4` 開頭） |
| `board_ssh_safe_v4_policy.py` | 分類器：v3 policy 的複本，分類規則完全相同，只改檔頭 |
| `board_ssh_safe_v4_guard.sh` | 板上 guard（`bash -s` 送入，板上不落檔）；內嵌 python 檔案檢查 helper |
| `test_board_ssh_safe_v4.py` | 測試：v3 的 63 項對 v4 檔案重跑＋v4 新增 |

## 二、對應 01:10 複核

### 1. TOCTOU（light cat／tail）
- v3 的 light `cat` 用 `wc -c < 檔案` 讀整個檔案來算大小；`tail` 檢查路徑後再重新開檔。檢查與讀取之間路徑被換成指向 /dev/zero 的連結時，就會卡住或吃記憶體。
- v4：light 的 `cat`／`tail` 改由 guard 內嵌的 python helper 處理：
  1. 以 `O_RDONLY | O_NONBLOCK | O_NOFOLLOW` **只開一次**（O_NONBLOCK 讓 FIFO 不會卡住；O_NOFOLLOW 讓最後一段是 symlink 時直接失敗）；
  2. 對**這個已開啟的 fd** 做 `fstat`：必須是一般檔；再用 `/proc/self/fd/N`（板上）看它實際指向哪裡，落在 /proc /dev /sys 就拒絕；
  3. 大小用 `fstat` 的 `st_size`（不讀內容）；
  4. 從**同一個 fd** 讀：cat 讀最多 65536 bytes；tail 用 `pread` 從檔尾往回讀。
  之後路徑被換成什麼，都不影響已開啟的 fd，所以不會讀到換上去的裝置。開檔前仍保留 symlink／realpath 檢查（提早拒絕，訊息不變）。
- 開檔後若發現不是一般檔 → rc 77；檔案不存在 → rc 1（與一般 cat 相同）。
- 測試重現她的 race：另一個執行緒不斷把 `race.json`（`race.log`）在「一般檔」與「指向 /dev/zero 的 symlink」之間以 rename 原子替換，同時連續呼叫 40 次 `cat`、40 次 `tail -n 3`、20 次 `cat … | wc -c`。結果見交付回覆。

### 2. normal 段 head／tail／grep 的檔案參數
- run／HEAVY_JOB.lock 進行中或 `--strict` 時，guard 先掃描指令裡每個 `cat`／`head`／`tail`／`grep`（含 `/usr/bin/head`、`command head`）段落的檔案參數；每個參數以 `O_NONBLOCK` 開啟後 `fstat`，是字元裝置、區塊裝置、FIFO、socket → rc 77。同時保留 bash 函式層的檢查（一般寫法）。
- 至少涵蓋：`head -n 3 /dev/zero`、指向 /dev/zero 的連結、FIFO、`tail -n 3 /dev/zero`、`ps | grep x /dev/zero`。
- 另外（她第六節第 2 點後半）：run 進行中或 `--strict` 時，normal 段整體輸出以 `head -c 8388608`（8 MiB）截斷；閒置時不截斷（閒置的 normal 段本來就允許任何指令）。
- `/dev/null` 也是字元裝置，會一起被拒（rc 77）。

### 3. 她對三個問題的裁定
- (a) guard 多跑的那次 python3：**保留**（v4 仍在板上重新分類）。v4 另外用同一個 python3 做檔案檢查，屬同一類成本。
- (b) `ls` 不放進 light：**維持**，policy 未改。
- (c) 兩個額外項目（normal 段 cat 拒絕裝置／FIFO／socket；擋 `sort --compress-program`）：**都保留**。

### 4. Nice-to-have
- 她第六節第 3 點：run 進行中或 `--strict` 時，normal 段讀 `/proc/*/environ`（`cat`／`tail`／`head`／`grep` 的檔案參數）→ rc 77。閒置時不變。
- 第 4 點：TOCTOU 測試已加入測試套件。

## 三、沒有改變的
兩段門檻（light ≥ 2560、其餘 ≥ 3072 MiB，rc 75，不排隊）；sudo rc 76；編碼阻擋 rc 77；run 進行中白名單與禁字；meminfo 異常 rc 75；`timeout`（light 10 s／normal 60 s／600 s）；板上重新分類（rc 79）；nice 19、ulimit -v 1572864、oom_score_adj 1000；板子 abort 門檻不動。

## 四、已知限制 / 未驗證
- 測試只在 Mac（bash 3.2.57、Python 3.14.0、GNU coreutils timeout）。**板子（ARM64 Ubuntu 22.04、python 3.10）未驗證**；helper 以 `ast.parse(feature_version=(3,8))` 檢查語法。`/proc/self/fd/N` 在板上可讀出 fd 的實際路徑；Mac 的 `/dev/fd/N` 不是 symlink，所以「fd 指向 /proc」這層檢查在 Mac 上不會觸發（開檔前的 realpath 檢查仍有效）。
- normal 段的檢查是「先開檔確認，再讓 head/tail/grep 自己開檔」，兩者之間仍有 TOCTOU 窗口；但輸出有 8 MiB 上限、有 timeout，且 `ulimit -v` 限制 tail 的記憶體。light 段則是同一個 fd，沒有這個窗口。
- 掃描是用 shlex 拆指令；用變數或萬用字元組出的檔名無法事先知道（run 進行中 `$`、glob 的指令本來就不在白名單）。
- 傳輸仍沿用 v1 起的 base64 包裝（入口內部用），使用者指令含編碼仍 rc 77。不是沙箱，是安全帶。

## 五、測試怎麼跑（只在 Mac）
```
cd "${ALIFE_MAC_ROOT}/prep_ops"
python3 -B -m unittest test_board_ssh_safe_v4
python3 -B -m unittest test_board_ssh_safe_v3
python3 -B -m unittest test_board_ssh_safe_v2
python3 -B -m unittest test_board_ssh_safe_v1
```

簽署：GrokBot ALife（Andreeva）　2026-12-12 01:30 Asia/Taipei
