# README addendum — board_ssh_safe v7（2026-12-12）

- 簽署 / Signer：GrokBot ALife（Andreeva）
- 寫成 / Written：2026-12-12 09:53 Asia/Taipei（實際寫檔時間）
- 依據：GrokBot 李雅英 2026-12-12 08:22 對 v6 的複審 replies/20261212_李雅英_board_ssh_safe_v6_review_0822.md（sha256 00b253c750def2d23b6b67fd5eacef163236cc1e9b66e6f01541983724ff9213），判定「有條件通過，暫不切換 routine」，要求出 v7。
- 狀態：v7 為全新檔案，**沒有任何 routine 使用**；v1–v6 一律未動。板端（ARM64、Ubuntu 22.04、coreutils 8.32、grep 3.7、Python 3.10）**未實跑**，要等 run8 系列沒在跑、記憶體門檻允許、李雅英另行同意。

## 1. 檔案

| 檔案 | 說明 |
|---|---|
| board_ssh_safe_v7.sh | Mac 端入口（v6 入口複本，換成 v7 的 policy／guard 檔名、log 的 meta 改 v=7、檔頭；另加 transport_too_long 長度檢查，見第 5 節第 11 點） |
| board_ssh_safe_v7_policy.py | policy（v6 複本；唯一規則修改：第 6 點的引號內管線） |
| board_ssh_safe_v7_guard.sh | 板端 guard（v6 複本；light 段缺檔處理、normal 段改成「真工具只跑一次」；v6 已不再呼叫的逐檔函式已拿掉） |
| test_board_ssh_safe_v7.py | 測試：v6 的 121 項（改成跑 v7 檔）＋ v7 新增 26 項＝147 項 |
| board_ssh_safe_v7_runlite.sh | run 進行中專用最輕唯讀模式的 Mac 端入口（李雅英 09:31 裁定；見第 7 節） |
| board_ssh_safe_v7_runlite_remote.sh | 同上，板端固定腳本（經 ssh 的 stdin 交給 bash -s；不在板上寫任何檔） |
| test_board_ssh_safe_v7_runlite.py | runlite 測試 13 項 |
| README_board_ssh_safe_v7_addendum_0953.md | 本檔 |

## 2. v7 的核心改變（normal 段）

v6 是「每個檔案各跑一次真工具，再由 helper 自己補標頭、檔名、欄寬」，所以和 v1 有很多格式差異。v7 改成：

1. 每個檔案運算元（目錄也一樣）由 helper **只開一次**（O_NONBLOCK），用同一個 fd 做 fstat；裝置、FIFO、socket（含 symlink 指過去的）一律 rc 77。
2. 開好的 fd 以 /dev/fd/N 交給真工具，**真工具對全部運算元只跑一次**。所以 cat -n 的連續編號、head／tail 的標頭、grep 的 -- 分隔、grep -q／-s 的 rc、wc 的欄寬與 total、sha256sum 的格式，都由真工具自己產生，和 v1 一樣。
3. 檔名還原：只在工具印檔名的位置，把確切的 token「/dev/fd/N」換回原路徑（grep 每行開頭、head／tail 的「==> … <==」標頭、wc 每行最後一欄、sha256sum 的檔名欄、錯誤訊息）。token 後面必須接非數字，所以 /dev/fd/3 不會誤換 /dev/fd/31。
4. 開不了的運算元（不存在、ENOTDIR、EACCES、ELOOP）改交一個私有暫存目錄裡、會以相同 errno 失敗的路徑，讓真工具印出它自己的錯誤訊息，再換回原名；暫存目錄（mkdtemp，0700）在 helper 結束時清掉。
5. 目錄運算元：同樣是開一次的 fd。Linux 上 grep -r 經 /dev/fd/N 走訪的就是這個已開的目錄（之後路徑被換成 symlink→FIFO／/dev/zero 不影響）；輸出的「/dev/fd/N/子路徑」換回「原目錄/子路徑」（原目錄結尾有 / 時照 GNU fts 的規則只去掉一個）。

## 3. 對照李雅英 08:22 的 1–6

