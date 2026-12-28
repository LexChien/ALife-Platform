#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run 10 Stage 1 board runner (RUN10-STAGE1-20261220-02): CTP membrane-synthesis gating, 4 gated arms.

Signer: GrokBot ALife (Andreeva)
Written: 2026-12-20 19:45 Asia/Taipei (+0800)
Status: DRAFT for independent review by GrokBot 李雅英. Not deployed, not launched.

Derived from prep_ops/run9_a0_runner.py (PATH lock #1 for the pyximport route, controlled communicate
load, HEAVY_JOB.lock O_EXCL, SEAL_SHA256.txt, status JSON) and prep_ops/run9_suite_runner.py
(single on-board chain over several arms, CTPS2 kcat x0.615 in-memory shim). Neither file is modified.

Differences:
  - Loads third_party/wcm/full/prep_run10_stage1/communicate_run10_stage1.py as module "communicate"
    (baseline communicate_run8C.py is verified but never loaded for the simulation).
  - Coupling switches are injected into sim_properties by wrapping updateSA inside the simulation
    process (the module itself never reads environment variables).
  - sim_properties['coupling_trace'] is written to <arm_dir>/coupling_trace.csv (+ meta JSON) by
    wrapping filesaving.mergeChunks; SA_1.csv columns are not touched. coupling_trace is not trimmed
    by filesaving.trimHistory.
  - Strict gated order: B0_off (Gate 0, disabled zero-regression vs Run 9 B0) -> B0_on -> B3_on -> A0_on.
    Gate 0 failure or any arm failure aborts the chain.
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
    """Load KEY=VALUE lines from the repo-root .env (local, untracked) without overriding existing variables."""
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

CASE_ID = "RUN10-STAGE1-20261220-02"
REVIEW_CASE_ID = "RUN10-STAGE1-20261220-01"
SIGNER = "GrokBot ALife (Andreeva)"
WRITTEN_TAIPEI = "2026-12-20 19:45 Asia/Taipei"

BOARD_ROOT_DEFAULT = str(Path(os.environ.get("ALIFE_BOARD_ROOT") or Path(__file__).resolve().parent.parent))
PATH_STRIP_MARKERS = ("lm25/bin", "wcm_run3_clean/envs/")

SIM_TIME = "7200"
RSS_LIMIT_MIB = "2560.0"
MIN_MEM_AVAILABLE_MIB = 3072
COMM8C_SHA = "59abfe4a38ce4869c1f034b5e3ba122dff10a801bf5955a3493241e175532126"
COMM10S1_SHA = "aefd1a4f71397b07b0a368fbe7779da4ade9edc8d46aeabc5ea6c26cec5dbfe3"
SEED_A = 20261207
SEED_B = 20261219
CTPS2_SCALE = 0.615
CTPS2_SHEET = "Nucleotide"
CTPS2_REACTION = "CTPS2"
CTPS2_PARAMS_FILE = "kinetic_params.xlsx"

# arm_id -> dict. Order is fixed and gated.
ARMS = {
    "B0_off": {"prefix": "run10_S1_B0_off_7200", "label": "Run 10-S1 B0_off (seed 20261219, coupling disabled, Gate 0)",
               "group": "B", "seed": SEED_B, "intervention": "none", "enable": False, "use_ctp": False,
               "paired": "Run 9-B0 (disabled zero-regression reference)"},
    "B0_on": {"prefix": "run10_S1_B0_on_7200", "label": "Run 10-S1 B0_on (seed 20261219, CTP gating on)",
              "group": "B", "seed": SEED_B, "intervention": "none", "enable": True, "use_ctp": True,
              "paired": "Run 10-S1 B0_off"},
    "B3_on": {"prefix": "run10_S1_B3_on_7200", "label": "Run 10-S1 B3_on (seed 20261219, CTPS2 kcat x0.615, CTP gating on)",
              "group": "B", "seed": SEED_B, "intervention": "ctps2_kcat", "enable": True, "use_ctp": True,
              "paired": "Run 10-S1 B0_on (Run 9-B3 as closed-loop reference)"},
    "A0_on": {"prefix": "run10_S1_A0_on_7200", "label": "Run 10-S1 A0_on (seed 20261207, CTP gating on)",
              "group": "A", "seed": SEED_A, "intervention": "none", "enable": True, "use_ctp": True,
              "paired": "Run 9-A0"},
}
ORDER = ["B0_off", "B0_on", "B3_on", "A0_on"]
REF_B0_GLOB = "runs/wcm_run9_suite/run9_B0_control_7200_*"
GATE0_FILES = ("counts_1.csv", "SA_1.csv", "Flux_1.csv")

