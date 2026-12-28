#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Run 10 Stage 2 Option B board runner -- r5 (B1_off control with optional fixed ATP cap override).
#
# Signer: GrokBot ALife (Andreeva)
# Written: 2026-12-28 Asia/Taipei (+0800)
# Case: RUN10-STAGE2-CAL-B3H60-B1OFF-CAP73078-20261228-01 (derived from RUN10-STAGE2-CAL-B3H60-B1OFF-20261228-01)
# Status: r5 candidate, add-only copy of run10_stage2_cal_runner_r4.py (e0159dd6...ef0f). Not deployed, not launched;
#         awaits GrokBot 李雅英 approval of the run item and the section 4.2 deploy list.
#
# r5 changes (Lex 2026-12-28 ~20:4x Asia/Taipei chose option 2: rerun B1_off(H=60s) with atp_cap locked to 73,078,
#             then proceed to Stage 3 after it finishes):
#   - Why here and not in communicate: atp_cap is computed in this runner (install_atp_cap_hold), not in
#     communicate_run10_stage2_cal.py, which contains no ATP intervention code. communicate_run10_stage2_cal.py
#     is loaded unchanged (SHA 63f14ffd...c1b6), so loaded_communicate_proof.json keeps sha256 == expected ==
#     63f14ffd...c1b6 and sha256_match True, and the r4 proof_ok check (sha256 == COMM10S2_CAL_SHA) is unchanged.
#   - New optional --atp-cap-override <positive int>, passed to children through env ALIFE_RUN10_ATP_CAP_OVERRIDE.
#     Only accepted when the selected arms are exactly [B1_off] and intervention mode is atp_cap_hold_to_adp_pi.
#   - When set, at the first window frame (t=3840) atp_cap is locked to the override value instead of
#     floor(M_atp_c_pre_at_3840 / 2). atp_cap_basis_pre still records the measured pre-clamp M_atp_c at t=3840.
#     The per-frame rule is unchanged: if M_atp_c > atp_cap the excess is moved ATP -> ADP + Pi
#     (dATP = -dADP = -dPi); if M_atp_c <= atp_cap nothing is changed (delta = 0, ATP is never added).
#   - Ledger clamp_step / apply / clamp_summary records, coupling_trace_meta.json, RUN10_ARM_LABEL.json and the
#     STATUS JSON record atp_cap_override only when the override is set.
#   - When set, the B1_off output prefix becomes run10_S2cal_B1_off_cap<value>_7200 so the directory cannot be
#     confused with the earlier B1_off (atp_cap 68,958) run.
#   - Without --atp-cap-override the behaviour and outputs are identical to r4.
#
# Original r4 header follows.
# ----
#
"""Run 10 Stage 2 Option B (EC gating calibration) board runner -- r4 (B1_off control, B-iii H=60s ATP cap hold).

Signer: GrokBot ALife (Andreeva)
Written: 2026-12-28 Asia/Taipei (+0800)
Case: RUN10-STAGE2-CAL-B3H60-B1OFF-20261228-01 (derived from RUN10-STAGE2-CAL-B3H60-20261228-01)
Status: r4 candidate, add-only copy of run10_stage2_cal_runner_r3.py (ba12714a...8e2a). Not deployed, not launched;
        awaits GrokBot 李雅英 approval of the run item, pre-registered checks and the section 4.2 deploy list.

r4 changes (GrokBot 李雅英 decision 2026-12-28 14:38 Asia/Taipei: prepare the same-condition B1_off control to
separate the pure EC coupling effect B1_ec(H=60s) - B1_off(H=60s)):
  - r3 has no arm B1_off (--arms B1_off is rejected by argparse, rc=2), so a new arm B1_off is added:
    group B, SEED_B=20261219, intervention=atp_halving (so the r3 B-iii cap hold is installed exactly as for B1_ec),
    coupling_enable=False, coupling_use_ctp=False, coupling_use_ec=False (same coupling switches as B0_off).
  - B1_off is selectable only explicitly via --arms B1_off; the default --phase B1 / --phase B2 orders are unchanged.
  - B1_off output prefix run10_S2cal_B1_off_7200 (distinct from B0_off and B1_ec).
  - B1_off takes --k-ec/--n-ec/--cal-tag like B1_ec (cal_tag is NOT forced to B2_gate0_off).
  - Gate 0 (B0_off vs Run 9-B0 byte comparison, expects 0 trace rows) stays bound to arm_id == "B0_off" only.
  - With coupling disabled, communicate.updateSA takes the original (uncoupled) branch and does not append
    coupling_trace, so B1_off writes coupling_trace_meta.json with n_trace_rows=0 and f_ec_min/max=null; the
    effective EC factor is 1.0 because no gating is applied. The runner's trace check for disabled arms
    (n_trace_rows == 0) is unchanged.
  - Ledger run10_event_ledger.jsonl for B1_off: ledger_open, 60 kind=clamp_step (3840..3899), one kind=apply at
    3840, one kind=clamp_summary; coupling_trace_meta.json gains the B-iii fields (clamp installed).
  - communicate_run10_stage2_cal.py is NOT modified.

Original r3 header follows.
----
Run 10 Stage 2 Option B (EC gating calibration) board runner -- r3 (B-iii H=60s ATP cap hold).

Signer: GrokBot ALife (Andreeva)
Written: 2026-12-28 Asia/Taipei (+0800)
Case: RUN10-STAGE2-CAL-B3H60-20261228-01 (derived from RUN10-STAGE2-CAL-20261224-01)
Status: r3 candidate, add-only copy of run10_stage2_cal_runner_r2.py (c9cd496f...82a7). Not deployed, not launched;
        awaits GrokBot 李雅英 confirmation of run items, pre-registered gates and the section 4.2 deploy list.

r3 changes (B-iii, Lex decision 2026-12-28 08:42 Asia/Taipei "準備好就跑，不要浪費時間" after choosing option B at 07:4x):
  - New --intervention-mode (default atp_cap_hold_to_adp_pi; atp_half_to_adp_pi keeps the r2 single-frame halving)
    and --intervention-duration-s (default 60). Passed to the child processes through env
    ALIFE_RUN10_INTERVENTION_MODE / ALIFE_RUN10_INTERVENTION_DURATION_S (children are re-exec'd without parent CLI).
  - atp_cap_hold_to_adp_pi: for frames 3840 .. 3840+H-1 the ATP count is capped at
    atp_cap = floor(M_atp_c_pre_at_3840 / 2); any excess delta is moved ATP -> ADP + Pi (adenylate pool and
    ATP+Pi conserved, original value types kept). Applied by wrapping communicate.updateSA as the OUTERMOST
    wrapper (installed after _install_coupling), i.e. after updateODEcounts and before the coupling samples EC.
    The r2 single-frame halving in updateODEtoCME is NOT installed in this mode (no double halving).
  - Ledger run10_event_ledger.jsonl: one kind=clamp_step per window frame, one kind=apply record at frame 3840
    (same fields as r2 so verify r5 atp_ledger_B1 keeps working), one kind=clamp_summary at exit.
  - coupling_trace_meta.json gains B-iii metadata (intervention_mode, duration, sampling order, atp_cap, ledger flags).
  - A0_ec / B3_ec_ctp / B0_off never install any ATP intervention (unchanged).
  - communicate_run10_stage2_cal.py is NOT modified.

Original r2 header follows.
----
Run 10 Stage 2 Option B (EC gating calibration) board runner.

Signer: GrokBot ALife (Andreeva)
Written: 2026-12-24 Asia/Taipei (+0800)
Case: RUN10-STAGE2-CAL-20261224-01
Status: r2 candidate fix, add-only copy of run10_stage2_cal_runner.py (265dd0f1...7a09). Not deployed, not launched; awaits GrokBot 李雅英 approval.

Derived add-only from prep_ops/run10_stage2_runner.py
(SHA-256 95df286f5ded5148f321eeb149829f98cd90ac2f78940e4e9e2b68ea060a74da).
Original Stage 2 runner / communicate / runs/wcm_run10_stage2/ are NEVER modified.

Key Option B additions:
  - Loads third_party/wcm/full/prep_run10_stage2/communicate_run10_stage2_cal.py as module "communicate".
  - Output directory: runs/wcm_run10_stage2_cal/
  - Phase B-1 (--phase B1): three B0_ec screening arms C1/C2/C3 with (K_EC,n)=(0.52,6)/(0.50,6)/(0.55,6), EC_ref=0.75.
  - Phase B-2 (--phase B2 --k-ec --n-ec [--cal-tag]): B0_off + B1_ec + A0_ec + B3_ec_ctp with winning params
    (A1_ec defined for optional --arms A1_ec). ATP t=3840 x0.5 contract unchanged.
  - Records effective (k_ec, n_ec, ec_ref, cal_tag) in loaded_communicate_proof.json and STATUS JSON.
  - Preserves hookSolver_CMEODE.MyOwnSolver ATP fix and deferred WCM_CMEODE_Hook import (no module-level sim).
  - SEAL_SHA256.txt + HEAVY_JOB.lock acquire/release unchanged from Stage 2 runner.
Python 3.7 compatible; standard library only.
"""
from __future__ import print_function

import argparse
import csv
import datetime
import glob
import hashlib
import importlib.util
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path


def _alife_load_dotenv():
    """Load KEY=VALUE lines from repo-root .env (local, untracked) without overriding existing env."""
    env_file = Path(__file__).resolve().parent.parent / ".env"
    try:
        lines = env_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


_alife_load_dotenv()

CASE_ID = "RUN10-STAGE2-CAL-20261224-01"
SIGNER = "GrokBot ALife (Andreeva)"
WRITTEN_TAIPEI = "2026-12-28 Asia/Taipei"
R3_CASE_ID = "RUN10-STAGE2-CAL-B3H60-20261228-01"
R3_BASE_RUNNER_SHA256 = "c9cd496f7aad6ab2bcbf92754d36493268d9a37cf2ea44b6e15d9f3286dd82a7"
R4_CASE_ID = "RUN10-STAGE2-CAL-B3H60-B1OFF-20261228-01"
R4_BASE_RUNNER_SHA256 = "ba12714a5e652ea37992e529c1f9e7e755ff192aaf02556ae282231c6b828e2a"

INTERVENTION_MODE_HOLD = "atp_cap_hold_to_adp_pi"
INTERVENTION_MODE_HALF = "atp_half_to_adp_pi"
INTERVENTION_MODES = (INTERVENTION_MODE_HOLD, INTERVENTION_MODE_HALF)
INTERVENTION_MODE_DEFAULT = INTERVENTION_MODE_HOLD
INTERVENTION_DURATION_DEFAULT = 60
ENV_INTERVENTION_MODE = "ALIFE_RUN10_INTERVENTION_MODE"
ENV_INTERVENTION_DURATION = "ALIFE_RUN10_INTERVENTION_DURATION_S"
ENV_ATP_CAP_OVERRIDE = "ALIFE_RUN10_ATP_CAP_OVERRIDE"  # r5: optional fixed atp_cap (positive int)
R5_CASE_ID = "RUN10-STAGE2-CAL-B3H60-B1OFF-CAP73078-20261228-01"
R5_BASE_RUNNER_SHA256 = "e0159dd6504fc12f09263b4dd81593d5fabc2d969d7203af37a18564aed8ef0f"
CLAMP_ORDER = "after_updateODEcounts_before_updateSA"

