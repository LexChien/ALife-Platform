# Cell feel review package / 細胞視覺審查包

**Location / 位置**: `runs/asal/cell_feel_review_20260917/`
**Date / 日期**: 2026-09-17 (Asia/Taipei)
**Protocol**: `configs/asal/target_cell_fusion_narrative.yaml` + `cpu_tiny`

## Note / 說明
- GIF／keyframes 由 ASAL engine 寫入各次 `runs/asal/<timestamp>/`；本目錄為審查用彙整副本。
- Aggregate results live here as `results.json` (also kept under log for experiment history; old logs not rewritten).

## Aggregate
- valid: 3/3
- accepted: 3/3

## Per seed

| seed | accepted | sequence | score | gif | keyframes | source run |
|---:|---|---|---:|---|---|---|
| 11 | True | [1, 2, 1] | 0.8299 | `runs/asal/cell_feel_review_20260917/seed_11/best.gif` | phase1_birth.png, phase2_split.png, phase3_fusion.png | `runs/asal/20260917-021843` |
| 21 | True | [1, 2, 1] | 0.8198 | `runs/asal/cell_feel_review_20260917/seed_21/best.gif` | phase1_birth.png, phase2_split.png, phase3_fusion.png | `runs/asal/20260917-021912` |
| 31 | True | [1, 2, 1] | 0.8236 | `runs/asal/cell_feel_review_20260917/seed_31/best.gif` | phase1_birth.png, phase2_split.png, phase3_fusion.png | `runs/asal/20260917-021941` |

## Paths
### seed 11
- run: `runs/asal/20260917-021843`
- gif: `runs/asal/cell_feel_review_20260917/seed_11/best.gif` (38076 bytes)
- keyframe `phase1_birth.png`: `runs/asal/cell_feel_review_20260917/seed_11/phase_keyframes/phase1_birth.png` (2144 bytes)
- keyframe `phase2_split.png`: `runs/asal/cell_feel_review_20260917/seed_11/phase_keyframes/phase2_split.png` (4556 bytes)
- keyframe `phase3_fusion.png`: `runs/asal/cell_feel_review_20260917/seed_11/phase_keyframes/phase3_fusion.png` (2574 bytes)

### seed 21
- run: `runs/asal/20260917-021912`
- gif: `runs/asal/cell_feel_review_20260917/seed_21/best.gif` (32939 bytes)
- keyframe `phase1_birth.png`: `runs/asal/cell_feel_review_20260917/seed_21/phase_keyframes/phase1_birth.png` (1919 bytes)
- keyframe `phase2_split.png`: `runs/asal/cell_feel_review_20260917/seed_21/phase_keyframes/phase2_split.png` (4579 bytes)
- keyframe `phase3_fusion.png`: `runs/asal/cell_feel_review_20260917/seed_21/phase_keyframes/phase3_fusion.png` (1834 bytes)

### seed 31
- run: `runs/asal/20260917-021941`
- gif: `runs/asal/cell_feel_review_20260917/seed_31/best.gif` (37970 bytes)
- keyframe `phase1_birth.png`: `runs/asal/cell_feel_review_20260917/seed_31/phase_keyframes/phase1_birth.png` (1905 bytes)
- keyframe `phase2_split.png`: `runs/asal/cell_feel_review_20260917/seed_31/phase_keyframes/phase2_split.png` (4850 bytes)
- keyframe `phase3_fusion.png`: `runs/asal/cell_feel_review_20260917/seed_31/phase_keyframes/phase3_fusion.png` (2728 bytes)

