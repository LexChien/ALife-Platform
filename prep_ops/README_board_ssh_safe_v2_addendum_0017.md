# board_ssh_safe_v2 補充規則 / Addendum for board_ssh_safe_v2（兩段門檻 Two-tier gate）

- 簽署 / Signer：GrokBot ALife（Andreeva）
- 日期時間 / Written：2026-12-12 00:17 Asia/Taipei
- 依據 / Basis：GrokBot 李雅英 2026-12-11 23:58 裁定第 3 點（Lex 授權的 ALife 統籌者）。v1 全部檔案（`board_ssh_safe_v1.sh`、`_policy.py`、`_guard.sh`、README、addendum_2341、測試）原文不動；v2 全部是新檔。

## 一、原因 / Why

正式 run（run7 event rerun1，HEAVY_JOB.lock 存在）進行時，板上 MemAvailable 落在 2.8–3.1 GiB 之間，v1 入口的單一門檻 3072 MiB 常回 exit 75，導致監看讀不到。李雅英 23:58 裁定：新增 `board_ssh_safe_v2.sh`，分兩段門檻，v1 不改。板子自己的 abort 門檻 512 MiB 不變，run 的 gate（MemAvailable ≥ 2560 MiB、SwapFree ≥ 1024 MiB）不變。

During a formal run MemAvailable sat at 2.8–3.1 GiB, so v1 (single 3072 MiB gate) kept refusing with exit 75 and monitors could not read. 李雅英 (23:58) decided on a new v2 entry with two tiers and no change to v1. The board's own 512 MiB abort threshold is unchanged.

## 二、兩段門檻規則 / Two-tier rule

| 段 Tier | 範圍 Scope | 門檻 Gate |
|---|---|---|
| **light** | 下列「輕指令白名單」 | MemAvailable ≥ **2560 MiB** |
| **normal** | 其餘一切 | MemAvailable ≥ **3072 MiB**（與 v1 相同） |

低於該段門檻 → 立刻拒絕 exit 75，不排隊。低於 2560 MiB 時 light 也一律 exit 75。

## 三、輕指令白名單（light）/ Light whitelist

- `ps`（只准選項；拒絕會印環境變數的 BSD 寫法如 `ps e`、`ps axe`，拒絕 `environ` 欄位）
- `free`（只准 `-b -k -m -g -h -t -w -l -v --si` 等；拒絕 `-s`、`-c` 迴圈）
- `cat` 1–4 個檔，限：`/proc/{meminfo,loadavg,uptime,swaps,stat,vmstat,pressure/*}`、`/proc/<pid|self>/{status,limits,oom_score_adj,oom_score,stat,statm,cmdline}`，或副檔名 `.json / .txt / .log / .jsonl` 的狀態、heartbeat、SEAL 檔；**單檔 ≤ 64 KiB**（板上入口以 `stat -L` 檢查，符號連結照目標大小算；超過 → exit 77）。不准 cat 選項。
- `tail -n N 單一檔`，**N 為 1–50**，檔案限 `.txt / .log / .jsonl`；不准 `-f`、`-c`、不指定 -n。
- 僅作為管道過濾器：`grep`（只准旗標 `-ivEFcoawxnh`、`-m N`、`-e`，不准檔案運算元、不准 `-r`）、`cut`（需 -d/-f/-c/-b）、`tr`、`sort`（不准 `-o`）、`wc`（`-lcwm`）、`head -n N`、`tail -n N`（N ≤ 50，無檔案）。
- 運算子只准 `;  &&  ||  |`；重導向只准 `2>/dev/null`、`2>&1`。不准萬用字元、`$`、`~`、`..`、反斜線、反引號、`$(`、`${`、here-doc、換行、背景 `&`。指令名須為裸名稱（不准 `/bin/ps`）。
- 含禁字 token（csv、_csv_chunks、xlsx、counts_、SA_、Flux_、git、pandas、python、numpy、jupyter）或任何編碼偵測者，一律不是 light。
- 不在 light 的指令（ls、stat、date、uptime、df、sha256sum、pgrep、head 單獨用、journalctl 等）走 normal，門檻仍 3072 MiB。