BOARD_ROOT_DEFAULT = str(Path(os.environ.get("ALIFE_BOARD_ROOT") or Path(__file__).resolve().parent.parent))
PATH_STRIP_MARKERS = ("lm25/bin", "wcm_run3_clean/envs/")

SIM_TIME = "7200"
RSS_LIMIT_MIB = "2560.0"
MIN_MEM_AVAILABLE_MIB = 3072
COMM8C_SHA = "59abfe4a38ce4869c1f034b5e3ba122dff10a801bf5955a3493241e175532126"
COMM10S1_SHA = "aefd1a4f71397b07b0a368fbe7779da4ade9edc8d46aeabc5ea6c26cec5dbfe3"
COMM10S2_SHA = "f5844e482d3a9ecdc7cbb4f012e58c04da0c4c320679e73c0f5d8c1a375a2e0b"
COMM10S2_CAL_SHA = "63f14ffd39bd00ec0766215d538ea00370024ad5b660e5a945555728c3b3c1b6"
EC_REF_FIXED = 0.75

SEED_A = 20261207
SEED_B = 20261219
ATP_EVENT_T = 3840
CTPS2_SCALE = 0.615
CTPS2_SHEET = "Nucleotide"
CTPS2_REACTION = "CTPS2"
CTPS2_PARAMS_FILE = "kinetic_params.xlsx"

EXPECTED_INPUT_DATA_FILES = (
    "Syn3A_updated.xml",
    "complex_formation.xlsx",
    "initial_concentrations.xlsx",
    "kinetic_params.xlsx",
    "oneParamMulder-local_min.json",
    "syn3A.gb",
)

ARMS = {
    # Phase B-1 screening (3x B0_ec with different K_EC; n=6, EC_ref=0.75)
    "C1_B0_ec": {
        "prefix": "run10_S2cal_C1_B0_ec_7200",
        "label": "Run 10-S2-CAL C1_B0_ec (K_EC=0.52, n=6, EC_ref=0.75, EC-only)",
        "group": "B", "seed": SEED_B, "intervention": "none",
        "enable": True, "use_ctp": False, "use_ec": True,
        "k_ec": 0.52, "n_ec": 6.0, "ec_ref": EC_REF_FIXED, "cal_tag": "C1_k052_n6",
        "paired": "Run 10-S2 B0_off / Run 9-B0 (screening)",
    },
    "C2_B0_ec": {
        "prefix": "run10_S2cal_C2_B0_ec_7200",
        "label": "Run 10-S2-CAL C2_B0_ec (K_EC=0.50, n=6, EC_ref=0.75, EC-only)",
        "group": "B", "seed": SEED_B, "intervention": "none",
        "enable": True, "use_ctp": False, "use_ec": True,
        "k_ec": 0.50, "n_ec": 6.0, "ec_ref": EC_REF_FIXED, "cal_tag": "C2_k050_n6",
        "paired": "Run 10-S2 B0_off / Run 9-B0 (screening)",
    },
    "C3_B0_ec": {
        "prefix": "run10_S2cal_C3_B0_ec_7200",
        "label": "Run 10-S2-CAL C3_B0_ec (K_EC=0.55, n=6, EC_ref=0.75, EC-only)",
        "group": "B", "seed": SEED_B, "intervention": "none",
        "enable": True, "use_ctp": False, "use_ec": True,
        "k_ec": 0.55, "n_ec": 6.0, "ec_ref": EC_REF_FIXED, "cal_tag": "C3_k055_n6",
        "paired": "Run 10-S2 B0_off / Run 9-B0 (screening)",
    },
    # Phase B-2 verification (params filled at runtime from --k-ec/--n-ec/--cal-tag)
    "B0_off": {
        "prefix": "run10_S2cal_B0_off_7200",
        "label": "Run 10-S2-CAL B0_off (coupling disabled, Gate 0)",
        "group": "B", "seed": SEED_B, "intervention": "none",
        "enable": False, "use_ctp": False, "use_ec": False,
        "k_ec": None, "n_ec": None, "ec_ref": EC_REF_FIXED, "cal_tag": "B2_gate0_off",
        "paired": "Run 9-B0 (disabled zero-regression reference)",
    },
    "B1_ec": {
        "prefix": "run10_S2cal_B1_ec_7200",
        "label": "Run 10-S2-CAL B1_ec (t=3840 s ATP halving, EC-only, winning K_EC/n)",
        "group": "B", "seed": SEED_B, "intervention": "atp_halving",
        "enable": True, "use_ctp": False, "use_ec": True,
        "k_ec": None, "n_ec": None, "ec_ref": EC_REF_FIXED, "cal_tag": None,
        "paired": "Run 10-S2-CAL B0_ec / Run 9-B1",
    },
    "A0_ec": {
        "prefix": "run10_S2cal_A0_ec_7200",
        "label": "Run 10-S2-CAL A0_ec (seed 20261207, EC-only, winning K_EC/n)",
        "group": "A", "seed": SEED_A, "intervention": "none",
        "enable": True, "use_ctp": False, "use_ec": True,
        "k_ec": None, "n_ec": None, "ec_ref": EC_REF_FIXED, "cal_tag": None,
        "paired": "Run 9-A0",
    },
    # r4: B1_off control = B1_ec intervention (B-iii cap hold) with coupling disabled (B0_off switches).
    "B1_off": {
        "prefix": "run10_S2cal_B1_off_7200",
        "label": "Run 10-S2-CAL B1_off (B-iii ATP cap hold, coupling disabled; control for B1_ec)",
        "group": "B", "seed": SEED_B, "intervention": "atp_halving",
        "enable": False, "use_ctp": False, "use_ec": False,
        "k_ec": None, "n_ec": None, "ec_ref": EC_REF_FIXED, "cal_tag": None,
        "paired": "Run 10-S2-CAL B1_ec (same H) / Run 10-S2-CAL B0_off",
    },
    "A1_ec": {
        "prefix": "run10_S2cal_A1_ec_7200",
        "label": "Run 10-S2-CAL A1_ec (t=3840 s ATP halving, EC-only, winning K_EC/n; optional)",
        "group": "A", "seed": SEED_A, "intervention": "atp_halving",
        "enable": True, "use_ctp": False, "use_ec": True,
        "k_ec": None, "n_ec": None, "ec_ref": EC_REF_FIXED, "cal_tag": None,
        "paired": "Run 10-S2-CAL A0_ec / Run 9-A1",
    },
    "B3_ec_ctp": {
        "prefix": "run10_S2cal_B3_ec_ctp_7200",
        "label": "Run 10-S2-CAL B3_ec_ctp (CTPS2 x0.615 + EC+CTP, winning K_EC/n)",
        "group": "B", "seed": SEED_B, "intervention": "ctps2_kcat",
        "enable": True, "use_ctp": True, "use_ec": True,
        "k_ec": None, "n_ec": None, "ec_ref": EC_REF_FIXED, "cal_tag": None,
        "paired": "Run 10-S1 B3_on & Run 9-B3",
    },
}
ORDER_B1 = ["C1_B0_ec", "C2_B0_ec", "C3_B0_ec"]
ORDER_B2 = ["B0_off", "B1_ec", "A0_ec", "B3_ec_ctp"]
ORDER_ALL = ORDER_B1 + ORDER_B2 + ["A1_ec", "B1_off"]  # r4: B1_off explicit --arms only
ORDER = ORDER_ALL  # argparse choices; phase selects default subset

REF_B0_GLOB = "runs/wcm_run9_suite/run9_B0_control_7200_*"
GATE0_FILES = ("counts_1.csv", "SA_1.csv", "Flux_1.csv")

TAIPEI_TZ = datetime.timezone(datetime.timedelta(hours=8))


def _early_root(argv):
    for i, a in enumerate(argv):
        if a == "--root" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--root="):
            return a.split("=", 1)[1]
    return os.environ.get("RUN10_S2_ROOT") or os.environ.get("ALIFE_BOARD_ROOT") or BOARD_ROOT_DEFAULT


ROOT = Path(_early_root(sys.argv[1:]))
os.environ["RUN10_S2_ROOT"] = str(ROOT)
LM25_PYTHON = ROOT / "third_party/wcm_run3_clean/envs/lm25/bin/python"
HARNESS_DIR = ROOT / "third_party/wcm_run3_clean/harness"
PROGRAMS_DIR = ROOT / "third_party/wcm_run3_clean/src/SummerSchool_2026/CMEODE_WCM/programs"

CORE_FILES = {
    "WCM_CMEODE_Hook.py": (
        PROGRAMS_DIR / "WCM_CMEODE_Hook.py",
        "38ef05e29aa93c9e7e90f362c538b08c7e6f57a16ac660c29c5c800af3ec8392",
    ),
    "run_cmeode_seeded.py": (
        HARNESS_DIR / "run_cmeode_seeded.py",
        "3a172b122c3b1cc3a2cf897c2c82f8658736f82b40596c05eea305ef842f46b0",
    ),
    "communicate.py": (
        PROGRAMS_DIR / "communicate.py",
        "8f76da007970f52f6353a5dcb0ebfa1a13fe0a422ee2c873b161d3597d684149",
    ),
    "communicate_run8C.py": (
        ROOT / "third_party/wcm/full/prep_run8C/communicate_run8C.py",
        COMM8C_SHA,
    ),
    "communicate_run10_stage1.py": (
        ROOT / "third_party/wcm/full/prep_run10_stage1/communicate_run10_stage1.py",
        COMM10S1_SHA,
    ),
    "communicate_run10_stage2.py": (
        ROOT / "third_party/wcm/full/prep_run10_stage2/communicate_run10_stage2.py",
        COMM10S2_SHA,
    ),
    "communicate_run10_stage2_cal.py": (
        ROOT / "third_party/wcm/full/prep_run10_stage2/communicate_run10_stage2_cal.py",
        COMM10S2_CAL_SHA,
    ),
}

LOCK_PATH = ROOT / "runs/HEAVY_JOB.lock"
OUT_BASE = ROOT / "runs/wcm_run10_stage2_cal"

TRACE_FIELDS = (
    "call_index", "time_second",
    "f_ec", "f_ec_target",
    "f_ctp", "f_ctp_target",
    "f_total",
    "ec_raw", "ec_ma60",
    "ctp_mM", "ctp_mM_ma60",
    "sa_lipid_raw", "delta_sa_raw", "sa_lipid_float",
    "k_ec", "n_ec", "ec_ref", "cal_tag",
)

IN_HOOK_ORDER = "after_117_before_120"
ENDPOINT_ORDER = "endpoint_after_301_before_flush"


def now_taipei_iso():
    return datetime.datetime.now(TAIPEI_TZ).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def now_taipei_compact():
    return datetime.datetime.now(TAIPEI_TZ).strftime("%Y%m%d_%H%M%S")


def sha256_file(path):
    h = hashlib.sha256()
    with open(str(path), "rb") as fh:
        while True:
            chunk = fh.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def write_json_excl(path, obj):
    text = json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    with open(str(path), "x", encoding="utf-8") as fh:
        fh.write(text)


def write_json_replace(path, obj):
    text = json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, str(path))