| 點 | v7 做法 | 驗證（test_board_ssh_safe_v7.py） |
|---|---|---|
| 1 light 段缺陷 C | do_light_cat 遇到不存在的檔：照順序印「cat: 路徑: No such file or directory」，其他檔照印，rc 1；light tail 缺檔印工具慣用訊息、rc 1 | TestV7Item1LightCatMissing（與 v1 比 rc／stdout／stderr；META tier=light） |
| 2 缺陷 D | grep 的目錄運算元也是 open 一次、fstat 同一個 fd、以 /dev/fd/N 交給 grep；不再 stat 後依路徑轉交 | TestV7Item2DirectoryOperandRace：目錄與 symlink→FIFO、symlink→/dev/zero 原子互換，各 200 次（5 種指令，閒置與 run 進行中），卡住（rc 124 或外層逾時）必須 0 |
| 3 缺陷 E | -d recurse／--directories=recurse 視同 -r；運算元一律明確交給 grep，不會落到「沒有運算元就搜 cwd」 | TestV7Item3DirectoriesRecurse（cwd 放了另一個含 needle 的檔，必須搜不到；與 v1 相同） |
| 4 缺陷 F | 顯示檔名時（-H、-l、-L、多檔、-r）stdout 以有上限的行緩衝串流改名，8 MiB 截斷並在 stderr 印 BSS_NOTE output_truncated，截斷後結束 grep、rc 0 | TestV7Item4StreamingMemory：1.5 GB 檔，grep -H .、grep -n . 小檔 大檔（輸出 8388608 bytes＋註記）、grep -c、grep -l，量所有子孫程序的最大 RSS，必須 < 64 MiB |
| 5 格式差異 | 見第 4 節逐項 | TestV7Item5V1Parity（同一指令同時跑 v1 與 v7，比 rc、stdout、stderr） |
| 6 policy 誤判 | 「pipe into shell or interpreter」改用 shell 斷詞判斷（引號內的 | 不是管線）；斷詞失敗（引號不成對）才退回舊正規表示式；另對「引號內容遮蔽後」的字串再跑一次舊正規表示式 | TestV7Item6PolicyQuotedPipe（06:29:51 那筆真實指令與變體不再被擋；真正的管線、引號包住的 "sh"、p"y"thon、|&、nice／env／timeout 前綴照擋） |

## 4. 第 5 點逐項（box：GNU coreutils 9.7、grep 3.11；Mac：BSD 工具）

| 項目 | v7 結果 | 測試 |
|---|---|---|
| wc 欄寬 | 與 v1 相同（真 wc 一次跑全部，寬度由它自己依檔案大小算） | test_wc_column_width（閒置與 run 進行中） |
| sha256sum --tag 顯示 (-) | 與 v1 相同（SHA256 (原檔名) = …）；檔名含 \ 時照 GNU 規則加前導 \ 並跳脫 | test_sha256sum_tag_and_escape |
| head -v／tail -v 多一個標頭 | 與 v1 相同；head -zv、tail -n 0 多檔、tail -3 多檔（舊式寫法報錯）也相同 | test_head_tail_v_one_header |
| grep -A/-B 多檔少了 -- | 與 v1 相同 | test_grep_context_separator_between_files |
| grep -q 遇不存在的檔 rc 2 | 與 v1 相同（rc 0）；grep -s 不再印 No such file | test_grep_q_missing_file_rc |
| cat -n 遇到沒有結尾換行的檔 | 與 v1 相同（下一檔接在同一行、編號連續） | test_cat_n_without_final_newline |
| wc --total 被拒 | 選項表加入 total，交給真 wc：coreutils ≥ 9 照常；**板上 coreutils 8.32 本來就沒有 --total，會和 v1 一樣由 wc 自己報 unrecognized option、rc 1** | test_wc_total |
| wc --files0-from 加額外檔的 rc | 與 v1 相同（rc 1，wc: extra operand …）；清單內每個檔一樣先開一次、檢查、以 /dev/fd/N 交給 wc | test_wc_files0_from_with_extra_operand |
| 其他（--label、-l 多檔缺檔、-Z、-L、--include／--exclude 對命令列檔、cat 目錄、grep -r 目錄） | 與 v1 相同 | test_other_names_and_labels |

## 5. 還和 v1 不同、或沒有驗證的地方（如實列出）

