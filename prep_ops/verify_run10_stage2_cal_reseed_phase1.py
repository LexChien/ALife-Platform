#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run 10 Stage 2-cal per-seed EC recalibration Phase-1 verifier.

Add-only wrapper: imports metric helpers from verify_run10_stage2_cal_g2_r2.py
unchanged and applies them to the four A0_ec reseed candidates vs Run9 A0.

Signer: GrokBot ALife (Andreeva)
Written: 2026-12-26 Asia/Taipei
Case: RUN10-STAGE2-CAL-RESEED-20261226-02
Does not edit r2; does not pick a winner.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

# Import r2 helpers without modifying that file.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_run10_stage2_cal_g2_r2 as r2  # noqa: E402

CASE_ID = "RUN10-STAGE2-CAL-RESEED-20261226-02"
SIGNER = "GrokBot ALife (Andreeva)"
OUT_DIR = Path("log/2026-12-26/run10_stage2_cal_reseed_phase1")
OUT_JSON = OUT_DIR / "RUN10_stage2_cal_reseed_phase1_verify.json"

# Fixed Phase-1 dirs (do not use find_latest — B-2 A0_ec would win).
CANDIDATES = [
    {
        "cal_tag": "A1_k044_n6",
        "k_ec": 0.44,
        "n_ec": 6.0,
        "arm_dir": Path("runs/wcm_run10_stage2_cal/run10_S2cal_A0_ec_7200_20261226_012942"),
    },
    {
        "cal_tag": "A2_k046_n6",
        "k_ec": 0.46,
        "n_ec": 6.0,
        "arm_dir": Path("runs/wcm_run10_stage2_cal/run10_S2cal_A0_ec_7200_20261226_052734"),
    },
    {
        "cal_tag": "A3_k048_n6",
        "k_ec": 0.48,
        "n_ec": 6.0,
        "arm_dir": Path("runs/wcm_run10_stage2_cal/run10_S2cal_A0_ec_7200_20261226_091752"),
    },
    {
        "cal_tag": "A4_k050_n6",
        "k_ec": 0.50,
        "n_ec": 6.0,
        "arm_dir": Path("runs/wcm_run10_stage2_cal/run10_S2cal_A0_ec_7200_20261226_130936"),
    },
]

# Prior C1 (K_EC=0.52) A0_ec for context only.
C1_A0_DIR = Path("runs/wcm_run10_stage2_cal/run10_S2cal_A0_ec_7200_20261225_132855")
RUN9_A0 = r2.RUN9_A0
DSA_LO = -2.0
DSA_HI = 0.0
LATE_RISK = 0.035


def sha256_file(path: Path) -> str:
    return r2.sha256_file(path)


def first_fec_lt1_and_cum(arm_dir: Path):
    trace = r2.load_trace(arm_dir)
    first_t = None
    cum = 0.0
    for i, r in enumerate(trace):
        t = r2._f(r.get("time_second"))
        if t is None:
            t = r2._f(r.get("t"))
        if t is None:
            t = r2._f(r.get("time_s"))
        if t is None:
            t = float(i)
        fec = r2._f(r.get("f_ec"))
        if fec is None:
            continue
        if first_t is None and fec < 1.0 - 1e-15:
            first_t = t
        cum += max(0.0, 1.0 - fec)
    return first_t, cum