TAIPEI_TZ = datetime.timezone(datetime.timedelta(hours=8))


def _early_root(argv):
    for i, a in enumerate(argv):
        if a == "--root" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--root="):
            return a.split("=", 1)[1]
    return os.environ.get("RUN10_S1_ROOT") or os.environ.get("ALIFE_BOARD_ROOT") or BOARD_ROOT_DEFAULT


ROOT = Path(_early_root(sys.argv[1:]))
os.environ["RUN10_S1_ROOT"] = str(ROOT)
LM25_PYTHON = ROOT / "third_party/wcm_run3_clean/envs/lm25/bin/python"
HARNESS_DIR = ROOT / "third_party/wcm_run3_clean/harness"
PROGRAMS_DIR = ROOT / "third_party/wcm_run3_clean/src/SummerSchool_2026/CMEODE_WCM/programs"

CORE_FILES = {
    "WCM_CMEODE_Hook.py": (PROGRAMS_DIR / "WCM_CMEODE_Hook.py",
                           "38ef05e29aa93c9e7e90f362c538b08c7e6f57a16ac660c29c5c800af3ec8392"),
    "run_cmeode_seeded.py": (HARNESS_DIR / "run_cmeode_seeded.py",
                             "3a172b122c3b1cc3a2cf897c2c82f8658736f82b40596c05eea305ef842f46b0"),
    "communicate.py": (PROGRAMS_DIR / "communicate.py",
                       "8f76da007970f52f6353a5dcb0ebfa1a13fe0a422ee2c873b161d3597d684149"),
    "communicate_run8C.py": (ROOT / "third_party/wcm/full/prep_run8C/communicate_run8C.py", COMM8C_SHA),
    "communicate_run10_stage1.py": (ROOT / "third_party/wcm/full/prep_run10_stage1/communicate_run10_stage1.py",
                                    COMM10S1_SHA),
}

LOCK_PATH = ROOT / "runs/HEAVY_JOB.lock"
OUT_BASE = ROOT / "runs/wcm_run10_stage1"

TRACE_FIELDS = ("call_index", "time_second", "f_ctp", "f_target", "ctp_mM", "ctp_mM_ma60",
                "sa_lipid_raw", "delta_sa_raw", "sa_lipid_float")


def now_taipei_iso():
    return datetime.datetime.now(TAIPEI_TZ).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def now_taipei_compact():
    return datetime.datetime.now(TAIPEI_TZ).strftime("%Y%m%d_%H%M%S")