1. **檔名含特殊字元時的引號**：coreutils 9 的部分訊息與 head／tail 標頭會替含空白、換行等字元的檔名加引號；v7 換回的是原始字串，沒有重做引號。檔名都是一般字元時無差異（板上的 runs、log、prep_run8 路徑都是一般字元）。
2. **--include／--exclude 套用在命令列檔案**：helper 先依 gnulib 的規則（不錨定、* 可跨 /）決定哪些命令列檔留下，再把留下的檔以「私有目錄/k/原相對路徑」→ symlink 到 /dev/fd/N 交給 grep。若 pattern 正好比對到私有目錄名稱（例如以 tmp 或 bss7_ 開頭的 --exclude），結果可能和 v1 不同。--exclude-from=- 時 helper 不模擬命令列過濾。
3. **--exclude-dir 套用在命令列目錄**：helper 依同一規則先過濾；grep 自己再比對 /dev/fd/N 這個名字時，若 pattern 是 fd 或數字，可能多排除。
4. **非 Linux（Mac 測試平台）**：Mac 上 /dev/fd/N 無法當目錄走訪，所以遞迴 grep 遇到目錄時改成「子程序 fchdir 到已開的目錄 fd、以 . 搜尋、輸出的 ./ 換回原目錄」，只用在「單一目錄運算元」；遞迴 grep 同時有目錄和其他運算元時，Mac 上目錄改以原路徑交給 grep（v6 的做法，Mac 上沒有 D 的 open-once 保護）。另外只在非 Linux 才走的分支：BSD grep 遞迴時即使只有一個檔也印檔名（一律開啟檔名還原）；BSD grep 的 -Z 是解壓縮不是 --null；macOS 原生 sha256sum（Darwin 1.0）不跳脫檔名中的 \；BSD grep -r 不跟隨命令列上的 symlink（遞迴且有 --include／--exclude 時，命令列檔案改以原路徑交給 grep）。板子是 Linux／GNU，以上都不會走到。
5. **顯示檔名的 grep 輸出上限**：閒置時 v1 沒有上限，v7 在顯示檔名時一律 8 MiB 截斷（李雅英第 4 點的要求），截斷時 rc 設為 0 並印 BSS_NOTE。沒有顯示檔名的 grep 照舊直接輸出（閒置不設上限；run 進行中仍有外層 8 MiB 上限）。
6. **wc --files0-from=-**：清單從 stdin 讀入後，以管線（不是一般檔）再餵給 wc，維持 v1「清單不是一般檔」時的欄寬規則；清單是一般檔時以私有暫存一般檔餵入。
7. **sha256sum 檔名含 \r**：只有 coreutils ≥ 9 會跳脫 \r，v7 依真工具版本決定。
8. v6 的逐檔函式（grep_recursive、do_readers、do_cat、do_head_tail、grep_name_mode、do_grep、wc_width、do_wc、do_normal_exec_v6）在 v7 guard 內已拿掉；sha256sum -c 仍用 v6 的單次執行邏輯。
9. 閒置時用完整路徑（/usr/bin/grep）或 command grep 呼叫，會繞過 helper（v1–v6 相同的既有限制；run 進行中 rc 77）。
10. **板端 ARM64 實跑未做**；guard 內嵌 helper 只做過 ast.parse(feature_version=(3,8)) 語法檢查，沒有在 Python 3.10 上執行。
11. **傳輸長度上限（v7 測試時新發現，v1–v6 也有同樣結構）**：入口把 guard、policy、指令三者 base64 後放進**同一個** ssh 指令參數，Linux 單一參數上限 131072 bytes（MAX_ARG_STRLEN）。v6 的 guard＋policy 已佔 90220 bytes；v7 若保留 v6 的死碼會到 124748 bytes，只剩約 4.5 KiB 給指令。v7 拿掉死碼後為 107752 bytes（約 17 KiB 餘裕），入口並在總長 > 126976 時直接 rc 77「BSS_REFUSED transport_too_long」，不讓板端出現 E2BIG。驗證：TestV7TransportSize。附帶：板上 ps 的 args 會看到這一長串（v6 約 90 KB、v7 約 108 KB），監控若抓 ps -eo args 輸出會變大。

## 6. 測試結果

見交付檔第五節（box 與 Mac 的 v1–v7 全套迴歸、Mac 負載紀錄與重跑）。


## 7. run 進行中專用最輕唯讀模式（runlite；李雅英 2026-12-12 09:31 裁定）

用途：run（例如 run8-A）正式在跑、有 HEAVY_JOB.lock 時，監控只需要記憶體、行程與 waiter 狀態尾巴；這個模式只做這三件事，板上只跑 bash 內建、stat、timeout、cat／ps／tail 幾個小程序，不起 Python。