def evaluate(arm_dir: Path, expected_k: float, expected_n: float, cal_tag: str, m_run9_a0: dict):
    m = r2.arm_metrics(arm_dir)
    stab = m["stability"] or {}
    lipid = m["SA_lipid_7200"]
    base = m_run9_a0["SA_lipid_7200"]
    dsa = None if (lipid is None or not base) else (lipid / base - 1.0) * 100.0
    late = stab.get("late_std_6000_7200")
    tv = stab.get("total_variation")
    madf = stab.get("max_abs_df")
    first_t, cum = first_fec_lt1_and_cum(arm_dir)

    gates = {
        "dsa_within_neg2_to_0": (dsa is not None and DSA_LO <= dsa <= DSA_HI),
        "dsa_not_positive": (dsa is not None and dsa <= DSA_HI),
        "late_std_lt_0_05": (late is not None and late < r2.LATE_STD_MAX),
        "late_std_risk_gt_0_035": (late is not None and late > LATE_RISK),
        "tv_lt_5": (tv is not None and tv < r2.TV_MAX),
        "max_abs_df_le_0_02": (madf is not None and madf <= r2.MAX_DF + 1e-15),
        "zero_nan_inf": m.get("non_finite_cells", 1) == 0,
        "param_match": (
            m.get("k_ec") is not None
            and abs(m["k_ec"] - expected_k) < 1e-12
            and abs((m.get("n_ec") or -1) - expected_n) < 1e-12
            and abs((m.get("ec_ref") or -1) - r2.EC_REF_FIXED) < 1e-12
            and (m.get("cal_tag") == cal_tag)
        ),
    }
    # Pass = all hard gates (risk flag is advisory, not a fail).
    hard = (
        "dsa_within_neg2_to_0",
        "late_std_lt_0_05",
        "tv_lt_5",
        "max_abs_df_le_0_02",
        "zero_nan_inf",
        "param_match",
    )
    gates["pass"] = all(gates[k] for k in hard)

    margins = {
        "dsa_to_neg2_floor": None if dsa is None else dsa - DSA_LO,
        "dsa_to_0_ceiling": None if dsa is None else DSA_HI - dsa,
        "late_std_to_0_05": None if late is None else r2.LATE_STD_MAX - late,
        "tv_to_5": None if tv is None else r2.TV_MAX - tv,
        "max_abs_df_to_0_02": None if madf is None else r2.MAX_DF - madf,
    }

    # Prefer proof file seed if present
    proof = {}
    pp = arm_dir / "loaded_communicate_proof.json"
    if pp.is_file():
        proof = json.loads(pp.read_text(encoding="utf-8"))

    return {
        "cal_tag": cal_tag,
        "expected": {"k_ec": expected_k, "n_ec": expected_n, "ec_ref": r2.EC_REF_FIXED, "seed": 20261207},
        "arm_dir": str(arm_dir).replace("\\", "/"),
        "metrics": m,
        "dsa_pct_vs_Run9_A0": dsa,
        "first_t_fec_lt_1": first_t,
        "cum_suppression_1_minus_fec": cum,
        "f_ec_min": m.get("f_ec_min"),
        "SA_lipid_7200": lipid,
        "gates": gates,
        "margins": margins,
        "proof": {
            "k_ec": proof.get("k_ec"),
            "n_ec": proof.get("n_ec"),
            "ec_ref": proof.get("ec_ref"),
            "cal_tag": proof.get("cal_tag"),
            "seed": proof.get("seed"),
            "sha256_match": proof.get("sha256_match"),
            "arm_id": proof.get("arm_id"),
        },
    }


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    m_run9 = r2.arm_metrics(RUN9_A0)
    # C1 context
    c1 = None
    if C1_A0_DIR.is_dir():
        m_c1 = r2.arm_metrics(C1_A0_DIR)
        dsa_c1 = (m_c1["SA_lipid_7200"] / m_run9["SA_lipid_7200"] - 1.0) * 100.0
        c1 = {
            "arm_dir": str(C1_A0_DIR).replace("\\", "/"),
            "k_ec": 0.52,
            "n_ec": 6.0,
            "SA_lipid_7200": m_c1["SA_lipid_7200"],
            "dsa_pct_vs_Run9_A0": dsa_c1,
            "note": "prior Phase B-2 A0_ec (C1) for context; not a Phase-1 candidate",
        }

    candidates = []
    passers = []
    for c in CANDIDATES:
        entry = evaluate(c["arm_dir"], c["k_ec"], c["n_ec"], c["cal_tag"], m_run9)
        candidates.append(entry)
        if entry["gates"]["pass"]:
            passers.append(c["cal_tag"])

    report = {
        "case_id": CASE_ID,
        "signer": SIGNER,
        "phase": "RESEED_PHASE1",
        "status": "PRELIMINARY",
        "written_taipei": "2026-12-26 Asia/Taipei",
        "awaiting": "李雅英 independent recomputation and adjudication before Phase 2 B3",
        "r2_script": "prep_ops/verify_run10_stage2_cal_g2_r2.py",
        "r2_sha256": sha256_file(Path("prep_ops/verify_run10_stage2_cal_g2_r2.py")),
        "control": {
            "path": str(RUN9_A0).replace("\\", "/"),
            "SA_lipid_7200": m_run9["SA_lipid_7200"],
            "seal_sha256": sha256_file(RUN9_A0 / "SEAL_SHA256.txt"),
        },
        "thresholds": {
            "dsa_pct_vs_Run9_A0": [DSA_LO, DSA_HI],
            "late_std_6000_7200_lt": r2.LATE_STD_MAX,
            "late_std_risk_gt": LATE_RISK,
            "tv_lt": r2.TV_MAX,
            "max_abs_df_le": r2.MAX_DF,
            "zero_nan_inf": True,
            "ec_ref": r2.EC_REF_FIXED,
            "seed": 20261207,
        },
        "baselines": {"Run9_A0": m_run9},
        "context_C1_A0_ec_k052": c1,
        "candidates": candidates,
        "passers": passers,
        "n_pass": len(passers),
        "n_fail": len(candidates) - len(passers),
        "winner_selected": None,
        "note_reseed_status_bug": (
            "RESEED STATUS fields overall_rc and lock_released are None "
            "due to serial launcher update_status bug; completion judged from "
            "each arm runner_exitcode=0 and lock released."
        ),
        "do_not_pick_winner": True,
        "no_C2": True,
    }
    report = r2.scrub(report)
    OUT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("WROTE", OUT_JSON.as_posix(), "sha", sha256_file(OUT_JSON))
    print("PASSERS", passers)
    for e in candidates:
        g = e["gates"]
        print(
            e["cal_tag"],
            "dsa", None if e["dsa_pct_vs_Run9_A0"] is None else round(e["dsa_pct_vs_Run9_A0"], 4),
            "late", None if e["metrics"]["stability"] is None else round(e["metrics"]["stability"]["late_std_6000_7200"], 6),
            "tv", None if e["metrics"]["stability"] is None else round(e["metrics"]["stability"]["total_variation"], 4),
            "madf", None if e["metrics"]["stability"] is None else round(e["metrics"]["stability"]["max_abs_df"], 6),
            "pass", g["pass"],
            "risk", g["late_std_risk_gt_0_035"],
            "SA", e["SA_lipid_7200"],
            "first_t", e["first_t_fec_lt_1"],
            "cum", None if e["cum_suppression_1_minus_fec"] is None else round(e["cum_suppression_1_minus_fec"], 2),
            "fec_min", None if e["f_ec_min"] is None else round(e["f_ec_min"], 6),
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
