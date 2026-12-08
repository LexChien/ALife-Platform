# 人工細胞模擬 M0–M3 實測結果 / Artificial cell simulation M0–M3 measured results

ZH：2026-11-22，Asia/Taipei，全部在 Jetson Orin 上執行（Lex 2026-11-22 18:38 指示 D6 改為全部在 Jetson、D5 改為 CPU+GPU 全頻跑）。本檔所有數字來自本目錄的原始輸出：`gates.json`、`fullload.json`、`tegrastats*.log`、`tegrastats*_summary.json`。

EN: November 22, 2026, Asia/Taipei. Everything ran on the Jetson Orin (Lex changed D6 to Jetson-only and D5 to CPU+GPU at full use). Every number below comes from the raw files in this directory.

## 1. 環境 / Environment（實測 / measured）

| 項目 / Item | 值 / Value |
|---|---|
| 主機 / Host | ubuntu (Jetson Orin), Linux 5.15.148-tegra aarch64, Ubuntu 22.04.5 |
| L4T / JetPack | R36.4.7 (GCID 42132812, 2025-09-18) = JetPack 6.2.x |
| CUDA | 12.6 (nvcc V12.6.68), cuDNN 9.3.0.75 |
| GPU | Orin, compute capability 8.7 (sm_87) |
| CPU / RAM | 6 cores, 7,802,736 kB total (7,620 MB as reported by tegrastats) |
| 電源模式 / Power mode | `NV Power Mode: MAXN_SUPER` (mode 2) — 已是最高模式 / already the max mode |
| `jetson_clocks` | **未執行 / not run**: 需要 sudo 密碼（`sudo: a password is required`），未繞過 / needs a sudo password, not bypassed |
| 磁碟 / Disk | 750 GB free on /dev/nvme0n1p1 |
| Python / 套件 | repo `.venv` Python 3.10.12 (numpy 1.26.4) for tests; `~/venvs/cell_sim` with **torch 2.8.0 (cu126, aarch64 Jetson wheel)** + numpy 1.26.4 for runs |
| torch 來源 / wheel source | `pip install torch==2.8.0 --index-url=https://pypi.jetson-ai-lab.io/jp6/cu126`（JetPack 6 / CUDA 12.6 官方建議來源） |
| GPU 證明 / GPU proof | `torch.cuda.is_available() = True`, device `Orin`, cap (8,7), cuda 12.6; 2048³ fp32 matmul ×20 = 0.535 s → **642.3 GFLOP/s** |
| git HEAD（跑測時 / at run time） | dd1b1ae（本次新程式碼之後 commit 為 626283b / a4ffdc1 / 6765bd5） |

## 2. 參數來源 / Parameter provenance（gates.json `provenance`）

- 常數總數 / constants: **33**
- 文獻值 / literature-sourced: **19**
- 假設或推導 / assumed or derived (含 1 個校準值): **6**
- 無來源估計 / ESTIMATE-UNMEASURED: **8**（占 **24.2%**，低於 Plan 44 的 40% 停損線）
- ESTIMATE-UNMEASURED 清單: `adenylate_pool`, `area_per_lipid_nm2`, `atp_initial_fraction`, `atp_km`, `atp_per_lipid`, `k_glucose_per_transporter_per_s`, `k_replication_bp_per_s`, `maintenance_atp_per_s`
- **校準聲明 / calibration disclosure**：`k_lipid_per_enzyme_per_s = 0.06070201741865929` 是用二分法反解，使中位倍增時間等於文獻實測的 105 分鐘（C0715/C0862）。因此 M3 的倍增時間門檻是 **離散度檢查，不是獨立預測**。校準過程見 `tools/run_cell_sim.py calibrate` 輸出：k=10 → 6159 s（複製速率成為上限）、k=0.0453 → 8100 s、k=0.0607 → 6300 s。

## 3. 門檻結果 / Gate results