def append_jsonl(path, obj):
    with open(str(path), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")


def mem_available_mib():
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return round(int(line.split()[1]) / 1024.0, 2)
    except OSError:
        return None
    return None


def sanitize_path(path_value):
    parts = [p for p in (path_value or "").split(os.pathsep) if p]
    kept, removed = [], []
    for p in parts:
        norm = p.replace("\\", "/")
        (removed if any(m in norm for m in PATH_STRIP_MARKERS) else kept).append(p)
    return os.pathsep.join(kept), removed


def path_has_lm25(path_value):
    return any(any(m in p.replace("\\", "/") for m in PATH_STRIP_MARKERS)
               for p in (path_value or "").split(os.pathsep) if p)


def apply_sanitized_path(where):
    original = os.environ.get("RUN10_S2_ORIGINAL_PATH") or os.environ.get("PATH", "")
    sanitized, removed = sanitize_path(original)
    os.environ["PATH"] = sanitized
    return {
        "where": where, "original_path": original, "sanitized_path": sanitized,
        "removed_components": removed, "lm25_bin_in_path": path_has_lm25(sanitized),
        "which_gcc": shutil.which("gcc"), "which_gxx": shutil.which("g++"),
        "which_cython": shutil.which("cython"),
    }


def pyxbld_evidence(arm_dir):
    pyxbld = Path(arm_dir) / "_cwd/.pyxbld"
    so_files = []
    if pyxbld.is_dir():
        for r, _, fs in os.walk(str(pyxbld)):
            for fn in sorted(fs):
                if fn.endswith(".so"):
                    p = Path(r) / fn
                    so_files.append({"rel": p.relative_to(arm_dir).as_posix(), "sha256": sha256_file(p)})
    return {
        "pyxbld_dir_exists": pyxbld.is_dir(),
        "pyxbld_so_count": len(so_files),
        "pyxbld_so_files": so_files,
        "route": "pyximport_compiled" if so_files else "unknown_or_fallback",
    }


# ---------------------------------------------------------------------------
# Quantitative stability metrics for coupling_trace_meta.json
# ---------------------------------------------------------------------------

def compute_stability_metrics(series):
    if not series:
        return None
    if len(series) < 2:
        return {"max_abs_df": 0.0, "sign_flips_gt_1e3": 0, "total_variation": 0.0, "late_std_6000_7200": 0.0}
    dfs = [series[i] - series[i - 1] for i in range(1, len(series))]
    max_abs_df = max(abs(d) for d in dfs)
    tv = sum(abs(d) for d in dfs)
    flips = 0
    last_sign = 0
    for d in dfs:
        if abs(d) > 1e-3:
            s = 1 if d > 0 else -1
            if last_sign != 0 and s != last_sign:
                flips += 1
            last_sign = s
    late = series[5999:] if len(series) >= 6000 else series
    mean_late = sum(late) / len(late)
    var_late = sum((x - mean_late) ** 2 for x in late) / len(late)
    return {
        "max_abs_df": round(max_abs_df, 8),
        "sign_flips_gt_1e3": flips,
        "total_variation": round(tv, 6),
        "late_std_6000_7200": round(math.sqrt(var_late), 6),
    }


# ---------------------------------------------------------------------------
# Interventions (verbatim from verified run9_suite_runner.py / run10_stage1_runner.py)
# ---------------------------------------------------------------------------

def _same_type(orig, value):
    try:
        return type(orig)(value)
    except (TypeError, ValueError):
        return value


def _num(v):
    return int(v) if float(v).is_integer() else float(v)


class AtpHalfToAdpPi(object):
    """Run 7/9 atp_half_to_adp_pi: ATP -> floor(ATP/2); removed added to ADP and Pi."""
    name = "atp_half_to_adp_pi"
    ATP, ADP, PI = "M_atp_c", "M_adp_c", "M_pi_c"

    def snapshot(self, props):
        c = props["counts"]
        return dict((m, _num(c[m][-1])) for m in (self.ATP, self.ADP, self.PI))

    def apply(self, props):
        counts = props["counts"]
        atp0 = counts[self.ATP][-1]
        atp = int(atp0) if float(atp0) >= 0 else 0
        keep = atp // 2 if atp > 0 else int(atp0)
        removed = atp - keep if atp > 0 else 0
        if removed:
            adp0, pi0 = counts[self.ADP][-1], counts[self.PI][-1]
            counts[self.ATP][-1] = _same_type(atp0, keep)
            counts[self.ADP][-1] = _same_type(adp0, adp0 + removed)
            counts[self.PI][-1] = _same_type(pi0, pi0 + removed)
        return {"removed": removed, "atp_kept": keep}


def install_atp_event(solver_cls, communicate_mod, hook_cmeode_mod, ledger_path, t_event=ATP_EVENT_T):
    effect = AtpHalfToAdpPi()
    state = {"time": None, "in_hook": False, "done": False, "applied": 0}
    orig_hook = solver_cls.hookSimulation
    orig_o2c = communicate_mod.updateODEtoCME
    orig_hcm = hook_cmeode_mod.hook_CMEODE

    def fire(props, order):
        if state["done"] or state["time"] is None:
            return
        if abs(float(t_event) - state["time"]) < 0.5:
            pre = effect.snapshot(props)
            res = effect.apply(props)
            post = effect.snapshot(props)
            append_jsonl(ledger_path, dict(
                kind="apply", case_id=CASE_ID, effect_name=effect.name,
                event_id="run10_s2_atp_half_t%d" % int(t_event),
                hook_time_s=state["time"],
                frame_time_s=float(props["time_second"][-1]),
                order_in_hook=order, pre=pre, post=post, result=res,
                state_changed=(pre != post), written_at=now_taipei_iso(),
            ))
            state["done"] = True
            state["applied"] += 1

    def hookSimulation(self, t):
        state["time"] = float(t)
        state["in_hook"] = True
        try:
            return orig_hook(self, t)
        finally:
            state["in_hook"] = False

    def updateODEtoCME(sim, CMECounts, sim_properties):
        fire(sim_properties, IN_HOOK_ORDER)
        return orig_o2c(sim, CMECounts, sim_properties)

    def hook_CMEODE(sim_properties, genome3A):
        out = orig_hcm(sim_properties, genome3A)
        if not state["in_hook"]:
            state["time"] = float(sim_properties["time_second"][-1])
            fire(sim_properties, ENDPOINT_ORDER)
        return out

    solver_cls.hookSimulation = hookSimulation
    communicate_mod.updateODEtoCME = updateODEtoCME
    hook_cmeode_mod.hook_CMEODE = hook_CMEODE
    return state


# ---------------------------------------------------------------------------
# r3: B-iii sustained, conservation-preserving ATP cap hold (H seconds from t=3840)
# ---------------------------------------------------------------------------

def _intervention_settings():
    """Return (mode, duration_s) from env (set by parent CLI); validate."""
    mode = os.environ.get(ENV_INTERVENTION_MODE) or INTERVENTION_MODE_DEFAULT
    if mode not in INTERVENTION_MODES:
        raise ValueError("unknown intervention mode %r (allowed: %s)" % (mode, ", ".join(INTERVENTION_MODES)))
    raw = os.environ.get(ENV_INTERVENTION_DURATION) or str(INTERVENTION_DURATION_DEFAULT)
    dur = int(raw)
    if dur < 1 or float(raw) != float(dur):
        raise ValueError("intervention duration must be a positive integer number of seconds: %r" % raw)
    return mode, dur


def _atp_cap_override():
    """r5: return the fixed atp_cap override (positive int) from env, or None when unset."""
    raw = os.environ.get(ENV_ATP_CAP_OVERRIDE)
    if raw is None or str(raw).strip() == "":
        return None
    txt = str(raw).strip()
    if not txt.isdigit() or int(txt) <= 0:
        raise ValueError("atp cap override must be a positive integer: %r" % raw)
    return int(txt)


def _frame_of_updateSA(sim_properties):
    """Frame index that the counts written by updateODEcounts belong to.

    hook_CMEODE order: ... -> updateODEcounts -> updateSA -> time_second.append(time_second[-1] + hookInterval).
    So at updateSA entry, time_second[-1] is the frame BEFORE this hook's ODE step and the counts[-1]
    correspond to frame time_second[-1] + hookInterval (the column labelled t in counts_1.csv)."""
    t_prev = float(sim_properties["time_second"][-1])
    hi = float(sim_properties.get("hookInterval", 1.0))
    return int(round(t_prev + hi)), t_prev, hi


CLAMP_STATE = {"installed": False}


def install_atp_cap_hold(communicate_mod, ledger_path, arm_id, duration_s, t_start=ATP_EVENT_T):
    """Wrap communicate_mod.updateSA (outermost) with a conservation-preserving ATP cap for H frames.

    Must be called AFTER _install_coupling so this wrapper runs first on entry to updateSA and the
    coupling wrapper (and the original updateSA that computes EC) sees the capped ATP."""
    import atexit
    inner_updateSA = communicate_mod.updateSA
    t_start = int(t_start)
    t_end_excl = t_start + int(duration_s)
    st = {
        "installed": True, "arm_id": arm_id, "intervention_mode": INTERVENTION_MODE_HOLD,
        "H": int(duration_s), "start_frame": t_start, "end_frame": t_end_excl - 1,
        "atp_cap": None, "atp_cap_basis_pre": None, "frames_done": [], "steps": [],
        "summary_written": False, "inner_is_coupling_wrapper": getattr(inner_updateSA, "__name__", "") == "updateSA",
        "wrapper_order": [],
    }
    global CLAMP_STATE
    CLAMP_STATE = dict(st)  # rebind so each installed hold keeps its own state dict
    st = CLAMP_STATE

    def snapshot(counts):
        out = {}
        for m in ("M_atp_c", "M_adp_c", "M_pi_c", "M_amp_c"):
            if m in counts:
                out[m] = _num(counts[m][-1])
        return out

    def adenylate(snap):
        return snap.get("M_atp_c", 0) + snap.get("M_adp_c", 0) + snap.get("M_amp_c", 0)

    def clamp_frame(sim_properties, frame_t):
        counts = sim_properties["counts"]
        pre = snapshot(counts)
        if st["atp_cap"] is None:
            atp0 = counts["M_atp_c"][-1]
            atp_int = int(atp0) if float(atp0) >= 0 else 0
            st["atp_cap_basis_pre"] = _num(atp0)
            _ov = _atp_cap_override()  # r5
            if _ov is None:
                st["atp_cap"] = atp_int // 2 if atp_int > 0 else int(atp0)
            else:
                st["atp_cap"] = int(_ov)
                st["atp_cap_override"] = int(_ov)
        cap = st["atp_cap"]
        atp_now = counts["M_atp_c"][-1]
        delta = 0
        if float(atp_now) > float(cap):
            delta = atp_now - cap
            if float(delta).is_integer():
                delta = int(delta)
            adp0, pi0 = counts["M_adp_c"][-1], counts["M_pi_c"][-1]
            counts["M_atp_c"][-1] = _same_type(atp_now, cap)
            counts["M_adp_c"][-1] = _same_type(adp0, adp0 + delta)
            counts["M_pi_c"][-1] = _same_type(pi0, pi0 + delta)
        post = snapshot(counts)
        ad_pre, ad_post = adenylate(pre), adenylate(post)
        rec = {
            "kind": "clamp_step", "case_id": CASE_ID, "r3_case_id": R3_CASE_ID, "arm_id": arm_id,
            "effect_name": INTERVENTION_MODE_HOLD, "intervention_mode": INTERVENTION_MODE_HOLD,
            "frame_time_s": float(frame_t), "order_in_hook": CLAMP_ORDER,
            "atp_cap": cap, "delta": _num(delta), "pre": pre, "post": post,
            "adenylate_sum_pre": _num(ad_pre), "adenylate_sum_post": _num(ad_post),
            "adenylate_conserved": bool(ad_pre == ad_post),
            "adp_gain_eq_delta": bool(post["M_adp_c"] - pre["M_adp_c"] == delta),
            "pi_gain_eq_delta": bool(post["M_pi_c"] - pre["M_pi_c"] == delta),
            "atp_drop_eq_delta": bool(pre["M_atp_c"] - post["M_atp_c"] == delta),
            "atp_plus_pi_conserved": bool(pre["M_atp_c"] + pre["M_pi_c"] == post["M_atp_c"] + post["M_pi_c"]),
            "state_changed": bool(pre != post),
            "written_at": now_taipei_iso(),
        }
        if st.get("atp_cap_override") is not None:  # r5
            rec["atp_cap_override"] = st["atp_cap_override"]
            rec["atp_cap_basis_pre"] = st["atp_cap_basis_pre"]
        append_jsonl(ledger_path, rec)
        st["steps"].append(rec)
        if frame_t == t_start:
            # r5 compatibility: verify_run10_stage2_cal_g2_r5.atp_ledger_ok requires a kind=="apply" record
            # with frame_time_s == 3840.0 and state_changed is True; _ledger_apply_at reads pre/post.
            _apply_rec = dict(
                kind="apply", case_id=CASE_ID, r3_case_id=R3_CASE_ID, effect_name=INTERVENTION_MODE_HOLD,
                intervention_mode=INTERVENTION_MODE_HOLD, intervention_duration_s=int(duration_s),
                event_id="run10_s2_atp_cap_hold_t%d_H%d" % (t_start, int(duration_s)),
                hook_time_s=float(frame_t), frame_time_s=float(frame_t),
                order_in_hook=CLAMP_ORDER, pre=pre, post=post,
                result={"removed": _num(delta), "atp_kept": _num(post["M_atp_c"]), "atp_cap": cap},
                atp_cap=cap, state_changed=(pre != post), written_at=now_taipei_iso(),
                note="first frame of the H-second cap hold; per-frame detail in kind=clamp_step records",
            )
            if st.get("atp_cap_override") is not None:  # r5
                _apply_rec["atp_cap_override"] = st["atp_cap_override"]
                _apply_rec["atp_cap_basis_pre"] = st["atp_cap_basis_pre"]
            append_jsonl(ledger_path, _apply_rec)

    def write_summary(trigger):
        if st["summary_written"]:
            return
        st["summary_written"] = True
        steps = st["steps"]
        frames = [int(r["frame_time_s"]) for r in steps]
        expected = list(range(t_start, t_end_excl))
        drifts = [abs(r["adenylate_sum_post"] - r["adenylate_sum_pre"]) for r in steps]
        summ = {
            "kind": "clamp_summary", "case_id": CASE_ID, "r3_case_id": R3_CASE_ID, "arm_id": arm_id,
            "intervention_mode": INTERVENTION_MODE_HOLD, "H": int(duration_s),
            "start_frame": t_start, "end_frame": t_end_excl - 1,
            "n_frames_in_window": int(duration_s), "n_frames_recorded": len(steps),
            "n_frames_clamped": sum(1 for r in steps if r["delta"] > 0),
            "window_frames_complete": frames == expected,
            "frames_outside_window_clamped": 0,
            "cum_delta": _num(sum(r["delta"] for r in steps)),
            "atp_cap": st["atp_cap"], "atp_cap_basis_pre": st["atp_cap_basis_pre"],
            "all_steps_adenylate_conserved": bool(steps) and all(r["adenylate_conserved"] for r in steps),
            "all_steps_pi_ledger_conserved": bool(steps) and all(r["atp_plus_pi_conserved"] for r in steps),
            "all_steps_stoichiometry_ok": bool(steps) and all(
                r["adp_gain_eq_delta"] and r["pi_gain_eq_delta"] and r["atp_drop_eq_delta"] for r in steps),
            "max_abs_adenylate_drift": _num(max(drifts)) if drifts else None,
            "trigger": trigger, "written_at": now_taipei_iso(),
        }
        if st.get("atp_cap_override") is not None:  # r5
            summ["atp_cap_override"] = st["atp_cap_override"]
            summ["atp_cap_rule"] = "fixed override (r5); basis_pre recorded as measured, not used for the cap"
        summ["ledger_conservation_all_ok"] = bool(
            summ["window_frames_complete"] and len(steps) == int(duration_s)
            and summ["all_steps_adenylate_conserved"] and summ["all_steps_pi_ledger_conserved"]
            and summ["all_steps_stoichiometry_ok"] and summ["max_abs_adenylate_drift"] == 0)
        st["summary"] = summ
        append_jsonl(ledger_path, summ)

    def updateSA(sim_properties):
        frame_t, _t_prev, _hi = _frame_of_updateSA(sim_properties)
        if t_start <= frame_t < t_end_excl and frame_t not in st["frames_done"]:
            st["frames_done"].append(frame_t)
            clamp_frame(sim_properties, frame_t)
        elif frame_t >= t_end_excl and st["steps"] and not st["summary_written"]:
            write_summary("first_updateSA_after_window")
        return inner_updateSA(sim_properties)

    updateSA._r3_atp_cap_hold = True
    communicate_mod.updateSA = updateSA
    atexit.register(write_summary, "atexit")
    return st


def clamp_meta_fields():
    """B-iii metadata for coupling_trace_meta.json (B1 arm with cap hold installed)."""
    st = CLAMP_STATE
    if not st.get("installed"):
        return {}
    summ = st.get("summary")
    steps = st.get("steps") or []
    if summ is None:
        drifts = [abs(r["adenylate_sum_post"] - r["adenylate_sum_pre"]) for r in steps]
        complete = [int(r["frame_time_s"]) for r in steps] == list(range(st["start_frame"], st["end_frame"] + 1))
        ok = bool(steps) and complete and all(
            r["adenylate_conserved"] and r["atp_plus_pi_conserved"] and r["adp_gain_eq_delta"]
            and r["pi_gain_eq_delta"] and r["atp_drop_eq_delta"] for r in steps) and max(drifts) == 0
    else:
        ok = summ["ledger_conservation_all_ok"]
    out = {
        "r3_case_id": R3_CASE_ID,
        "intervention_mode": st["intervention_mode"],
        "intervention_start_t": st["start_frame"],
        "intervention_duration_s": st["H"],
        "intervention_end_t": st["end_frame"],
        "sampling_order": "intervention_before_updateSA",
        "ma_window_s": 60,
        "atp_cap": st["atp_cap"],
        "atp_cap_basis_pre": st["atp_cap_basis_pre"],
        "n_clamp_steps_recorded": len(steps),
        "n_frames_clamped": sum(1 for r in steps if r["delta"] > 0),
        "ledger_conservation_all_ok": ok,
        "single_frame_halving_in_updateODEtoCME_installed": False,
    }
    if st.get("atp_cap_override") is not None:  # r5
        out["atp_cap_override"] = st["atp_cap_override"]
        out["atp_cap_rule"] = "fixed override (r5); basis_pre recorded as measured, not used for the cap"
    return out


# ----------------------------------------------------------------------
# CTPS2 catalytic rate constants (Substrate/Product rows) x0.615 in-memory shim
# Copied verbatim from verified prep_ops/run10_stage1_runner.py (3bc48c63...f69e11)
# (B1 fix, 2026-12-21 Asia/Taipei, GrokBot ALife (Andreeva)): scales BOTH CTPS2 Value cells
# (Substrate Catalytic Rate Constant row 266, Product Catalytic Rate Constant row 267) and
# raises unless exactly those two cells changed.
# ----------------------------------------------------------------------

def _scaled(orig, scale):
    prod = float(orig) * float(scale)
    return repr(prod) if isinstance(orig, str) else prod


def scale_nucleotide_frame(df, scale=CTPS2_SCALE):
    for col in ("Reaction Name", "Parameter Type", "Value"):
        if col not in df.columns:
            raise ValueError("Nucleotide sheet lacks column %s" % col)
    new = df.copy(deep=True)
    pre, post, rows = {}, {}, {}
    for ptype in ("Substrate Catalytic Rate Constant", "Product Catalytic Rate Constant"):
        mask = (new["Reaction Name"] == CTPS2_REACTION) & (new["Parameter Type"] == ptype)
        idx = list(new.index[mask])
        if len(idx) != 1:
            raise ValueError("expected exactly one %s '%s' row, found %d" % (CTPS2_REACTION, ptype, len(idx)))
        i = idx[0]
        orig = df.at[i, "Value"]
        new.at[i, "Value"] = _scaled(orig, scale)
        pre[ptype], post[ptype], rows[ptype] = orig, new.at[i, "Value"], int(i)
    changed = []
    for col in df.columns:
        a, b = df[col].tolist(), new[col].tolist()
        for r, (x, y) in enumerate(zip(a, b)):
            same = (x == y) or (x != x and y != y)
            if not same:
                changed.append((int(df.index[r]), str(col)))
    expected = sorted((rows[p], "Value") for p in ("Substrate Catalytic Rate Constant", "Product Catalytic Rate Constant"))
    ok = sorted(changed) == expected and len(df) == len(new)
    rec = dict(sheet=CTPS2_SHEET, reaction=CTPS2_REACTION, scale=float(scale), rows=rows,
               pre=dict((k, (v if isinstance(v, str) else repr(float(v)))) for k, v in pre.items()),
               post=dict((k, (v if isinstance(v, str) else repr(float(v)))) for k, v in post.items()),
               ratio=dict((k, float(post[k]) / float(pre[k])) for k in pre),
               changed_cells=[list(c) for c in sorted(changed)], n_changed_cells=len(changed),
               only_expected_two_cells_changed=bool(ok), n_rows=int(len(df)))
    if not ok:
        raise ValueError("unexpected cells changed: %s" % changed[:6])
    return new, rec


class _PdShim(object):
    def __init__(self, real_pd, on_apply, scale):
        object.__setattr__(self, "_real", real_pd)
        object.__setattr__(self, "_on_apply", on_apply)
        object.__setattr__(self, "_scale", scale)
        object.__setattr__(self, "calls", 0)

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_real"), name)

    def read_excel(self, io, *args, **kwargs):
        real = object.__getattribute__(self, "_real")
        df = real.read_excel(io, *args, **kwargs)
        sheet = kwargs.get("sheet_name", args[0] if args else None)
        if sheet == CTPS2_SHEET and os.path.basename(str(io)) == CTPS2_PARAMS_FILE:
            new, rec = scale_nucleotide_frame(df, object.__getattribute__(self, "_scale"))
            n = object.__getattribute__(self, "calls") + 1
            object.__setattr__(self, "calls", n)
            object.__getattribute__(self, "_on_apply")(rec, str(io), n)
            return new
        return df


def install_ctps2(rxns_ode_mod, arm_id, arm_dir, ledger_path):
    def on_apply(rec, xlsx_path, ncall):
        if ncall != 1:
            return
        full = dict(rec, case_id=CASE_ID, signer=SIGNER, arm_id=arm_id, xlsx_sha256=sha256_file(xlsx_path),
                    note="Run 10 Stage 1 B3_on: only the two CTPS2 Value cells change in memory; input files untouched")
        write_json_excl(Path(arm_dir) / "run10_ctps2_param_record.json", full)
        append_jsonl(ledger_path, dict(kind="apply", case_id=CASE_ID, arm_id=arm_id,
                                       effect_name="ctps2_kcat_x0p615", pre=rec["pre"], post=rec["post"],
                                       ratio=rec["ratio"], n_changed_cells=rec["n_changed_cells"],
                                       written_at=now_taipei_iso()))
    rxns_ode_mod.pd = _PdShim(rxns_ode_mod.pd, on_apply, CTPS2_SCALE)


# ---------------------------------------------------------------------------
# Child side: controlled load of communicate_run10_stage2.py + coupling + trace
# ---------------------------------------------------------------------------

def _resolve_arm_params(arm_id):
    """Return effective (k_ec, n_ec, ec_ref, cal_tag) for this arm (B2 fills None from runtime)."""
    a = ARMS[arm_id]
    k = a.get("k_ec")
    n = a.get("n_ec")
    r = a.get("ec_ref")
    tag = a.get("cal_tag")
    if k is None:
        k = float(os.environ.get("ALIFE_RUN10_K_EC", "0.52"))
    if n is None:
        n = float(os.environ.get("ALIFE_RUN10_N_EC", "6"))
    if r is None:
        r = float(os.environ.get("ALIFE_RUN10_EC_REF", str(EC_REF_FIXED)))
    if tag is None or tag == "":
        tag = os.environ.get("ALIFE_RUN10_CAL_TAG") or ("B2_k%03d_n%d" % (int(round(float(k) * 100)), int(float(n))))
    return float(k), float(n), float(r), str(tag)


def _load_communicate_run10_s2(arm_id, arm_dir, child_audit):
    a = ARMS[arm_id]
    prog_str = str(PROGRAMS_DIR)
    if prog_str not in sys.path:
        sys.path.insert(0, prog_str)
    # Verify original Stage 2 communicate remains untouched (add-only invariant).
    orig_path = CORE_FILES["communicate_run10_stage2.py"][0]
    orig_sha = sha256_file(orig_path)
    if orig_sha != COMM10S2_SHA:
        raise RuntimeError(
            "ORIGINAL communicate_run10_stage2.py SHA-256 changed (add-only violation): %s != %s"
            % (orig_sha, COMM10S2_SHA)
        )
    comm_path = CORE_FILES["communicate_run10_stage2_cal.py"][0]
    got_sha = sha256_file(comm_path)
    if got_sha != COMM10S2_CAL_SHA:
        raise RuntimeError(
            "communicate_run10_stage2_cal.py SHA-256 mismatch: %s != %s" % (got_sha, COMM10S2_CAL_SHA)
        )
    src_txt = comm_path.read_text(encoding="utf-8")
    k_ec, n_ec, ec_ref, cal_tag = _resolve_arm_params(arm_id)
    # Set env before exec_module so module-level init picks them up; also call set_coupling_params after.
    os.environ["ALIFE_RUN10_K_EC"] = str(k_ec)
    os.environ["ALIFE_RUN10_N_EC"] = str(n_ec)
    os.environ["ALIFE_RUN10_EC_REF"] = str(ec_ref)
    os.environ["ALIFE_RUN10_CAL_TAG"] = str(cal_tag)
    spec = importlib.util.spec_from_file_location("communicate", str(comm_path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["communicate"] = mod
    spec.loader.exec_module(mod)
    if hasattr(mod, "set_coupling_params"):
        effective = mod.set_coupling_params(k_ec=k_ec, n_ec=n_ec, ec_ref=ec_ref, cal_tag=cal_tag)
    else:
        raise RuntimeError("communicate_run10_stage2_cal.py missing set_coupling_params")
    import hook_CMEODE
    # Do NOT import WCM_CMEODE_Hook here: that module has no if __name__ guard and
    # runs a full CMEODE sim at import time (Bug2 / double-sim). Sim starts later via
    # orig_run_path after intervention+coupling install (same order as run9).
    proof = {
        "case_id": CASE_ID, "signer": SIGNER, "arm_id": arm_id, "arm_label": a["label"],
        "group": a["group"], "seed": a["seed"], "intervention": a["intervention"],
        "coupling_enable": a["enable"], "coupling_use_ctp": a["use_ctp"],
        "coupling_use_ec": a["use_ec"], "coupling_use_pi": False,
        "k_ec": effective["k_ec"], "n_ec": effective["n_ec"],
        "ec_ref": effective["ec_ref"], "cal_tag": effective["cal_tag"],
        "loaded_file": getattr(mod, "__file__", None),
        "sha256": got_sha, "expected_sha256": COMM10S2_CAL_SHA,
        "sha256_match": got_sha == COMM10S2_CAL_SHA,
        "original_stage2_communicate_sha256": orig_sha,
        "original_stage2_communicate_untouched": orig_sha == COMM10S2_SHA,
        "baseline_communicate_run8C_sha256": COMM8C_SHA,
        "has_locusNum_fix": "locusNum = locusTag.split('_')[1]" in src_txt,
        "has_coupling_active_modes": hasattr(mod, "coupling_active_modes"),
        "has_coupling_f_ec_target": hasattr(mod, "coupling_f_ec_target"),
        "has_get_effective_coupling_params": hasattr(mod, "get_effective_coupling_params"),
        "hook_CMEODE_uses_same_module": hook_CMEODE.communicate is mod,
        "WCM_CMEODE_Hook_uses_same_module": None,
        "WCM_CMEODE_Hook_import_deferred": "avoid_module_level_sim_side_effect",
        "python": sys.executable, "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED"),
        "sanitized_path": child_audit["sanitized_path"],
        "lm25_bin_in_path": child_audit["lm25_bin_in_path"],
        "which_gcc": child_audit["which_gcc"], "which_gxx": child_audit["which_gxx"],
        "loaded_at_taipei": now_taipei_iso(),
    }
    write_json_excl(Path(arm_dir) / "loaded_communicate_proof.json", proof)
    return mod


def _install_coupling(arm_id, arm_dir, communicate_mod):
    """Inject arm switches into sim_properties and persist coupling_trace as standalone CSV + meta."""
    a = ARMS[arm_id]
    orig_update = communicate_mod.updateSA
    holder = {"props": None, "calls": 0}

    def updateSA(sim_properties):
        sim_properties["enable_volume_metabolism_coupling"] = bool(a["enable"])
        sim_properties["coupling_use_ctp"] = bool(a["use_ctp"])
        sim_properties["coupling_use_ec"] = bool(a["use_ec"])
        sim_properties["coupling_use_pi"] = False
        holder["props"] = sim_properties
        t = sim_properties.get("time_second", [None])[-1]
        orig_update(sim_properties)
        holder["calls"] += 1
        tr = sim_properties.get("coupling_trace")
        if tr:
            tr[-1]["time_second"] = t
            tr[-1]["call_index"] = holder["calls"]

    communicate_mod.updateSA = updateSA

    import filesaving
    orig_merge = filesaving.mergeChunks
    state = {"written": False}

    def dump_trace(sim_properties, trigger):
        if state["written"]:
            return
        state["written"] = True
        trace = list(sim_properties.get("coupling_trace") or [])
        csv_path = Path(arm_dir) / "coupling_trace.csv"
        with open(str(csv_path), "x", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(list(TRACE_FIELDS))
            for rec in trace:
                w.writerow([repr(rec.get(k)) if isinstance(rec.get(k), float) else rec.get(k) for k in TRACE_FIELDS])
        f_ec_s = [r.get("f_ec") for r in trace]
        f_ctp_s = [r.get("f_ctp") for r in trace]
        f_tot_s = [r.get("f_total") for r in trace]
        all_finite = (
            all(isinstance(x, float) and math.isfinite(x) for x in f_ec_s)
            and all(isinstance(x, float) and math.isfinite(x) for x in f_ctp_s)
            and all(isinstance(x, float) and math.isfinite(x) for x in f_tot_s)
        ) if trace else None
        active_expected = bool(a["enable"] and (a["use_ctp"] or a["use_ec"]))
        k_ec, n_ec, ec_ref, cal_tag = _resolve_arm_params(arm_id)
        if hasattr(communicate_mod, "get_effective_coupling_params"):
            eff = communicate_mod.get_effective_coupling_params()
            k_ec = eff.get("k_ec", k_ec)
            n_ec = eff.get("n_ec", n_ec)
            ec_ref = eff.get("ec_ref", ec_ref)
            cal_tag = eff.get("cal_tag", cal_tag)
        meta = {
            "case_id": CASE_ID, "signer": SIGNER, "arm_id": arm_id, "arm_label": a["label"],
            "coupling_enable": a["enable"], "coupling_use_ctp": a["use_ctp"],
            "coupling_use_ec": a["use_ec"], "coupling_use_pi": False,
            "k_ec": k_ec, "n_ec": n_ec, "ec_ref": ec_ref, "cal_tag": cal_tag,
            "coupling_active_expected": active_expected,
            "trigger": trigger, "updateSA_calls": holder["calls"], "n_trace_rows": len(trace),
            "f_ec_min": min(f_ec_s) if f_ec_s else None,
            "f_ec_max": max(f_ec_s) if f_ec_s else None,
            "f_ctp_min": min(f_ctp_s) if f_ctp_s else None,
            "f_ctp_max": max(f_ctp_s) if f_ctp_s else None,
            "f_total_min": min(f_tot_s) if f_tot_s else None,
            "f_total_max": max(f_tot_s) if f_tot_s else None,
            "all_factors_finite": all_finite,
            "stability_f_ec": compute_stability_metrics(f_ec_s),
            "stability_f_ctp": compute_stability_metrics(f_ctp_s),
            "stability_f_total": compute_stability_metrics(f_tot_s),
            "coupling_trace_csv": "coupling_trace.csv",
            "coupling_trace_csv_sha256": sha256_file(csv_path),
            "sa_csv_columns_modified": False,
            "written_at_taipei": now_taipei_iso(),
        }
        meta.update(clamp_meta_fields())
        write_json_excl(Path(arm_dir) / "coupling_trace_meta.json", meta)

    def mergeChunks(sim_properties):
        res = orig_merge(sim_properties)
        dump_trace(sim_properties, "filesaving.mergeChunks")
        return res

    filesaving.mergeChunks = mergeChunks

    import atexit

    def _atexit_dump():
        if not state["written"] and holder["props"] is not None:
            try:
                dump_trace(holder["props"], "atexit_fallback")
            except Exception as exc:
                sys.stderr.write("[RUN10-S2] atexit coupling_trace dump failed: %s\n" % exc)

    atexit.register(_atexit_dump)


def _install_intervention(arm_id, arm_dir, communicate_mod):
    a = ARMS[arm_id]
    ledger_path = Path(arm_dir) / "run10_event_ledger.jsonl"
    global CLAMP_STATE
    CLAMP_STATE = {"installed": False}  # rebind, never clear: earlier atexit closures keep their own dict
    append_jsonl(ledger_path, dict(
        kind="ledger_open", case_id=CASE_ID, arm_id=arm_id, arm_label=a["label"],
        intervention=a["intervention"], seed=a["seed"],
        coupling_enable=a["enable"], coupling_use_ctp=a["use_ctp"], coupling_use_ec=a["use_ec"],
        communicate_sha256=sha256_file(getattr(communicate_mod, "__file__")),
        written_at=now_taipei_iso(),
    ))
    if a["intervention"] == "atp_halving":
        mode, dur = _intervention_settings()
        if mode == INTERVENTION_MODE_HALF:
            import hook_CMEODE
            import hookSolver_CMEODE
            install_atp_event(hookSolver_CMEODE.MyOwnSolver, communicate_mod, hook_CMEODE, ledger_path, t_event=ATP_EVENT_T)
        # hold mode: installed later by _install_intervention_after_coupling (outermost updateSA wrapper).
    elif a["intervention"] == "ctps2_kcat":
        import rxns_ODE
        install_ctps2(rxns_ODE, arm_id, arm_dir, ledger_path)


def _install_intervention_after_coupling(arm_id, arm_dir, communicate_mod):
    """r3: in hold mode install the ATP cap wrapper AFTER _install_coupling, so it is the outermost updateSA."""
    a = ARMS[arm_id]
    if a["intervention"] != "atp_halving":
        return None
    mode, dur = _intervention_settings()
    if mode != INTERVENTION_MODE_HOLD:
        return None
    ledger_path = Path(arm_dir) / "run10_event_ledger.jsonl"
    return install_atp_cap_hold(communicate_mod, ledger_path, arm_id, dur, t_start=ATP_EVENT_T)


def _entry_internal_child(argv):
    import runpy
    child_audit = apply_sanitized_path("internal_child")
    if child_audit["lm25_bin_in_path"]:
        raise RuntimeError("PATH lock failed in internal child")
    arm_id = os.environ["RUN10_S2_ARM"]
    arm_dir = os.environ["RUN10_S2_ARM_DIR"]
    if arm_id not in ARMS:
        raise RuntimeError("unknown arm %s" % arm_id)
    orig_run_path = runpy.run_path

    def wrapped_run_path(path, *args, **kw):
        mod = _load_communicate_run10_s2(arm_id, arm_dir, child_audit)
        _install_intervention(arm_id, arm_dir, mod)
        _install_coupling(arm_id, arm_dir, mod)
        # r3: cap-hold wrapper must be outermost on updateSA (runs before the coupling wrapper samples EC).
        _install_intervention_after_coupling(arm_id, arm_dir, mod)
        return orig_run_path(path, *args, **kw)

    runpy.run_path = wrapped_run_path
    sys.path.insert(0, str(HARNESS_DIR))
    import run_cmeode_seeded as seeded
    return seeded.main(argv)


def _entry_arm_driver(arm_id, output_dir):
    driver_audit = apply_sanitized_path("arm_driver")
    if driver_audit["lm25_bin_in_path"]:
        raise RuntimeError("PATH lock failed in arm driver")
    seed = ARMS[arm_id]["seed"]
    os.environ["RUN10_S2_ARM"] = arm_id
    os.environ["RUN10_S2_ARM_DIR"] = output_dir
    os.environ["PYTHONHASHSEED"] = str(seed)
    sys.path.insert(0, str(HARNESS_DIR))
    import run_cmeode_seeded as seeded
    seeded.__file__ = os.path.abspath(__file__)
    return seeded.main([
        "--sim-time", SIM_TIME, "--seed", str(seed), "--sim-type", "cme-ode",
        "--hook-interval", "1", "--output-interval", "1", "--rss-limit-mib", RSS_LIMIT_MIB,
        "--output-dir", output_dir, "--python", str(LM25_PYTHON),
    ])


# ---------------------------------------------------------------------------
# Parent side: pre-snapshots, sealing (including _cwd/input_data/), Gate 0
# ---------------------------------------------------------------------------

def write_arm_pre_snapshots(arm_dir, core_info, arm_id, parent_audit):
    a = ARMS[arm_id]
    lines = [
        "case_id=%s" % CASE_ID, "signer=%s" % SIGNER, "arm_id=%s" % arm_id, "arm_label=%s" % a["label"],
        "group=%s" % a["group"], "intervention=%s" % a["intervention"], "paired_control=%s" % a["paired"],
        "coupling_enable=%s" % a["enable"], "coupling_use_ctp=%s" % a["use_ctp"],
        "coupling_use_ec=%s" % a["use_ec"], "coupling_use_pi=False",
        "timestamp_taipei=%s" % now_taipei_iso(), "uname=%s" % " ".join(platform.uname()),
        "PYTHONHASHSEED=%s" % a["seed"], "SEED=%s" % a["seed"], "SIM_TIME=%s" % SIM_TIME,
        "RSS_LIMIT_MIB=%s" % RSS_LIMIT_MIB,
        "runner=%s" % os.path.abspath(__file__), "runner_sha256=%s" % sha256_file(os.path.abspath(__file__)),
        "PATH=%s" % parent_audit["sanitized_path"], "original_PATH=%s" % parent_audit["original_path"],
        "lm25_bin_in_path=%s" % parent_audit["lm25_bin_in_path"],
    ]
    with open(str(arm_dir / "env_snapshot.txt"), "x", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    sha_lines = ["%s  %s" % (core_info[n]["sha256"], core_info[n]["path"]) for n in sorted(core_info.keys())]
    with open(str(arm_dir / "input_sha256.txt"), "x", encoding="utf-8") as fh:
        fh.write("\n".join(sha_lines) + "\n")
    _label = dict(
        a, case_id=CASE_ID, signer=SIGNER, arm_id=arm_id, sim_time_s=int(SIM_TIME),
        communicate="communicate_run10_stage2_cal.py", communicate_sha256=COMM10S2_CAL_SHA,
        baseline_communicate_run8C_sha256=COMM8C_SHA,
    )
    _ov = _atp_cap_override()  # r5
    if _ov is not None:
        _label["atp_cap_override"] = _ov
        _label["r5_case_id"] = R5_CASE_ID
        _label["runner"] = "prep_ops/run10_stage2_cal_runner_r5.py"
    write_json_excl(arm_dir / "RUN10_ARM_LABEL.json", _label)


def collect_seal_entries(arm_dir):
    """List (relpath, sha256) of all files under arm_dir except SEAL_SHA256.txt (follows dir symlinks, inode cycle guard)."""
    arm_dir = Path(arm_dir)
    entries = []
    seen_dirs = set()
    for root_dir, dirs, files in os.walk(str(arm_dir), followlinks=True):
        st = os.stat(root_dir)
        key = (st.st_dev, st.st_ino)
        if key in seen_dirs:
            dirs[:] = []
            continue
        seen_dirs.add(key)
        dirs.sort()
        for fname in sorted(files):
            fpath = Path(root_dir) / fname
            rel = fpath.relative_to(arm_dir).as_posix()
            if rel == "SEAL_SHA256.txt":
                continue
            entries.append((rel, sha256_file(fpath)))
    entries.sort(key=lambda x: x[0])
    return entries


def count_seal_entries(arm_dir):
    """Dry count (n_files, n_files under _cwd/input_data/) that SEAL_SHA256.txt will contain, plus the
    runner_exitcode.json/.txt written before sealing; checks the 6 expected input files are present."""
    entries = collect_seal_entries(arm_dir)
    rels = set(r for r, _ in entries)
    pending = [n for n in ("runner_exitcode.json", "runner_exitcode.txt") if n not in rels]
    input_sealed = sum(1 for r, _ in entries if r.startswith("_cwd/input_data/"))
    names = set(r[len("_cwd/input_data/"):] for r, _ in entries if r.startswith("_cwd/input_data/"))
    missing = [n for n in EXPECTED_INPUT_DATA_FILES if n not in names]
    if missing:
        raise RuntimeError("expected _cwd/input_data files not reachable for sealing: %s" % ", ".join(missing))
    return len(entries) + len(pending), input_sealed


def write_seal_sha256(arm_dir):
    """Seal all files under arm_dir including _cwd/input_data/ (follows dir symlinks with inode cycle guard)."""
    arm_dir = Path(arm_dir)
    entries = collect_seal_entries(arm_dir)
    with open(str(arm_dir / "SEAL_SHA256.txt"), "x", encoding="utf-8") as fh:
        fh.write("\n".join("%s  %s" % (d, r) for r, d in entries) + "\n")
    input_sealed = sum(1 for r, _ in entries if r.startswith("_cwd/input_data/"))
    assert_expected_input_data_sealed(arm_dir)
    return len(entries), input_sealed


def _sealed_input_data_names(arm_dir):
    """Return the set of file names under _cwd/input_data/ listed in arm_dir/SEAL_SHA256.txt."""
    names = set()
    for line in (Path(arm_dir) / "SEAL_SHA256.txt").read_text(encoding="utf-8").splitlines():
        parts = line.split("  ", 1)
        if len(parts) != 2:
            continue
        rel = parts[1]
        if rel.startswith("_cwd/input_data/"):
            names.add(rel[len("_cwd/input_data/"):])
    return names


def assert_expected_input_data_sealed(arm_dir):
    """Raise RuntimeError unless all 6 EXPECTED_INPUT_DATA_FILES appear in SEAL_SHA256.txt."""
    sealed = _sealed_input_data_names(arm_dir)
    missing = [n for n in EXPECTED_INPUT_DATA_FILES if n not in sealed]
    if missing:
        raise RuntimeError("SEAL_SHA256.txt missing expected _cwd/input_data files: %s" % ", ".join(missing))
    return len(EXPECTED_INPUT_DATA_FILES)


def verify_input_data_files_present(arm_dir):
    """Raise RuntimeError unless all 6 EXPECTED_INPUT_DATA_FILES exist under arm_dir/_cwd/input_data/.

    Returns the number of expected files present (== 6), used as sealed_input_data_files
    before runner_exitcode.json is written (confirmation sheet section 2.1).
    """
    base = Path(arm_dir) / "_cwd" / "input_data"
    missing = [n for n in EXPECTED_INPUT_DATA_FILES if not (base / n).is_file()]
    if missing:
        raise RuntimeError("expected _cwd/input_data files missing: %s" % ", ".join(missing))
    return len(EXPECTED_INPUT_DATA_FILES)


def find_ref_b0():
    hits = sorted(h for h in glob.glob(str(ROOT / REF_B0_GLOB)) if os.path.isdir(h))
    return Path(hits[0]) if len(hits) == 1 else None


def compare_sha256_bytes(ref_path, got_path):
    """Streaming binary SHA-256 comparison (1 MiB chunks, zero CSV parsing on board)."""
    out = {"ref": str(ref_path), "got": str(got_path), "method": "streaming_sha256_byte_compare"}
    if not Path(ref_path).is_file() or not Path(got_path).is_file():
        out["error"] = "missing file"
        out["sha256_match"] = False
        return out
    out["ref_sha256"] = sha256_file(ref_path)
    out["got_sha256"] = sha256_file(got_path)
    out["ref_size"] = Path(ref_path).stat().st_size
    out["got_size"] = Path(got_path).stat().st_size
    out["sha256_match"] = (out["ref_sha256"] == out["got_sha256"] and out["ref_size"] == out["got_size"])
    return out


def gate0_check(arm_dir):
    ref = find_ref_b0()
    res = {
        "gate": "Gate0_disabled_zero_regression_B0_off_vs_Run9_B0_sha256",
        "case_id": CASE_ID, "signer": SIGNER,
        "arm_dir": str(arm_dir), "reference_dir": str(ref) if ref else None,
        "files": {}, "checked_at_taipei": now_taipei_iso(),
    }
    ok = ref is not None
    if ref is not None:
        for name in GATE0_FILES:
            c = compare_sha256_bytes(ref / name, Path(arm_dir) / name)
            res["files"][name] = c
            ok = ok and bool(c["sha256_match"])
    meta_path = Path(arm_dir) / "coupling_trace_meta.json"
    trace_rows = None
    if meta_path.is_file():
        trace_rows = json.loads(meta_path.read_text(encoding="utf-8")).get("n_trace_rows")
    res["coupling_trace_rows_disabled_expected_0"] = trace_rows
    ok = ok and (trace_rows == 0)
    res["gate0_pass"] = bool(ok)
    write_json_excl(Path(arm_dir) / "run10_gate0_result.json", res)
    return res


def run_single_arm(arm_id, core_info, parent_audit):
    a = ARMS[arm_id]
    arm_dir = OUT_BASE / ("%s_%s" % (a["prefix"], now_taipei_compact()))
    arm_dir.mkdir(parents=True, exist_ok=False)
    write_arm_pre_snapshots(arm_dir, core_info, arm_id, parent_audit)
    cmd = [
        str(LM25_PYTHON), os.path.abspath(__file__),
        "--_arm-driver", "--arm-id", arm_id,
        "--output-dir", str(arm_dir), "--root", str(ROOT),
    ]
    env = os.environ.copy()
    env["PYTHONHASHSEED"] = str(a["seed"])
    env["PATH"] = parent_audit["sanitized_path"]
    env["RUN10_S2_ORIGINAL_PATH"] = parent_audit["original_path"]
    env["RUN10_S2_ROOT"] = str(ROOT)
    t0_iso, t0 = now_taipei_iso(), time.time()
    with open(str(arm_dir / "runner_stdout.log"), "x", encoding="utf-8") as fout, \
            open(str(arm_dir / "runner_stderr.log"), "x", encoding="utf-8") as ferr:
        proc = subprocess.run(cmd, stdout=fout, stderr=ferr, env=env, check=False)
    rc = proc.returncode
    proof_ok = False
    proof_path = arm_dir / "loaded_communicate_proof.json"
    if proof_path.is_file():
        try:
            p = json.loads(proof_path.read_text(encoding="utf-8"))
            proof_ok = (
                bool(p.get("sha256_match")) and p.get("sha256") == COMM10S2_CAL_SHA
                and bool(p.get("has_locusNum_fix")) and p.get("arm_id") == arm_id
                and p.get("lm25_bin_in_path") is False
                and p.get("coupling_enable") == a["enable"]
                and p.get("coupling_use_ctp") == a["use_ctp"]
                and p.get("coupling_use_ec") == a["use_ec"]
            )
        except ValueError:
            proof_ok = False
    if rc == 0 and not proof_ok:
        rc = 4
    trace_ok = False
    meta_path = arm_dir / "coupling_trace_meta.json"
    if meta_path.is_file():
        try:
            m = json.loads(meta_path.read_text(encoding="utf-8"))
            if a["enable"] and (a["use_ctp"] or a["use_ec"]):
                trace_ok = (m.get("n_trace_rows") == int(SIM_TIME) and m.get("all_factors_finite") is True)
            else:
                trace_ok = (m.get("n_trace_rows") == 0)
        except ValueError:
            trace_ok = False
    if rc == 0 and not trace_ok:
        rc = 7
    if a["intervention"] == "ctps2_kcat" and rc == 0 and not (arm_dir / "run10_ctps2_param_record.json").is_file():
        rc = 8
    timing = {
        "case_id": CASE_ID, "signer": SIGNER, "arm_id": arm_id, "arm_label": a["label"], "group": a["group"],
        "seed": a["seed"], "intervention": a["intervention"],
        "coupling_enable": a["enable"], "coupling_use_ctp": a["use_ctp"], "coupling_use_ec": a["use_ec"],
        "arm_dir": str(arm_dir), "start_taipei": t0_iso, "end_taipei": now_taipei_iso(),
        "elapsed_s": round(time.time() - t0, 3), "child_returncode": proc.returncode, "returncode": rc,
        "loaded_communicate_proof_ok": proof_ok, "coupling_trace_ok": trace_ok,
        "compilation_route": pyxbld_evidence(arm_dir), "cmd": cmd,
    }
    if arm_id == "B0_off":
        g = gate0_check(arm_dir)
        timing["gate0"] = g
        if rc == 0 and not g["gate0_pass"]:
            timing["returncode"] = 9
    # N3 fix (2026-12-21 Asia/Taipei): compute sealed_files / sealed_input_data_files BEFORE writing
    # runner_exitcode.json, so the JSON on disk records sealed_input_data_files (expected 6).
    # SEAL_SHA256.txt is still written after runner_exitcode.json/.txt so both remain sealed.
    n_input_present = verify_input_data_files_present(arm_dir)
    n_sealed, n_input_sealed = count_seal_entries(arm_dir)
    if n_input_sealed != n_input_present or n_input_sealed != len(EXPECTED_INPUT_DATA_FILES):
        raise RuntimeError("sealed _cwd/input_data file count %d != expected %d (present %d)" % (
            n_input_sealed, len(EXPECTED_INPUT_DATA_FILES), n_input_present))
    timing["sealed_files"] = n_sealed
    timing["sealed_input_data_files"] = n_input_sealed
    timing["expected_input_data_files_sealed"] = True
    write_json_excl(arm_dir / "runner_exitcode.json", timing)
    with open(str(arm_dir / "runner_exitcode.txt"), "x", encoding="utf-8") as fh:
        fh.write("%d\n" % timing["returncode"])
    n_sealed_final, n_input_final = write_seal_sha256(arm_dir)  # asserts all 6 names are in SEAL_SHA256.txt
    if (n_sealed_final, n_input_final) != (n_sealed, n_input_sealed):
        raise RuntimeError("seal counts changed between pre-count and SEAL_SHA256.txt: %s vs %s" % (
            (n_sealed_final, n_input_final), (n_sealed + 2, n_input_sealed)))
    print("[RUN10-S2] %s finished rc=%d proof_ok=%s trace_ok=%s sealed=%d(input=%d) dir=%s" % (
        arm_id, timing["returncode"], proof_ok, trace_ok, n_sealed, n_input_sealed, arm_dir), flush=True)
    return timing


def acquire_lock():
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(LOCK_PATH), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    try:
        os.write(fd, (json.dumps({
            "case_id": CASE_ID, "signer": SIGNER, "pid": os.getpid(),
            "started_taipei": now_taipei_iso(), "runner": os.path.abspath(__file__),
        }, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"))
    finally:
        os.close(fd)


def release_lock(owned):
    """Release HEAVY_JOB.lock only if this process owns it and pid + case_id match (as Stage 1)."""
    if not owned:
        return
    try:
        data = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        if data.get("pid") == os.getpid() and data.get("case_id") == CASE_ID:
            os.unlink(str(LOCK_PATH))
    except (OSError, ValueError):
        pass


RC_PREFLIGHT_FILES = 3
RC_PREFLIGHT_LOCK = 4
RC_PREFLIGHT_MEM = 5
RC_PREFLIGHT_PATH = 6


def preflight_check(parent_audit):
    core = {}
    files_ok = True
    reasons = []
    for name in sorted(CORE_FILES.keys()):
        path, expected = CORE_FILES[name]
        got = sha256_file(path) if path.is_file() else None
        match = (got == expected)
        if not match:
            files_ok = False
            reasons.append("files_ok: %s %s (got %s, expected %s)" % (
                name, "missing" if got is None else "SHA-256 mismatch", got, expected))
        core[name] = {"path": str(path), "sha256": got, "expected": expected, "match": match}
    ref = find_ref_b0()
    ref_ok = ref is not None and all((ref / n).is_file() for n in GATE0_FILES)
    if not ref_ok:
        reasons.append("gate0_reference: Run 9 B0 reference dir/files not uniquely found")
    lock_absent = not LOCK_PATH.exists()
    if not lock_absent:
        reasons.append("lock_absent: %s exists" % LOCK_PATH)
    mem = mem_available_mib()
    mem_ok = (mem is not None) and (float(mem) >= float(MIN_MEM_AVAILABLE_MIB))
    if not mem_ok:
        reasons.append("mem_ok: MemAvailable_MiB=%s (unreadable or < %s)" % (mem, float(MIN_MEM_AVAILABLE_MIB)))
    path_ok = (not parent_audit["lm25_bin_in_path"]) and bool(parent_audit["sanitized_path"])
    if not path_ok:
        reasons.append("path_ok: sanitized PATH empty or still contains lm25 env component")
    if not (files_ok and ref_ok):
        rc = RC_PREFLIGHT_FILES
    elif not lock_absent:
        rc = RC_PREFLIGHT_LOCK
    elif not mem_ok:
        rc = RC_PREFLIGHT_MEM
    elif not path_ok:
        rc = RC_PREFLIGHT_PATH
    else:
        rc = 0
    return {
        "files_ok": bool(files_ok), "gate0_reference_ok": bool(ref_ok),
        "gate0_reference_dir": str(ref) if ref else None,
        "lock_absent": bool(lock_absent), "lock_path": str(LOCK_PATH),
        "MemAvailable_MiB": mem, "mem_min_mib": float(MIN_MEM_AVAILABLE_MIB), "mem_ok": bool(mem_ok),
        "path_ok": bool(path_ok), "preflight_reasons": reasons,
        "preflight_ok": bool(files_ok and ref_ok and lock_absent and mem_ok and path_ok),
        "preflight_rc": rc, "core_files": core,
    }


def plan(selected_arms=None):
    arms = selected_arms or ORDER_B1
    rows = []
    for i, k in enumerate(arms, 1):
        kk, nn, rr, tag = _resolve_arm_params(k)
        rows.append({
            "order": i, "arm_id": k, "arm_label": ARMS[k]["label"], "seed": ARMS[k]["seed"],
            "intervention": ARMS[k]["intervention"], "coupling_enable": ARMS[k]["enable"],
            "coupling_use_ctp": ARMS[k]["use_ctp"], "coupling_use_ec": ARMS[k]["use_ec"],
            "k_ec": kk, "n_ec": nn, "ec_ref": rr, "cal_tag": tag,
            "output_dir_pattern": str(OUT_BASE / (ARMS[k]["prefix"] + "_<YYYYmmdd_HHMMSS>")),
        })
    return rows


def dry_run(parent_audit, selected_arms, phase, k_ec, n_ec, cal_tag):
    status = {
        "case_id": CASE_ID, "signer": SIGNER, "mode": "dry-run", "at_taipei": now_taipei_iso(),
        "phase": phase, "k_ec": k_ec, "n_ec": n_ec, "ec_ref": EC_REF_FIXED, "cal_tag": cal_tag,
        "out_base": str(OUT_BASE), "selected_arms": list(selected_arms),
        "plan": plan(selected_arms),
        "communicate_cal_expected_sha256": COMM10S2_CAL_SHA,
        "original_stage2_communicate_expected_sha256": COMM10S2_SHA,
        "uses_MyOwnSolver": True,
        "WCM_CMEODE_Hook_import_deferred": True,
        "parent_audit": parent_audit,
        "runner": "prep_ops/run10_stage2_cal_runner_r5.py",
        "r3_case_id": R3_CASE_ID,
        "r4_case_id": R4_CASE_ID,
        "r4_base_runner_sha256": R4_BASE_RUNNER_SHA256,
        "r5_case_id": R5_CASE_ID,
        "r5_base_runner_sha256": R5_BASE_RUNNER_SHA256,
        "atp_cap_override": _atp_cap_override(),
        "b1_off_note": ("B1_off: intervention=atp_halving with the selected intervention mode, coupling_enable=False; "
                        "coupling disabled -> original updateSA branch, coupling_trace rows expected 0, effective f_ec=1.0; "
                        "Gate 0 not applied (B0_off only)"),
        "intervention_mode": _intervention_settings()[0],
        "intervention_duration_s": _intervention_settings()[1],
        "intervention_window_frames": [ATP_EVENT_T, ATP_EVENT_T + _intervention_settings()[1] - 1],
        "sampling_order": ("intervention_before_updateSA" if _intervention_settings()[0] == INTERVENTION_MODE_HOLD
                           else "r2_single_frame_after_updateSA_in_updateODEtoCME"),
    }
    print(json.dumps(status, ensure_ascii=False, sort_keys=True, indent=2), flush=True)
    return 0


def _apply_b2_params(k_ec, n_ec, cal_tag):
    """Fill None params on B2 arms from CLI / env."""
    if k_ec is None or n_ec is None:
        raise ValueError("Phase B2 requires --k-ec and --n-ec")
    tag = cal_tag or ("B2_k%03d_n%d" % (int(round(float(k_ec) * 100)), int(float(n_ec))))
    os.environ["ALIFE_RUN10_K_EC"] = str(float(k_ec))
    os.environ["ALIFE_RUN10_N_EC"] = str(float(n_ec))
    os.environ["ALIFE_RUN10_EC_REF"] = str(EC_REF_FIXED)
    os.environ["ALIFE_RUN10_CAL_TAG"] = str(tag)
    for arm_id in ("B0_off", "B1_ec", "A0_ec", "A1_ec", "B3_ec_ctp", "B1_off"):
        ARMS[arm_id]["k_ec"] = float(k_ec) if arm_id != "B0_off" else float(k_ec)
        ARMS[arm_id]["n_ec"] = float(n_ec)
        ARMS[arm_id]["ec_ref"] = float(EC_REF_FIXED)
        ARMS[arm_id]["cal_tag"] = "B2_gate0_off" if arm_id == "B0_off" else tag
    return tag


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # r2 fix (2026-12-24 Asia/Taipei, GrokBot ALife (Andreeva)): restore the Stage 2 dispatch for the
    # harness-spawned grandchild (--_internal-child); without it argparse rejected it (rc=2) and C1 aborted.
    if "--_internal-child" in argv:
        return _entry_internal_child(argv)
    if "--_arm-driver" in argv or (len(argv) >= 1 and argv[0] == "--_arm-driver"):
        ap = argparse.ArgumentParser()
        ap.add_argument("--_arm-driver", action="store_true")
        ap.add_argument("--arm-id", required=True, choices=ORDER)
        ap.add_argument("--output-dir", required=True)
        ap.add_argument("--root", default=None)
        ns = ap.parse_args(argv)
        if ns.root:
            # ROOT already resolved early; ignore here.
            pass
        return _entry_arm_driver(ns.arm_id, ns.output_dir)

    ap = argparse.ArgumentParser(
        description="Run 10 Stage 2 Option B EC-gating calibration runner (Phase B1 / B2)"
    )
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--phase", choices=["B1", "B2"], default=None,
                    help="B1= C1/C2/C3 B0_ec screening; B2= winning-param verification arms")
    ap.add_argument("--k-ec", type=float, default=None, help="winning K_EC for Phase B2")
    ap.add_argument("--n-ec", type=float, default=None, help="winning n for Phase B2")
    ap.add_argument("--cal-tag", default=None, help="optional cal_tag for Phase B2")
    ap.add_argument("--arms", nargs="+", choices=ORDER, default=None,
                    help="optional subset/order of arms to run (overrides --phase default)")
    ap.add_argument("--root", default=None,
                    help="project root (default: RUN10_S2_ROOT / ALIFE_BOARD_ROOT, else repo root)")
    ap.add_argument("--intervention-mode", choices=list(INTERVENTION_MODES), default=None,
                    help="ATP intervention for atp_halving arms (default %s; %s = r2 single-frame halving)"
                         % (INTERVENTION_MODE_DEFAULT, INTERVENTION_MODE_HALF))
    ap.add_argument("--intervention-duration-s", type=int, default=None,
                    help="H seconds of the cap hold (default %d; frames 3840..3840+H-1)" % INTERVENTION_DURATION_DEFAULT)
    ap.add_argument("--atp-cap-override", type=int, default=None,
                    help="r5: fix atp_cap to this positive integer for B1_off (default: unset = r4 rule floor(pre/2))")
    ns = ap.parse_args(argv)

    # r5: the override is only taken from the CLI of this invocation; a stale env value is never inherited.
    os.environ.pop(ENV_ATP_CAP_OVERRIDE, None)
    if ns.atp_cap_override is not None:
        if ns.atp_cap_override <= 0:
            ap.error("--atp-cap-override must be a positive integer")
        if list(ns.arms or []) != ["B1_off"]:
            ap.error("--atp-cap-override is only allowed with exactly --arms B1_off")
        os.environ[ENV_ATP_CAP_OVERRIDE] = str(int(ns.atp_cap_override))

    if ns.intervention_mode is not None:
        os.environ[ENV_INTERVENTION_MODE] = ns.intervention_mode
    if ns.intervention_duration_s is not None:
        os.environ[ENV_INTERVENTION_DURATION] = str(ns.intervention_duration_s)
    try:
        _intervention_settings()
        if _atp_cap_override() is not None and _intervention_settings()[0] != INTERVENTION_MODE_HOLD:
            raise ValueError("--atp-cap-override requires intervention mode %s" % INTERVENTION_MODE_HOLD)
    except ValueError as exc:
        ap.error(str(exc))

    if _atp_cap_override() is not None:  # r5: distinct output prefix / label
        _ov = _atp_cap_override()
        ARMS["B1_off"]["prefix"] = "run10_S2cal_B1_off_cap%d_7200" % _ov
        ARMS["B1_off"]["label"] = ("Run 10-S2-CAL B1_off (B-iii ATP cap hold, atp_cap_override=%d, "
                                   "coupling disabled; fixed-cap control for B1_ec)" % _ov)

    parent_audit = apply_sanitized_path("parent")
    phase = ns.phase
    k_ec, n_ec, cal_tag = ns.k_ec, ns.n_ec, ns.cal_tag

    if ns.arms:
        selected_arms = list(ns.arms)
        if phase is None:
            phase = "custom"
    elif phase == "B1":
        selected_arms = list(ORDER_B1)
    elif phase == "B2":
        selected_arms = list(ORDER_B2)
        cal_tag = _apply_b2_params(k_ec, n_ec, cal_tag)
    else:
        ap.error("Provide --phase B1|B2 or --arms ...")

    # For B1, params are already on ARMS; export C1 defaults into env for any None-resolution.
    if phase == "B1":
        # Ensure env does not accidentally override C1/C2/C3 arm-table values.
        for key in ("ALIFE_RUN10_K_EC", "ALIFE_RUN10_N_EC", "ALIFE_RUN10_EC_REF", "ALIFE_RUN10_CAL_TAG"):
            os.environ.pop(key, None)
    elif phase == "B2" or (ns.arms and k_ec is not None and n_ec is not None):
        # r3 fix (2026-12-28 Asia/Taipei, GrokBot ALife (Andreeva)): r2 skipped _apply_b2_params when
        # --phase B2 was combined with --arms, so the arm silently fell back to K_EC=0.52 / B2_k052_n6.
        if phase != "B2" or ns.arms:
            cal_tag = _apply_b2_params(k_ec, n_ec, cal_tag)

    if ns.dry_run:
        return dry_run(parent_audit, selected_arms, phase, k_ec, n_ec, cal_tag)

    OUT_BASE.mkdir(parents=True, exist_ok=True)
    core_info = {}
    for name, (path, expected) in CORE_FILES.items():
        got = sha256_file(path)
        core_info[name] = {"path": str(path), "sha256": got, "expected": expected, "match": got == expected}
        if name in ("communicate_run10_stage2.py", "communicate_run10_stage2_cal.py") and got != expected:
            raise RuntimeError("%s SHA mismatch: %s != %s" % (name, got, expected))

    preflight_check(parent_audit)
    status_path = OUT_BASE / ("RUN10_STAGE2_CAL_STATUS_%s.json" % now_taipei_compact())
    status = {
        "case_id": CASE_ID, "signer": SIGNER, "written_taipei": WRITTEN_TAIPEI,
        "phase": phase, "k_ec": k_ec, "n_ec": n_ec, "ec_ref": EC_REF_FIXED, "cal_tag": cal_tag,
        "selected_arms": list(selected_arms), "plan": plan(selected_arms),
        "out_base": str(OUT_BASE), "status_file": str(status_path),
        "started_taipei": now_taipei_iso(), "state": "starting",
        "arms_done": [], "core_files": core_info, "parent_audit": parent_audit,
        "original_stage2_communicate_sha256": COMM10S2_SHA,
        "communicate_cal_sha256": COMM10S2_CAL_SHA,
        "runner": "prep_ops/run10_stage2_cal_runner_r5.py",
        "r3_case_id": R3_CASE_ID,
        "r5_case_id": R5_CASE_ID,
        "r5_base_runner_sha256": R5_BASE_RUNNER_SHA256,
        "intervention_mode": _intervention_settings()[0],
        "intervention_duration_s": _intervention_settings()[1],
    }
    if _atp_cap_override() is not None:  # r5
        status["atp_cap_override"] = _atp_cap_override()
    write_json_excl(status_path, status)
    owned = False
    overall_rc = 0
    try:
        acquire_lock()
        owned = True
        for arm_id in selected_arms:
            # Per-arm env for B1 so each C* gets its own K_EC
            if arm_id in ORDER_B1:
                kk, nn, rr, tag = _resolve_arm_params(arm_id)
                os.environ["ALIFE_RUN10_K_EC"] = str(kk)
                os.environ["ALIFE_RUN10_N_EC"] = str(nn)
                os.environ["ALIFE_RUN10_EC_REF"] = str(rr)
                os.environ["ALIFE_RUN10_CAL_TAG"] = str(tag)
            mem = mem_available_mib()
            if mem is None or mem < MIN_MEM_AVAILABLE_MIB:
                status["arms_done"].append({
                    "arm_id": arm_id, "skipped": True,
                    "reason": "MemAvailable_MiB=%s < %d or unreadable" % (mem, MIN_MEM_AVAILABLE_MIB),
                })
                status["state"] = "stopped_low_memory_before_%s" % arm_id
                overall_rc = 5
                break
            status["state"] = "running_%s" % arm_id
            write_json_replace(status_path, status)
            res = run_single_arm(arm_id, core_info, parent_audit)
            res["MemAvailable_before_MiB"] = mem
            kk, nn, rr, tag = _resolve_arm_params(arm_id)
            res["k_ec"] = kk
            res["n_ec"] = nn
            res["ec_ref"] = rr
            res["cal_tag"] = tag
            status["arms_done"].append(res)
            write_json_replace(status_path, status)
            if res["returncode"] != 0:
                overall_rc = res["returncode"]
                status["state"] = ("stopped_gate0_failed" if arm_id == "B0_off" and res["returncode"] == 9
                                   else "stopped_after_failure_%s" % arm_id)
                break
        else:
            status["state"] = "finished"
    except BaseException as exc:
        overall_rc = overall_rc or 1
        status["state"] = "exception"
        status["exception"] = "%s: %s" % (type(exc).__name__, exc)
        raise
    finally:
        release_lock(owned)
        status["overall_rc"] = overall_rc
        status["lock_released"] = owned and not LOCK_PATH.exists()
        status["lock_exists_after_exit"] = LOCK_PATH.exists()
        status["finished_taipei"] = now_taipei_iso()
        status["status_file"] = str(status_path)
        write_json_replace(status_path, status)
    print(json.dumps(status, ensure_ascii=False, sort_keys=True, indent=2), flush=True)
    return overall_rc


if __name__ == "__main__":
    sys.exit(main())
