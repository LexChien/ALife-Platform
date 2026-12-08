# Cancer cell narrative run / 癌細胞過程敘事模擬

**Location**: `runs/asal/cancer_cell_narrative_20260917/`  
**Date**: 2026-09-17 (Asia/Taipei)  
**Config**: `configs/asal/target_cancer_cell_narrative.yaml`  
**Profile**: `cpu_tiny`  
**Result**: 2/2 narrative accepted; sequence `[1, 2, 2, 2]`

## Disclaimer / 聲明
這是 **ALife 視覺敘事隱喻**（initiation → proliferation → invasion → metastasis），  
用來演示「完整過程」的可觀察軌跡。**不是**真實癌症生物學、臨床或病理模型。

## Story arc / 故事弧
| Phase | Target components | 意義 |
|---|---:|---|
| initiation | 1 | 起始：單一轉化細胞團 |
| proliferation | 2 | 增殖：分裂成二 |
| invasion | 2 | 侵襲：拉開、更活躍 |
| metastasis | 2 | 轉移：遠距雙灶定植 |

## Seeds

### seed 11
- run: `runs/asal/20260917-125836`
- accepted: True, score: 0.8856, seq: [1, 2, 2, 2]
- gif: `runs/asal/cancer_cell_narrative_20260917/seed_11/best.gif`
- `phase1_initiation.png` → `runs/asal/cancer_cell_narrative_20260917/seed_11/phase_keyframes/phase1_initiation.png`
- `phase2_proliferation.png` → `runs/asal/cancer_cell_narrative_20260917/seed_11/phase_keyframes/phase2_proliferation.png`
- `phase3_invasion.png` → `runs/asal/cancer_cell_narrative_20260917/seed_11/phase_keyframes/phase3_invasion.png`
- `phase4_metastasis.png` → `runs/asal/cancer_cell_narrative_20260917/seed_11/phase_keyframes/phase4_metastasis.png`

### seed 21
- run: `runs/asal/20260917-125916`
- accepted: True, score: 0.8794, seq: [1, 2, 2, 2]
- gif: `runs/asal/cancer_cell_narrative_20260917/seed_21/best.gif`
- `phase1_initiation.png` → `runs/asal/cancer_cell_narrative_20260917/seed_21/phase_keyframes/phase1_initiation.png`
- `phase2_proliferation.png` → `runs/asal/cancer_cell_narrative_20260917/seed_21/phase_keyframes/phase2_proliferation.png`
- `phase3_invasion.png` → `runs/asal/cancer_cell_narrative_20260917/seed_21/phase_keyframes/phase3_invasion.png`
- `phase4_metastasis.png` → `runs/asal/cancer_cell_narrative_20260917/seed_21/phase_keyframes/phase4_metastasis.png`