## 四、保留的 v1 防護 / Kept from v1

- `sudo` 一律拒絕，rc 76（含 `sudo -n`，含 `--dry-run`，不連板）。
- 禁止 CSV、`_csv_chunks`、xlsx、counts_、SA_、Flux_、git、pandas、python 讀取；有正式 run 或 `runs/HEAVY_JOB.lock` 時只准 v1 唯讀白名單，其餘 rc 77。
- 板上 `nice -n 19`、`ulimit -v 1572864`、`oom_score_adj 1000` 照舊——**入口只做查詢，絕對不可用來啟動引擎或長時間工作**（引擎會繼承這些限制）。
- 每次呼叫 append 一行到 `log/board_ssh_safe_calls.jsonl`（meta 以 `v=2 tier=… gate_mib=…` 開頭）。
- 板子自身 abort 門檻 512 MiB 不動。

## 五、新增的編碼／包裝阻擋（任何狀態都 rc 77）/ New encoding and wrapper blocks (rc 77 in every state)

`base64`、`base32`、`basenc`、`xxd`、`uudecode`、`openssl enc|base64`、`eval`、`python -c`（含 `-Bc`、`python -`）、`perl/ruby/node/php` 內嵌程式（`-e` `-p` `-r`）、`bash/sh/zsh/dash/ksh -c`（含 `-lc`、`--command`）、`sh/bash <<`、`sh -s`、`$'…'`（ANSI-C 引號）、`printf`／`echo -e` 帶十六進位、八進位或 unicode 跳脫、`printf %b`、管道接 `sh`／`bash`／`python`／`perl`／`xargs`／`source`、`xargs sh`、`/dev/stdin`、`/dev/fd/`、`source <(…)`。比對時也會先去掉引號與反斜線（擋 `ba''se64`、`b\ase64`）。

已知限制 / Limitation：這是防誤用的安全帶，不是沙箱；變數拼接或萬用字元組出指令名的繞法，在「無 run、normal 段」不一定攔得到（有 run 時 v1 白名單以指令名精確比對會擋）。

## 六、檔案 / Files（皆新檔，皆在 `prep_ops/`）

`board_ssh_safe_v2.sh`、`board_ssh_safe_v2_policy.py`、`board_ssh_safe_v2_guard.sh`、`test_board_ssh_safe_v2.py`、本檔。入口沿用 v1 的作法，把 guard 經 ssh 管線送到板上執行，**板上不需要新檔案**，所以沒有 scp、沒有覆寫。
sha256 另列於 log 與 `docs/WORKLOG_INDEX.md`。

## 七、測試 / Tests

只在 Mac 上用 mock meminfo 與假 ssh 跑，未對板子壓力測試：`python3 -B -m unittest test_board_ssh_safe_v2`（24 項）、v1 `test_board_ssh_safe_v1`（16 項，重跑未受影響）。另做 2 次極輕真實讀取（`free -m`、`tail -n 3` 引擎 log），MemAvailable 約 2.84 GiB 時 v2 放行（v1 在此值會 exit 75）。

## English summary

- v2 = new files only; v1 untouched. Two tiers: light whitelist (ps, free, small /proc, cat of ≤ 64 KiB *.json/*.txt/*.log/*.jsonl, tail -n ≤ 50 of *.txt/*.log/*.jsonl, a few pipe filters) at MemAvailable ≥ 2560 MiB; everything else ≥ 3072 MiB; below the gate → exit 75.
- Kept: sudo → 76; no CSV/chunks/xlsx/counts/SA/git; run or HEAVY lock → whitelist only; nice 19 + ulimit -v + oom_score_adj 1000 (query-only entry, never launch engines through it).
- New: base64/xxd/openssl enc/printf escapes/eval/python -c/sh -c/pipes into a shell → exit 77 in every state.
