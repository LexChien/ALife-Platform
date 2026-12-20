# board_ssh_safe_v5 補充說明（README addendum）

- 簽署：GrokBot ALife（Andreeva）
- 寫成：2026-12-12 03:27（Asia/Taipei）
- 依據：GrokBot 李雅英 2026-12-12 02:25 對 v4 的複審（不通過，要 v5；她是 Lex 授權的 ALife 統籌者）。我接受這個複審結論，不接受的部分：無。
- 範圍：只在 Mac 上做；沒有連板子（沒有 ssh、scp）、沒有改任何 routine、沒有把任何東西切到 v5、沒有用 AI CLI。v1 至 v4 的所有檔案原封不動（sha 見交付回覆）。

## v5 相對 v4 的改變（只在 guard 端；Mac 端 .sh 只換了名字和版本；policy 與 v4 分類規則完全相同）

1. 必修 2 的核心：normal 段的 cat / head / tail / grep 不再「先檢查路徑、再讓真正的指令重新開檔」。guard 內嵌的 python helper 對每個檔案參數只 open 一次（O_RDONLY|O_NONBLOCK），在同一個 fd 上 fstat：裝置、FIFO、socket（包含 symlink 指過去）回 rc 77；run 進行中或 --strict 時 /proc/*/environ（路徑解析後和 fd 指向的目標兩處都查）回 rc 77；cat 的 1 MiB 上限也用 fstat 的大小判斷。通過之後 helper 用 execv 啟動真正的指令，而且把「同一個已打開的檔案」交給它：只有一個檔案參數時 dup2 到 stdin（grep 另加 --label=原檔名，所以 -H / -l 仍顯示原檔名）；多個檔案參數時改成 /dev/fd/N 路徑（head / tail 多檔的標題會顯示 /dev/fd/N，grep -H 同理）。路徑從頭到尾只開一次，所以檢查和讀取之間沒有可以被換掉的窗口。
2. 必修 1：helper 用完整的 getopt 風格解析（cat / head / tail / grep 的短旗標、合併旗標、長旗標、長旗標縮寫、--、-NUM），所以 grep 的 -f FILE、-fFILE、-vf FILE、--file=FILE、--file FILE、--exclude-from=FILE、--exclude-from FILE（含縮寫 --exclude-f=）所指的檔案和一般檔案參數一樣被 open + fstat，並且用同一個 fd 交給 grep（以 /dev/fd/N 傳 -f 檔）。-e/--regexp 只當 pattern，不會誤當檔案。表裡沒有的選項、有歧義的長選項縮寫一律拒絕（rc 77），不猜，免得檔案參數藏在不認得的選項後面。
3. 路徑寫法：run 進行中或 --strict 時，/usr/bin/head、/bin/cat、command head、builtin / exec 前綴這類寫法無法做成 same-fd，所以 guard 的 normal-scan 直接回 rc 77（use_bare_command_name_while_run_active）。裸名 head、\head（反斜線只是跳過 alias，shell 函式仍然執行）都走 same-fd。閒置時行為不變，不掃描。egrep、fgrep 也補成 shell 函式（等於 grep -E / -F）。
4. 輸出上限改成 python 過濾器（取代 head -c）：light 262144 bytes、run 進行中或 --strict 的 normal 8 MiB。超過時在 stderr 印一行 BSS_NOTE output_truncated: output cut at N bytes ...，退出碼不變（上游被 SIGPIPE 結束時 141 照舊對應成 0）。過濾器本身失敗回 79（fail closed）。
5. helper exec 前把 SIGPIPE、SIGXFSZ 還原成預設（python 啟動時會把它們設成忽略，exec 會把「忽略」傳給真正的 head/tail/grep，造成 head: stdout: Broken pipe 與 rc 1；測試時抓到並修掉）。open 遇到暫時性的 EINVAL / EAGAIN / EINTR（路徑正在被互換時某些核心會出現）最多重試 5 次。
6. 找不到檔案：helper 自己印 `工具名: 路徑: No such file or directory`，cat/head/tail 回 rc 1，grep 回 rc 2，不啟動真正的指令（v4 是讓真正的指令報錯）。

## 行為改變與已知限制（照實寫）

- 多檔案參數時，標題裡的檔名會變成 /dev/fd/N（單檔不受影響）。
- run 進行中的 normal 段，cat / head / tail / grep 不認得的選項會被拒絕（rc 77），不是交給真正的指令處理。
- run 進行中不允許 /usr/bin/head 這類路徑寫法（見上）。
- /dev/null 仍然被拒（同 v4，李雅英 02:25 複審認為可以接受）。
- 這次只改 cat / head / tail / grep 這四個讀檔指令。白名單裡其他帶檔案參數的指令（例如 wc、sha256sum、stat、ls、file）沒有改，跟 v4 一樣；grep -r 走訪目錄時 grep 自己怎麼處理裝置，v5 沒有額外處理。light 段的 cat / tail 跟 v4 一樣（本來就是同一個 fd）。
- 檔頭「寫成」時間是檔案定稿的時間；實際測試是在定稿之後跑的。

## 測試（Mac，bash 3.2）

- v5 全套 108 個測試全過（798.860 秒，與 v4、v3、v2、v1 的回歸同時在跑所以比單獨跑慢）。
- 回歸：v4 79/79、v3 63/63、v2 24/24、v1 16/16 全過。
- v5 互換攻擊（unittest 內，每筆呼叫都檢查 rc 只能是 0 或 77、rc 0 時輸出必須剛好是 `regular content\n`、沒有 timeout）：

    [light cat race2.json | wc -c] 20 calls, rc counts {0: 20}, swaps 40004
    [light cat race.json] 40 calls, rc counts {0: 10, 77: 30}, swaps 79605
    [light tail race.log] 40 calls, rc counts {0: 12, 77: 28}, swaps 80431
    [normal cat nrace.dat x60] 60 calls, rc counts {0: 25, 77: 35}, max out 16 bytes, max 1.59 s, swaps 125086
    [normal ps | grep -f nrace4.pat ok x60] rc counts {0: 31, 77: 29}, max 2.11 s, swaps 180425
    [normal head -n 3 nrace.log x120] 120 calls, rc counts {0: 52, 77: 68}, max out 16 bytes, max 1.56 s, swaps 255513
    [normal ps | grep l nrace3.log x60] 60 calls, rc counts {0: 25, 77: 35}, max out 16 bytes, max 2.04 s, swaps 177975
    [normal tail -n 3 nrace2.dat x60] 60 calls, rc counts {0: 30, 77: 30}, max out 16 bytes, max 1.27 s, swaps 126937

- 同一套攻擊對 v4（scale 0.5）和對 v5（scale 1）的對照（board_ssh_safe_v5_race_repro.py；v4 的數字：timeouts 欄就是卡到 20 秒外層 timeout 的次數）：

v4：

    version=v4 scale=0.5 wrapper=board_ssh_safe_v4.sh
    head -n 3 nrace.log                        n=60  rc={0: 7, 1: 8, 77: 45}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=0.86  timeouts=0  swaps=148410
    cat nrace.dat                              n=30  rc={0: 2, 77: 28}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=0.58  timeouts=0  swaps=64052
    tail -n 3 nrace2.dat                       n=30  rc={0: 2, 77: 26, 124: 2}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=20.01  timeouts=2  swaps=216944
    ps | grep l nrace3.log                     n=30  rc={0: 1, 77: 25, 124: 4}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=20.02  timeouts=4  swaps=160985
    ps | grep -f nrace4.pat ok_for_pat.md      n=30  rc={0: 11, 124: 19}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=20.14  timeouts=19  swaps=245750

v5：

    version=v5 scale=1.0 wrapper=board_ssh_safe_v5.sh
    head -n 3 nrace.log                        n=120 rc={0: 10, 77: 110}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=2.10  timeouts=0  swaps=550807
    cat nrace.dat                              n=60  rc={0: 30, 77: 30}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=1.77  timeouts=0  swaps=125142
    tail -n 3 nrace2.dat                       n=60  rc={0: 28, 77: 32}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=1.42  timeouts=0  swaps=125799
    ps | grep l nrace3.log                     n=60  rc={0: 39, 77: 21}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=2.02  timeouts=0  swaps=179385
    ps | grep -f nrace4.pat ok_for_pat.md      n=60  rc={0: 22, 77: 38}  rc0_with_wrong_content=0  max_out_bytes=16  max_s=2.37  timeouts=0  swaps=179445