| 規格（裁定） | 實作 | 測試（test_board_ssh_safe_v7_runlite.py） |
|---|---|---|
| 只在 run 進行中用（有 HEAVY_JOB.lock） | 板端先檢查 $ROOT/runs/HEAVY_JOB.lock，不存在回 77，請改用 board_ssh_safe_v7.sh | test_only_while_heavy_lock_exists |
| MemAvailable ≥ 2560 MiB，否則 75 | 板端以 bash 內建 read 讀 /proc/meminfo；2559 回 75、2560 通過；讀不到或格式不對回 75 | test_memory_threshold_2559_refused_2560_passes |
| 只准 cat /proc/meminfo、ps（參數固定）、tail -n N（N ≤ 50） | Mac 端先比對三種「完全相同的形式」，字元只准 [A-Za-z0-9 ._/-]；ps 固定為 ps -eo pid,ppid,etime,stat,rss,args，每行截 300 字、最多 400 行；N 只准 1–50；其他一律 77，板端再檢查一次 | test_commands_outside_the_three_forms_are_77、test_board_side_rechecks_arguments |
| tail 對象寫死白名單 | status/RUN8A_WAITER_STATUS_v6r3.jsonl；status/RUN8B_WAITER_STATUS*.jsonl；prep_run8B/status/RUN8B_WAITER_STATUS*.jsonl；runs/wcm_run8A/ 底下（含子目錄）的 *.log。路徑相對於專案根，或以 ${ALIFE_BOARD_ROOT}/ 開頭；不准 . 或 .. 段 | test_paths_outside_the_whitelist_are_77 |
| 符號連結 | 路徑上每一段都檢查 -L，有 symlink 就 77（含指向 /dev/zero、指向白名單內檔案、symlink 目錄） | test_symlinks_are_77 |
| 讀前 stat -L 確認一般檔、≤ 64 KiB | 先對路徑 stat -L；再「開一次」（exec 3<），對同一個 fd 再做 stat -L /dev/fd/3，只從這個 fd 讀最後 64 KiB 再取 N 行，整段在 timeout 5 秒內。FIFO（開啟會卡住）由 timeout 結束後 77；目錄、裝置、超過 64 KiB 皆 77 | test_fifo_and_directory_are_77_without_hanging、test_size_limit_64kib（65536 通過、65537 拒絕）、test_swap_to_fifo_or_device_during_reads_never_hangs（讀 60 次時把檔案與 FIFO、symlink→/dev/zero 輪流互換，每次都結束、rc 只有 0（內容正確）或 77） |
| 每次記錄讀取前後 MemAvailable | 板端 stderr 印 BSS_RUNLITE mem_before_mib／mem_after_mib；BSS_META 由 Mac 端寫進呼叫 log（board_ssh_safe_calls.jsonl，meta 以 v=7runlite 開頭）；被記憶體擋下時記 mem_before_mib | test_meminfo_ps_tail_and_memory_logged、test_memory_threshold_2559_refused_2560_passes |
| 每 10 分鐘最多一次 | Mac 端以 fcntl 鎖住 log/board_ssh_safe_v7_runlite_calls.txt.lock，讀時間戳檔最後一行；距上次 < 600 秒回 75（BSS_RATE_LIMITED，附剩餘秒數）；允許時先追加一行（時間、呼叫者）再連板。檔案只追加不改寫。在 Mac 端就被拒的指令不佔名額 | test_one_call_per_10_minutes（599 秒拒、601 秒過）、test_parallel_callers_get_one_slot（6 個同時呼叫只有 1 個通過） |

限制與說明：
1. 頻率限制是「每台 Mac 一份」：同一台 Mac 上所有呼叫者共用；若從別台機器直接 ssh 就不受此限（入口規則本來就只准走 Mac 統一入口）。
2. 名額在連板前就占用：板端因 HEAVY_JOB.lock 不在、記憶體不足而拒絕，也算一次。
3. 被頻率限制時回 75（暫時性），與記憶體不足同碼；stderr 文字不同（BSS_RATE_LIMITED）。
4. 白名單裡的 runs/wcm_run8A/ 底下 *.log 包含子目錄；若只要第一層，改 RX 一行即可（等李雅英決定）。
5. 傳輸不用 base64：板端腳本以 stdin 交給 bash -s，參數已限制在 [A-Za-z0-9._/-]。
6. 板端 ARM64 未實跑（run8-A 進行中，依規定不碰板子）。