| 門檻 / Gate | 要求 / Requirement | 實測 / Measured | 結果 |
|---|---|---|---|
| M0-a 既有測試不退步 | 原 282 OK / 9 skipped | `./tools/run_tests.sh`：**302 OK, 10 skipped**（+20 新測試，+1 skip 因 repo `.venv` 的 torch 壞掉：libcusparseLt.so.0） | **PASS** |
| M0-b 新測試 ≥ 10 個 | ≥ 10 | **20** 個（`tests/test_cell_sim.py`，0.44 s） | **PASS** |
| M0-c 參數來源 100% 標記 | 全部標記 | 33/33 有 source；8 個標 ESTIMATE-UNMEASURED | **PASS** |
| M1-a mRNA 穩態 vs 解析解誤差 ≤ 5% | ≤ 5% | 解析 553.47、實測 559.66 → **1.12%**（1,208 筆取樣） | **PASS** |
| M1-b 變異係數符合 Poisson ±20% | ±20% | CV 實測 0.04614 / Poisson 0.04251 → 比值 **1.085** | **PASS** |
| M2-a ATP 池每步閉合誤差 ≤ 1% | ≤ 1% | **0.0**（最大值，6,000 s 模擬） | **PASS** |
| M2-b DNA 複製每 bp 1 ATP | = 1 | **1.0**（全基因組 543,379 bp → 543,379 ATP） | **PASS** |
| M2-c ATP 不足 / shortfall | 應為 0 | **0.0** | **PASS** |
| M3-a 倍增時間落在 88–112 分鐘 | 全部落在區間 | 4,336 個細胞（CPU 240 + GPU 4,096）：中位 **6,306 s = 105.1 min**、最小 6,186 s = 103.1 min、最大 6,429 s = 107.2 min，**100% 在區間內** | **PASS**（但為校準後的離散度檢查） |
| M3-b 單細胞週期 wall time ≤ 30 分鐘 | ≤ 1,800 s | CPU 每個完整週期 **0.31 s**（240 runs / 6 行程 / 74.3 s）；GPU 批次 4,096 細胞 **27.2 s** | **PASS** |

## 4. CPU+GPU 全頻負載 / Full-load run（`fullload.json`, `tegrastats_fullload*`）

| 項目 / Item | 實測 / Measured |
|---|---|
| 工作量 / Workload | CPU 900 個細胞（6 行程）＋ GPU 3 批 × 16,384 = 49,152 個細胞，**同時執行**；合計 **50,052 個細胞的完整細胞週期** |
| 總時間 / Wall time | **302.4 s** |
| CPU 每核平均負載 / mean load per core | 73.9 / 74.0 / 74.1 / 74.3 / 77.7 / 76.8 %（全核平均 **75.1%**，峰值每核 **100%**） |
| CPU 頻率 / frequency | 平均 1,535–1,545 MHz（核 0–3）、1,382 MHz（核 4–5），最高 **1,728 MHz**（MAXN_SUPER 上限） |
| GPU GR3D | 平均 **32.6%**，峰值 **99%** |
| RAM | 峰值 **5,495 / 7,620 MB**；SWAP 峰值 928 MB |
| 溫度 / Temperature | tj 峰值 **63.75 °C**，GPU 峰值 62.5 °C |
| 功耗 / Power | VDD_IN 平均 **9,977 mW**，峰值 **18,282 mW** |
| GPU 倍增時間 / doubling | 三批中位數 6,306 / 6,306 / 6,307 s，最小 6,158 s、最大 6,462 s |

ZH 誠實說明：
1. CPU 平均 75%（非 100%）有兩個原因：(a) 這台 Jetson 同時在跑使用者的 chrome 與 grok-bot（量測時 ps 顯示兩者各約 65–73% CPU）；(b) tegrastats 取樣涵蓋了工作開始前與結束後的區間。峰值每核 100% 證明工作本身能吃滿。
2. GPU 平均 GR3D 32.6%：本模型每步只做小張量運算，是 **kernel launch 綁定**，不是算力綁定；提高 batch 可提高效率但不會讓 GR3D 長期接近 100%。這是觀察，不是調校後的結論。
3. 第一次全頻嘗試用 3 個 GPU 行程 × batch 16,384 時出現 `NvMapMemAllocInternalTagged ... error 12`（統一記憶體不足）訊息，但三個批次最後都完成並回報結果；若要再放大 batch 必須先降低其他程序的記憶體佔用。
4. `jetson_clocks`（把時脈鎖在最高）未執行，因為需要 sudo 密碼。電源模式已是 MAXN_SUPER。

## 5. 原始檔案 / Raw files

| 檔案 / File | 內容 |
|---|---|
| `gates.json` | M1/M2/M3 全部門檻、環境、參數來源與每個參數的 source（71 KB） |
| `gates_run.log` | gate 執行輸出 |
| `fullload.json` | CPU+GPU 同時全頻的結果 |
| `fullload_run.log` | 全頻執行輸出（含 NvMap 記憶體訊息） |
| `tegrastats.log` / `tegrastats_gates_summary.json` | gate 期間的逐 2 秒遙測與摘要 |
| `tegrastats_fullload.log` / `tegrastats_fullload_summary.json` | 全頻期間的逐 2 秒遙測與摘要 |

## 6. 尚未做的事 / Not done

- ZH：M4（Min 振盪分裂）、M5（遺傳譜系）、M6（族群演化）、M7（自動報告）未實作，依 Plan 44 D3 等第一階段驗收後再開。
- ZH：空間層（LX）未啟用（D2）。多細胞發育（P5）未做（E1）。
- ZH：沒有碰受保護檔案、沒有啟動任何生成模型、沒有動 Mac 的 llama-server。