def sha256_file(path):
    h = hashlib.sha256()
    with open(str(path), "rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def write_json_excl(path, obj):
    with open(str(path), "x", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, sort_keys=True, indent=2)
        fh.write("\n")


def write_json_replace(path, obj):
    """Only for this runner's own RUN10_STAGE1_STATUS_<ts>.json."""
    if not Path(path).name.startswith("RUN10_STAGE1_STATUS_"):
        raise RuntimeError("refusing to rewrite %s" % path)
    tmp = Path(str(path) + ".tmp")
    with open(str(tmp), "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, sort_keys=True, indent=2)
        fh.write("\n")
    os.replace(str(tmp), str(path))


def append_jsonl(path, obj):
    with open(str(path), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")


def mem_available_mib():
    try:
        with open(os.environ.get("RUN10_S1_MEMINFO_PATH", "/proc/meminfo"), "r") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


# ---------------------------------------------------------------------------
# PATH lock (same pyximport route as Run 9 A0 / seven arms)
# ---------------------------------------------------------------------------

def sanitize_path(path_value):
    kept, removed = [], []
    for comp in (path_value or "").split(os.pathsep):
        if comp and any(m in comp for m in PATH_STRIP_MARKERS):
            removed.append(comp)
        else:
            kept.append(comp)
    return os.pathsep.join(kept), removed


def path_has_lm25(path_value):
    return any(any(m in c for m in PATH_STRIP_MARKERS) for c in (path_value or "").split(os.pathsep) if c)


def apply_sanitized_path(where):
    original = os.environ.get("RUN10_S1_ORIGINAL_PATH", os.environ.get("PATH", ""))
    os.environ["RUN10_S1_ORIGINAL_PATH"] = original
    sanitized, removed = sanitize_path(original)
    os.environ["PATH"] = sanitized
    cy = shutil.which("cython", path=sanitized) if sanitized else None
    return {"where": where, "original_path": original, "sanitized_path": sanitized,
            "removed_components": removed, "lm25_bin_in_path": bool(path_has_lm25(sanitized)),
            "cython_cli_on_sanitized_path": cy, "at_taipei": now_taipei_iso()}


def pyxbld_evidence(arm_dir):
    base = Path(arm_dir) / "_cwd" / "programs" / "pyxbld"
    stderr_text = ""
    try:
        stderr_text = (Path(arm_dir) / "runner_stderr.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    ev = {"pyxbld_exists_at_finish": base.is_dir(),
          "stderr_has_cython_module_not_found": "No module named 'Cython'" in stderr_text}
    ev["pyximport_route_evidence"] = bool(ev["pyxbld_exists_at_finish"] and ev["stderr_has_cython_module_not_found"])
    return ev


# ---------------------------------------------------------------------------
# CTPS2 kcat x0.615 in-memory shim (copied from run9_suite_runner.py)
# ---------------------------------------------------------------------------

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
# Simulation-process side
# ---------------------------------------------------------------------------

def _load_communicate_run10(arm_id, arm_dir, child_audit):
    if "communicate" in sys.modules:
        raise RuntimeError("communicate already in sys.modules before controlled load; refusing silent fallback")
    target_path, expected_sha = CORE_FILES["communicate_run10_stage1.py"]
    actual_sha = sha256_file(target_path)
    if actual_sha != expected_sha:
        raise RuntimeError("Child SHA-256 mismatch for communicate_run10_stage1.py: got %s expected %s"
                           % (actual_sha, expected_sha))
    spec = importlib.util.spec_from_file_location("communicate", str(target_path))
    if spec is None or spec.loader is None:
        raise RuntimeError("Failed to build ModuleSpec for communicate_run10_stage1.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["communicate"] = mod
    spec.loader.exec_module(mod)
    loaded_file = getattr(mod, "__file__", None)
    loaded_realpath = os.path.realpath(loaded_file) if loaded_file else None
    loaded_sha = sha256_file(loaded_realpath) if loaded_realpath else None
    with open(loaded_realpath, "r", encoding="utf-8") as fh:
        has_fix = "locusNum = locusTag.split('_')[1]" in fh.read()
    a = ARMS[arm_id]
    proof = {
        "case_id": CASE_ID, "signer": SIGNER, "timestamp_taipei": now_taipei_iso(),
        "arm_id": arm_id, "arm_label": a["label"], "group": a["group"], "seed": a["seed"],
        "intervention": a["intervention"], "paired_control": a["paired"],
        "coupling_enable": a["enable"], "coupling_use_ctp": a["use_ctp"],
        "module_name": "communicate", "communicate___file__": loaded_file, "realpath": loaded_realpath,
        "sha256": loaded_sha, "expected_sha256": expected_sha, "sha256_match": (loaded_sha == expected_sha),
        "has_locusNum_fix": has_fix, "pid": os.getpid(), "python_executable": sys.executable,
        "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED"), "PATH": os.environ.get("PATH", ""),
        "lm25_bin_in_path": bool(path_has_lm25(os.environ.get("PATH", ""))),
        "path_audit_internal_child": child_audit,
    }
    write_json_excl(Path(arm_dir) / "loaded_communicate_proof.json", proof)
    sys.stdout.write("[RUN10-S1] %s loaded communicate.__file__=%s sha256=%s\n" % (arm_id, loaded_file, loaded_sha))
    sys.stdout.flush()
    if loaded_sha != expected_sha or not has_fix:
        raise RuntimeError("loaded communicate is not the reviewed communicate_run10_stage1.py; aborting")
    if not hasattr(mod, "coupling_ctp_active"):
        raise RuntimeError("loaded communicate lacks Run 10 Stage 1 coupling functions; aborting")
    return mod


def _install_coupling(arm_id, arm_dir, communicate_mod):
    """Inject the arm's switches into sim_properties and persist coupling_trace as a standalone file."""
    a = ARMS[arm_id]
    orig_update = communicate_mod.updateSA
    holder = {"props": None, "calls": 0}

    def updateSA(sim_properties):
        sim_properties["enable_volume_metabolism_coupling"] = bool(a["enable"])
        sim_properties["coupling_use_ctp"] = bool(a["use_ctp"])
        sim_properties["coupling_use_ec"] = False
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
        fs = [r.get("f_ctp") for r in trace]
        finite = all(isinstance(x, float) and math.isfinite(x) for x in fs) if fs else None
        meta = {
            "case_id": CASE_ID, "signer": SIGNER, "arm_id": arm_id, "arm_label": a["label"],
            "coupling_enable": a["enable"], "coupling_use_ctp": a["use_ctp"],
            "coupling_active_expected": bool(a["enable"] and a["use_ctp"]),
            "trigger": trigger, "updateSA_calls": holder["calls"], "n_trace_rows": len(trace),
            "f_ctp_min": min(fs) if fs else None, "f_ctp_max": max(fs) if fs else None,
            "f_ctp_all_finite": finite, "coupling_trace_csv": "coupling_trace.csv",
            "coupling_trace_csv_sha256": sha256_file(csv_path),
            "sa_csv_columns_modified": False, "written_at_taipei": now_taipei_iso(),
        }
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
            except Exception as exc:  # never mask the simulation exit
                sys.stderr.write("[RUN10-S1] atexit coupling_trace dump failed: %s\n" % exc)

    atexit.register(_atexit_dump)


def _install_intervention(arm_id, arm_dir, communicate_mod):
    a = ARMS[arm_id]
    ledger_path = Path(arm_dir) / "run10_event_ledger.jsonl"
    append_jsonl(ledger_path, dict(kind="ledger_open", case_id=CASE_ID, arm_id=arm_id, arm_label=a["label"],
                                   intervention=a["intervention"], seed=a["seed"],
                                   coupling_enable=a["enable"], coupling_use_ctp=a["use_ctp"],
                                   communicate_sha256=sha256_file(getattr(communicate_mod, "__file__")),
                                   written_at=now_taipei_iso()))
    if a["intervention"] == "ctps2_kcat":
        import rxns_ODE
        install_ctps2(rxns_ODE, arm_id, arm_dir, ledger_path)


def _entry_internal_child(argv):
    import runpy
    child_audit = apply_sanitized_path("internal_child")
    if child_audit["lm25_bin_in_path"]:
        raise RuntimeError("PATH lock failed in internal child")
    arm_id = os.environ["RUN10_S1_ARM"]
    arm_dir = os.environ["RUN10_S1_ARM_DIR"]
    if arm_id not in ARMS:
        raise RuntimeError("unknown arm %s" % arm_id)
    orig_run_path = runpy.run_path

    def wrapped_run_path(path, *args, **kw):
        mod = _load_communicate_run10(arm_id, arm_dir, child_audit)
        _install_intervention(arm_id, arm_dir, mod)
        _install_coupling(arm_id, arm_dir, mod)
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
    os.environ["RUN10_S1_ARM"] = arm_id
    os.environ["RUN10_S1_ARM_DIR"] = output_dir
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
# Parent side
# ---------------------------------------------------------------------------

def write_arm_pre_snapshots(arm_dir, core_info, arm_id, parent_audit):
    a = ARMS[arm_id]
    lines = [
        "case_id=%s" % CASE_ID, "signer=%s" % SIGNER, "arm_id=%s" % arm_id, "arm_label=%s" % a["label"],
        "group=%s" % a["group"], "intervention=%s" % a["intervention"], "paired_control=%s" % a["paired"],
        "coupling_enable=%s" % a["enable"], "coupling_use_ctp=%s" % a["use_ctp"],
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
    write_json_excl(arm_dir / "RUN10_ARM_LABEL.json", dict(
        a, case_id=CASE_ID, signer=SIGNER, arm_id=arm_id, sim_time_s=int(SIM_TIME),
        communicate="communicate_run10_stage1.py", communicate_sha256=COMM10S1_SHA,
        baseline_communicate_run8C_sha256=COMM8C_SHA))


def write_seal_sha256(arm_dir):
    entries = []
    for root_dir, dirs, files in os.walk(str(arm_dir)):
        dirs.sort()
        for fname in sorted(files):
            fpath = Path(root_dir) / fname
            rel = fpath.relative_to(arm_dir).as_posix()
            if rel == "SEAL_SHA256.txt":
                continue
            entries.append((rel, sha256_file(fpath)))
    entries.sort(key=lambda x: x[0])
    with open(str(arm_dir / "SEAL_SHA256.txt"), "x", encoding="utf-8") as fh:
        fh.write("\n".join("%s  %s" % (d, r) for r, d in entries) + "\n")
    return len(entries)


def find_ref_b0():
    hits = sorted(h for h in glob.glob(str(ROOT / REF_B0_GLOB)) if os.path.isdir(h))
    return Path(hits[0]) if len(hits) == 1 else None


def compare_sha256_bytes(ref_path, got_path):
    """Streaming binary SHA-256 comparison (1 MiB chunks, no parsing).

    Gate 0 upgrade approved by GrokBot 李雅英, RUN10-STAGE1-20261220-02, 2026-12-20 19:33 Asia/Taipei:
    identical SHA-256 means byte-identical files, which guarantees 0 differing cells.
    """
    out = {"ref": str(ref_path), "got": str(got_path), "method": "streaming_sha256_byte_compare"}
    if not Path(ref_path).is_file() or not Path(got_path).is_file():
        out["error"] = "missing file"
        out["sha256_match"] = False
        return out
    out["ref_sha256"] = sha256_file(ref_path)
    out["got_sha256"] = sha256_file(got_path)
    out["ref_size"] = Path(ref_path).stat().st_size
    out["got_size"] = Path(got_path).stat().st_size
    out["sha256_match"] = out["ref_sha256"] == out["got_sha256"] and out["ref_size"] == out["got_size"]
    return out


def gate0_check(arm_dir):
    ref = find_ref_b0()
    res = {"gate": "Gate0_disabled_zero_regression_B0_off_vs_Run9_B0_sha256", "case_id": CASE_ID, "signer": SIGNER,
           "arm_dir": str(arm_dir), "reference_dir": str(ref) if ref else None, "files": {},
           "checked_at_taipei": now_taipei_iso()}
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
    ok = ok and trace_rows == 0
    res["gate0_pass"] = bool(ok)
    write_json_excl(Path(arm_dir) / "run10_gate0_result.json", res)
    return res


def run_single_arm(arm_id, core_info, parent_audit):
    a = ARMS[arm_id]
    arm_dir = OUT_BASE / ("%s_%s" % (a["prefix"], now_taipei_compact()))
    arm_dir.mkdir(parents=True, exist_ok=False)
    write_arm_pre_snapshots(arm_dir, core_info, arm_id, parent_audit)
    cmd = [str(LM25_PYTHON), os.path.abspath(__file__), "--_arm-driver", "--arm-id", arm_id,
           "--output-dir", str(arm_dir), "--root", str(ROOT)]
    env = os.environ.copy()
    env["PYTHONHASHSEED"] = str(a["seed"])
    env["PATH"] = parent_audit["sanitized_path"]
    env["RUN10_S1_ORIGINAL_PATH"] = parent_audit["original_path"]
    env["RUN10_S1_ROOT"] = str(ROOT)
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
            proof_ok = (bool(p.get("sha256_match")) and p.get("sha256") == COMM10S1_SHA and bool(p.get("has_locusNum_fix"))
                        and p.get("arm_id") == arm_id and p.get("lm25_bin_in_path") is False
                        and p.get("coupling_enable") == a["enable"] and p.get("coupling_use_ctp") == a["use_ctp"])
        except ValueError:
            proof_ok = False
    if rc == 0 and not proof_ok:
        rc = 4
    trace_ok = False
    meta_path = arm_dir / "coupling_trace_meta.json"
    if meta_path.is_file():
        try:
            m = json.loads(meta_path.read_text(encoding="utf-8"))
            if a["enable"] and a["use_ctp"]:
                trace_ok = m.get("n_trace_rows") == int(SIM_TIME) and m.get("f_ctp_all_finite") is True
            else:
                trace_ok = m.get("n_trace_rows") == 0
        except ValueError:
            trace_ok = False
    if rc == 0 and not trace_ok:
        rc = 7  # coupling_trace missing or inconsistent with the arm switches
    if a["intervention"] == "ctps2_kcat" and rc == 0 and not (arm_dir / "run10_ctps2_param_record.json").is_file():
        rc = 8
    timing = {
        "case_id": CASE_ID, "signer": SIGNER, "arm_id": arm_id, "arm_label": a["label"], "group": a["group"],
        "seed": a["seed"], "intervention": a["intervention"], "coupling_enable": a["enable"],
        "coupling_use_ctp": a["use_ctp"], "arm_dir": str(arm_dir),
        "start_taipei": t0_iso, "end_taipei": now_taipei_iso(), "elapsed_s": round(time.time() - t0, 3),
        "child_returncode": proc.returncode, "returncode": rc, "loaded_communicate_proof_ok": proof_ok,
        "coupling_trace_ok": trace_ok, "compilation_route": pyxbld_evidence(arm_dir), "cmd": cmd,
    }
    if arm_id == "B0_off":
        g = gate0_check(arm_dir)
        timing["gate0"] = g
        if rc == 0 and not g["gate0_pass"]:
            timing["returncode"] = 9
    write_json_excl(arm_dir / "runner_exitcode.json", timing)
    with open(str(arm_dir / "runner_exitcode.txt"), "x", encoding="utf-8") as fh:
        fh.write("%d\n" % timing["returncode"])
    timing["sealed_files"] = write_seal_sha256(arm_dir)
    print("[RUN10-S1] %s finished rc=%d proof_ok=%s trace_ok=%s dir=%s"
          % (arm_id, timing["returncode"], proof_ok, trace_ok, arm_dir), flush=True)
    return timing


def acquire_lock():
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"case_id": CASE_ID, "caller": "Andreeva", "pid": os.getpid(),
                          "started_taipei": now_taipei_iso(), "script": os.path.abspath(__file__)},
                         ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    fd = os.open(str(LOCK_PATH), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    try:
        os.write(fd, payload.encode("utf-8"))
    finally:
        os.close(fd)


def release_lock(owned):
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
    return {"files_ok": bool(files_ok), "gate0_reference_ok": bool(ref_ok),
            "gate0_reference_dir": str(ref) if ref else None,
            "lock_absent": bool(lock_absent), "lock_path": str(LOCK_PATH),
            "MemAvailable_MiB": mem, "mem_min_mib": float(MIN_MEM_AVAILABLE_MIB), "mem_ok": bool(mem_ok),
            "path_ok": bool(path_ok), "preflight_reasons": reasons,
            "preflight_ok": bool(files_ok and ref_ok and lock_absent and mem_ok and path_ok),
            "preflight_rc": rc, "core_files": core}


def plan():
    return [{"order": i, "arm_id": k, "arm_label": ARMS[k]["label"], "seed": ARMS[k]["seed"],
             "intervention": ARMS[k]["intervention"], "coupling_enable": ARMS[k]["enable"],
             "coupling_use_ctp": ARMS[k]["use_ctp"],
             "output_dir_pattern": str(OUT_BASE / (ARMS[k]["prefix"] + "_<YYYYmmdd_HHMMSS>")),
             "gate": "Gate 0: abort chain unless counts_1.csv, SA_1.csv and Flux_1.csv are byte-identical (streaming SHA-256) to Run 9 B0"
                     if k == "B0_off" else "runs only if all previous arms rc==0"}
            for i, k in enumerate(ORDER)]


def dry_run(parent_audit):
    pf = preflight_check(parent_audit)
    report = {"case_id": CASE_ID, "signer": SIGNER, "mode": "dry-run", "at_taipei": now_taipei_iso(),
              "root": str(ROOT), "arms_planned": ORDER, "plan": plan(), "path_audit": parent_audit}
    report.update(pf)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    return int(pf["preflight_rc"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--_internal-child" in argv:
        return _entry_internal_child(argv)
    if len(argv) >= 1 and argv[0] == "--_arm-driver":
        ap = argparse.ArgumentParser()
        ap.add_argument("--_arm-driver", action="store_true")
        ap.add_argument("--arm-id", required=True, choices=ORDER)
        ap.add_argument("--output-dir", required=True)
        ap.add_argument("--root", default=None)
        ns = ap.parse_args(argv)
        return _entry_arm_driver(ns.arm_id, ns.output_dir)

    parent_audit = apply_sanitized_path("parent")
    ap = argparse.ArgumentParser(description="Run 10 Stage 1 gated runner (B0_off Gate 0 -> B0_on -> B3_on -> A0_on)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--root", default=None, help="project root (default: RUN10_S1_ROOT / ALIFE_BOARD_ROOT, else repo root)")
    ns = ap.parse_args(argv)
    if ns.dry_run:
        return dry_run(parent_audit)

    pf = preflight_check(parent_audit)
    if not pf["preflight_ok"]:
        print(json.dumps(dict(pf, case_id=CASE_ID, signer=SIGNER, mode="preflight-before-execution",
                              at_taipei=now_taipei_iso(), arms_planned=ORDER),
                         ensure_ascii=False, sort_keys=True, indent=2))
        sys.stderr.write("ERROR: preflight failed: %s\n" % "; ".join(pf["preflight_reasons"]))
        return int(pf["preflight_rc"])
    core_info = dict((n, {"path": v["path"], "sha256": v["sha256"]}) for n, v in pf["core_files"].items())
    OUT_BASE.mkdir(parents=True, exist_ok=True)
    status_path = OUT_BASE / ("RUN10_STAGE1_STATUS_%s.json" % now_taipei_compact())
    status = {"case_id": CASE_ID, "signer": SIGNER, "started_taipei": now_taipei_iso(), "arms_planned": ORDER,
              "arms_done": [], "state": "starting", "lock_released": None,
              "runner_sha256": sha256_file(os.path.abspath(__file__)), "path_audit_parent_start": parent_audit}
    write_json_excl(status_path, status)
    owned = False
    overall_rc = 0
    try:
        acquire_lock()
        owned = True
        for arm_id in ORDER:
            mem = mem_available_mib()
            if mem is None or mem < MIN_MEM_AVAILABLE_MIB:
                status["arms_done"].append({"arm_id": arm_id, "skipped": True,
                                            "reason": "MemAvailable_MiB=%s < %d or unreadable" % (mem, MIN_MEM_AVAILABLE_MIB)})
                status["state"] = "stopped_low_memory_before_%s" % arm_id
                overall_rc = 5
                break
            status["state"] = "running_%s" % arm_id
            write_json_replace(status_path, status)
            res = run_single_arm(arm_id, core_info, parent_audit)
            res["MemAvailable_before_MiB"] = mem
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
