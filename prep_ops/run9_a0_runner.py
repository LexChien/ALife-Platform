#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run 9-A0 standalone runner (RUN9-A0-20261220-01) - one 7,200 s same-runner no-event control.

Signer: GrokBot ALife (Andreeva)
Written: 2026-12-20 12:44 Asia/Taipei (+0800)
Status: DRAFT for dual sign-off by GrokBot 李雅英 and Codex ALife. Not deployed, not launched.

Add-only companion of prep_ops/run9_suite_runner.py (SHA-256 dcd6260b...fb09), which is NOT modified.
Derived from that runner's conventions (controlled communicate_run8C.py load, proof, preflight v2,
HEAVY_JOB.lock O_EXCL, SEAL_SHA256.txt). Differences, all required for A0:
  - Only arm A0: seed 20261207, PYTHONHASHSEED=20261207, intervention "none", sim_time 7200,
    --rss-limit-mib 2560.0, communicate_run8C.py 59abfe4a...32126.
  - Output runs/wcm_run9_suite/run9_A0_control_7200_<YYYYmmdd_HHMMSS>; status in its own
    runs/wcm_run9_suite/RUN9_A0_STATUS_<YYYYmmdd_HHMMSS>.json. RUN9_SUITE_STATUS.json is never written.
  - Lock #1 (GrokBot 李雅英 2026-12-20 12:38 ruling): PATH is sanitized in the parent, the arm driver
    and the internal child by removing every component containing 'lm25/bin' or
    'wcm_run3_clean/envs/', so A0 takes the same pyximport compilation path as the Run 9 seven arms.
  - _cwd/programs/pyxbld/ inventory and PATH audit recorded at start and finish
    (run9_a0_pyxbld_audit.json, env_snapshot.txt, RUN9_A0_STATUS_<ts>.json).
  - Driver and internal child re-enter THIS file (own __file__), never run9_suite_runner.py.
Python 3.7 compatible; standard library only.
"""
from __future__ import print_function

import argparse
import datetime
import hashlib
import importlib.util
import json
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

CASE_ID = "RUN9-A0-20261220-01"
PARENT_CASE_ID = "RUN9-DESIGN-20261219-01"
SIGNER = "GrokBot ALife (Andreeva)"
WRITTEN_TAIPEI = "2026-12-20 12:44 Asia/Taipei"

ARM_ID = "A0"
ARM_PREFIX = "run9_A0_control_7200"
ARM_LABEL = "Run 9-A0 (seed 20261207, no-event control, pyximport PATH locked)"
GROUP = "A"
SEED = 20261207
INTERVENTION = "none"
PAIRED = "self (Group A same-runner control)"

BOARD_ROOT_DEFAULT = str(Path(os.environ.get("ALIFE_BOARD_ROOT") or Path(__file__).resolve().parent.parent))
RUN9_SEVEN_ARM_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin"
PATH_STRIP_MARKERS = ("lm25/bin", "wcm_run3_clean/envs/")

SIM_TIME = "7200"
RSS_LIMIT_MIB = "2560.0"
MIN_MEM_AVAILABLE_MIB = 3072
COMM8C_SHA = "59abfe4a38ce4869c1f034b5e3ba122dff10a801bf5955a3493241e175532126"

TAIPEI_TZ = datetime.timezone(datetime.timedelta(hours=8))


def _early_root(argv):
    for i, a in enumerate(argv):
        if a == "--root" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--root="):
            return a.split("=", 1)[1]
    return os.environ.get("RUN9_A0_ROOT") or os.environ.get("RUN9_SUITE_ROOT") or BOARD_ROOT_DEFAULT


ROOT = Path(_early_root(sys.argv[1:]))
os.environ["RUN9_A0_ROOT"] = str(ROOT)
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
}

LOCK_PATH = ROOT / "runs/HEAVY_JOB.lock"
OUT_BASE = ROOT / "runs/wcm_run9_suite"
SUITE_STATUS_FORBIDDEN = OUT_BASE / "RUN9_SUITE_STATUS.json"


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
    """Only for this runner's own RUN9_A0_STATUS_<ts>.json."""
    if Path(path).name.startswith("RUN9_SUITE_STATUS"):
        raise RuntimeError("refusing to write %s (owned by the seven-arm suite)" % path)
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
        with open(os.environ.get("RUN9_SUITE_MEMINFO_PATH", "/proc/meminfo"), "r") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


# ---------------------------------------------------------------------------
# Lock #1: PATH sanitization (pyximport path, same as Run 9 seven arms)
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


def path_audit(original_path, where):
    sanitized, removed = sanitize_path(original_path)
    cy = shutil.which("cython", path=sanitized) if sanitized else None
    return {
        "where": where,
        "original_path": original_path,
        "sanitized_path": sanitized,
        "removed_components": removed,
        "lm25_bin_in_path": bool(path_has_lm25(sanitized)),
        "cython_cli_on_sanitized_path": cy,
        "sanitized_equals_run9_seven_arm_path": sanitized == RUN9_SEVEN_ARM_PATH,
        "run9_seven_arm_path": RUN9_SEVEN_ARM_PATH,
        "at_taipei": now_taipei_iso(),
    }


def apply_sanitized_path(where):
    original = os.environ.get("RUN9_A0_ORIGINAL_PATH", os.environ.get("PATH", ""))
    os.environ["RUN9_A0_ORIGINAL_PATH"] = original
    audit = path_audit(original, where)
    os.environ["PATH"] = audit["sanitized_path"]
    audit["effective_path_after_apply"] = os.environ.get("PATH", "")
    return audit


def pyxbld_inventory(arm_dir, phase):
    base = Path(arm_dir) / "_cwd" / "programs" / "pyxbld"
    out = {"phase": phase, "path": str(base), "exists": base.is_dir(), "is_symlink": base.is_symlink(),
           "files": [], "n_files": 0, "at_taipei": now_taipei_iso()}
    if base.is_dir():
        for root_dir, dirs, files in os.walk(str(base)):
            dirs.sort()
            for fname in sorted(files):
                fp = Path(root_dir) / fname
                try:
                    st = fp.lstat()
                    rec = {"rel": fp.relative_to(base).as_posix(), "size": st.st_size,
                           "mtime_taipei": datetime.datetime.fromtimestamp(st.st_mtime, TAIPEI_TZ).strftime(
                               "%Y-%m-%dT%H:%M:%S+08:00"),
                           "is_symlink": fp.is_symlink(),
                           "sha256": sha256_file(fp) if fp.is_file() else None}
                except OSError as exc:
                    rec = {"rel": fp.relative_to(base).as_posix(), "error": str(exc)}
                out["files"].append(rec)
    out["n_files"] = len(out["files"])
    # Compilation-route evidence: pyximport builds into _cwd/programs/pyxbld; setup_tmp.py lives in _ode_cython_build_*.
    ode_dirs = sorted(p.name for p in Path(arm_dir).glob("_ode_cython_build_*"))
    out["ode_cython_build_dirs"] = ode_dirs
    out["setup_tmp_py_present"] = any((Path(arm_dir) / d / "setup_tmp.py").is_file() for d in ode_dirs)
    return out


# ---------------------------------------------------------------------------
# Child side: controlled communicate load, no intervention (A0 control)
# ---------------------------------------------------------------------------

def _load_communicate_run8c(arm_dir, child_audit):
    if "communicate" in sys.modules:
        raise RuntimeError("communicate already in sys.modules before controlled load; refusing silent fallback")
    target_path, expected_sha = CORE_FILES["communicate_run8C.py"]
    actual_sha = sha256_file(target_path)
    if actual_sha != expected_sha:
        raise RuntimeError("Child SHA-256 mismatch for %s: got %s expected %s" % (target_path, actual_sha, expected_sha))
    spec = importlib.util.spec_from_file_location("communicate", str(target_path))
    if spec is None or spec.loader is None:
        raise RuntimeError("Failed to build ModuleSpec for %s" % target_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["communicate"] = mod
    spec.loader.exec_module(mod)
    loaded_file = getattr(mod, "__file__", None)
    loaded_realpath = os.path.realpath(loaded_file) if loaded_file else None
    loaded_sha = sha256_file(loaded_realpath) if loaded_realpath else None
    with open(loaded_realpath, "r", encoding="utf-8") as fh:
        has_fix = "locusNum = locusTag.split('_')[1]" in fh.read()
    proof = {
        "case_id": CASE_ID, "signer": SIGNER, "timestamp_taipei": now_taipei_iso(),
        "arm_id": ARM_ID, "arm_label": ARM_LABEL, "group": GROUP, "seed": SEED,
        "intervention": INTERVENTION, "paired_control": PAIRED,
        "module_name": "communicate", "communicate___file__": loaded_file, "realpath": loaded_realpath,
        "sha256": loaded_sha, "expected_sha256": expected_sha, "sha256_match": (loaded_sha == expected_sha),
        "has_locusNum_fix": has_fix, "cwd": os.getcwd(), "pid": os.getpid(),
        "python_executable": sys.executable, "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED"),
        "PATH": os.environ.get("PATH", ""), "lm25_bin_in_path": bool(path_has_lm25(os.environ.get("PATH", ""))),
        "path_audit_internal_child": child_audit,
    }
    write_json_excl(Path(arm_dir) / "loaded_communicate_proof.json", proof)
    sys.stdout.write("[RUN9-A0] %s loaded communicate.__file__=%s sha256=%s has_locusNum_fix=%s\n"
                     % (ARM_ID, loaded_file, loaded_sha, has_fix))
    sys.stdout.flush()
    if loaded_sha != expected_sha or not has_fix:
        raise RuntimeError("loaded communicate is not communicate_run8C.py; aborting")
    return mod


def _record_no_intervention(arm_dir, communicate_mod):
    ledger_path = Path(arm_dir) / "run9_event_ledger.jsonl"
    append_jsonl(ledger_path, dict(kind="ledger_open", case_id=CASE_ID, arm_id=ARM_ID, arm_label=ARM_LABEL,
                                   intervention=INTERVENTION, seed=SEED,
                                   communicate_sha256=sha256_file(getattr(communicate_mod, "__file__")),
                                   written_at=now_taipei_iso()))
    write_json_excl(Path(arm_dir) / "run9_intervention_install.json", {
        "case_id": CASE_ID, "arm_id": ARM_ID, "intervention": INTERVENTION,
        "hookSolver_uses_loaded_communicate": None,
        "communicate_module_file": getattr(communicate_mod, "__file__", None),
        "installed_at_taipei": now_taipei_iso(),
    })


def _entry_internal_child(argv):
    import runpy
    child_audit = apply_sanitized_path("internal_child")
    if child_audit["lm25_bin_in_path"]:
        raise RuntimeError("PATH lock failed in internal child: %s" % child_audit)
    arm_dir = os.environ["RUN9_A0_ARM_DIR"]
    orig_run_path = runpy.run_path

    def wrapped_run_path(path, *a, **kw):
        mod = _load_communicate_run8c(arm_dir, child_audit)
        _record_no_intervention(arm_dir, mod)
        return orig_run_path(path, *a, **kw)

    runpy.run_path = wrapped_run_path
    sys.path.insert(0, str(HARNESS_DIR))
    import run_cmeode_seeded as seeded
    return seeded.main(argv)


def _entry_arm_driver(output_dir):
    driver_audit = apply_sanitized_path("arm_driver")
    if driver_audit["lm25_bin_in_path"]:
        raise RuntimeError("PATH lock failed in arm driver: %s" % driver_audit)
    os.environ["RUN9_A0_ARM_DIR"] = output_dir
    os.environ["PYTHONHASHSEED"] = str(SEED)
    sys.path.insert(0, str(HARNESS_DIR))
    import run_cmeode_seeded as seeded
    seeded.__file__ = os.path.abspath(__file__)
    return seeded.main([
        "--sim-time", SIM_TIME, "--seed", str(SEED), "--sim-type", "cme-ode",
        "--hook-interval", "1", "--output-interval", "1", "--rss-limit-mib", RSS_LIMIT_MIB,
        "--output-dir", output_dir, "--python", str(LM25_PYTHON),
    ])


# ---------------------------------------------------------------------------
# Parent side
# ---------------------------------------------------------------------------

def write_arm_pre_snapshots(arm_dir, core_info, parent_audit, start_pyxbld):
    try:
        pip_res = subprocess.run([str(LM25_PYTHON), "-m", "pip", "freeze"], stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, universal_newlines=True, check=False)
        pip_text = pip_res.stdout + (("\n# STDERR:\n" + pip_res.stderr) if pip_res.stderr else "")
    except OSError as exc:
        pip_text = "# pip freeze unavailable: %s\n" % exc
    with open(str(arm_dir / "pip_freeze.txt"), "x", encoding="utf-8") as fh:
        fh.write(pip_text)
    try:
        py_ver = subprocess.run([str(LM25_PYTHON), "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                universal_newlines=True, check=False).stdout.strip()
    except OSError as exc:
        py_ver = "unavailable: %s" % exc
    lines = [
        "case_id=%s" % CASE_ID, "signer=%s" % SIGNER, "arm_id=%s" % ARM_ID, "arm_label=%s" % ARM_LABEL,
        "group=%s" % GROUP, "intervention=%s" % INTERVENTION, "paired_control=%s" % PAIRED,
        "timestamp_taipei=%s" % now_taipei_iso(), "uname=%s" % " ".join(platform.uname()),
        "lm25_python=%s" % LM25_PYTHON, "lm25_python_version=%s" % py_ver,
        "PYTHONHASHSEED=%s" % SEED, "SEED=%s" % SEED, "SIM_TIME=%s" % SIM_TIME, "RSS_LIMIT_MIB=%s" % RSS_LIMIT_MIB,
        "runner=%s" % os.path.abspath(__file__), "runner_sha256=%s" % sha256_file(os.path.abspath(__file__)),
        "PATH=%s" % parent_audit["sanitized_path"], "LANG=%s" % os.environ.get("LANG", ""),
        "original_PATH=%s" % parent_audit["original_path"],
        "sanitized_path=%s" % parent_audit["sanitized_path"],
        "removed_PATH_components=%s" % json.dumps(parent_audit["removed_components"]),
        "lm25_bin_in_path=%s" % parent_audit["lm25_bin_in_path"],
        "cython_cli_on_sanitized_path=%s" % parent_audit["cython_cli_on_sanitized_path"],
        "sanitized_equals_run9_seven_arm_path=%s" % parent_audit["sanitized_equals_run9_seven_arm_path"],
        "pyxbld_start=%s" % json.dumps(start_pyxbld, ensure_ascii=False, sort_keys=True),
    ]
    with open(str(arm_dir / "env_snapshot.txt"), "x", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    sha_lines = ["%s  %s" % (core_info[n]["sha256"], core_info[n]["path"]) for n in sorted(core_info.keys())]
    with open(str(arm_dir / "input_sha256.txt"), "x", encoding="utf-8") as fh:
        fh.write("\n".join(sha_lines) + "\n")
    write_json_excl(arm_dir / "RUN9_ARM_LABEL.json", {
        "case_id": CASE_ID, "parent_case_id": PARENT_CASE_ID, "signer": SIGNER,
        "arm_id": ARM_ID, "arm_label": ARM_LABEL, "group": GROUP, "seed": SEED,
        "intervention": INTERVENTION, "paired_control": PAIRED, "sim_time_s": int(SIM_TIME),
        "communicate": "communicate_run8C.py", "communicate_sha256": COMM8C_SHA,
        "path_lock": "PATH without lm25/bin and without wcm_run3_clean/envs/ (pyximport, same as Run 9 seven arms)",
        "isolation_note": "Historical Run 7 Control is not a Run 9 control and is never merged.",
    })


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


def run_a0(core_info, parent_audit):
    arm_dir = OUT_BASE / ("%s_%s" % (ARM_PREFIX, now_taipei_compact()))
    arm_dir.mkdir(parents=True, exist_ok=False)
    start_pyxbld = pyxbld_inventory(arm_dir, "start")
    write_arm_pre_snapshots(arm_dir, core_info, parent_audit, start_pyxbld)
    cmd = [str(LM25_PYTHON), os.path.abspath(__file__), "--_arm-driver", "--output-dir", str(arm_dir)]
    env = os.environ.copy()
    env["PYTHONHASHSEED"] = str(SEED)
    env["PATH"] = parent_audit["sanitized_path"]
    env["RUN9_A0_ORIGINAL_PATH"] = parent_audit["original_path"]
    env["RUN9_A0_ROOT"] = str(ROOT)
    t0_iso, t0 = now_taipei_iso(), time.time()
    with open(str(arm_dir / "runner_stdout.log"), "x", encoding="utf-8") as fout, \
            open(str(arm_dir / "runner_stderr.log"), "x", encoding="utf-8") as ferr:
        proc = subprocess.run(cmd, stdout=fout, stderr=ferr, env=env, check=False)
    rc = proc.returncode
    proof_ok = False
    proof_path = arm_dir / "loaded_communicate_proof.json"
    child_path_ok = False
    if proof_path.is_file():
        try:
            p = json.loads(proof_path.read_text(encoding="utf-8"))
            proof_ok = (bool(p.get("sha256_match")) and p.get("sha256") == COMM8C_SHA and bool(p.get("has_locusNum_fix"))
                        and p.get("case_id") == CASE_ID and p.get("arm_id") == ARM_ID)
            child_path_ok = p.get("lm25_bin_in_path") is False
        except ValueError:
            proof_ok = False
    if rc == 0 and not proof_ok:
        rc = 4  # finished but module-load proof missing/invalid
    finish_pyxbld = pyxbld_inventory(arm_dir, "finish")
    stderr_text = ""
    try:
        stderr_text = (arm_dir / "runner_stderr.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    route = {
        "stderr_has_cython_module_not_found": "No module named 'Cython'" in stderr_text,
        "pyxbld_exists_at_finish": finish_pyxbld["exists"],
        "setup_tmp_py_present": finish_pyxbld["setup_tmp_py_present"],
    }
    route["pyximport_route_evidence"] = bool(finish_pyxbld["exists"] and route["stderr_has_cython_module_not_found"])
    audit = {
        "case_id": CASE_ID, "signer": SIGNER, "arm_id": ARM_ID, "arm_label": ARM_LABEL,
        "written_taipei": now_taipei_iso(),
        "path_audit_parent_start": parent_audit,
        "pyxbld_start": start_pyxbld, "pyxbld_finish": finish_pyxbld,
        "internal_child_lm25_bin_in_path_false": child_path_ok,
        "compilation_route": route,
        "lm25_bin_in_path": False if (not parent_audit["lm25_bin_in_path"] and child_path_ok) else True,
    }
    write_json_excl(arm_dir / "run9_a0_pyxbld_audit.json", audit)
    with open(str(arm_dir / "env_snapshot.txt"), "a", encoding="utf-8") as fh:
        fh.write("finish_timestamp_taipei=%s\n" % now_taipei_iso())
        fh.write("finish_PATH=%s\n" % os.environ.get("PATH", ""))
        fh.write("finish_lm25_bin_in_path=%s\n" % path_has_lm25(os.environ.get("PATH", "")))
        fh.write("pyxbld_finish=%s\n" % json.dumps(finish_pyxbld, ensure_ascii=False, sort_keys=True))
        fh.write("compilation_route=%s\n" % json.dumps(route, ensure_ascii=False, sort_keys=True))
    timing = {
        "case_id": CASE_ID, "signer": SIGNER, "arm_id": ARM_ID, "arm_label": ARM_LABEL, "group": GROUP,
        "seed": SEED, "intervention": INTERVENTION, "paired_control": PAIRED, "arm_dir": str(arm_dir),
        "start_taipei": t0_iso, "end_taipei": now_taipei_iso(), "elapsed_s": round(time.time() - t0, 3),
        "child_returncode": proc.returncode, "returncode": rc, "loaded_communicate_proof_ok": proof_ok,
        "cmd": cmd, "sanitized_path": parent_audit["sanitized_path"],
        "lm25_bin_in_path": audit["lm25_bin_in_path"], "compilation_route": route,
        "pyxbld_audit": str(arm_dir / "run9_a0_pyxbld_audit.json"),
    }
    write_json_excl(arm_dir / "runner_exitcode.json", timing)
    with open(str(arm_dir / "runner_exitcode.txt"), "x", encoding="utf-8") as fh:
        fh.write("%d\n" % rc)
    timing["sealed_files"] = write_seal_sha256(arm_dir)
    print("[RUN9-A0] %s (%s) finished rc=%d proof_ok=%s dir=%s" % (ARM_ID, ARM_LABEL, rc, proof_ok, arm_dir), flush=True)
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
    if not files_ok:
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
        "files_ok": bool(files_ok), "lock_absent": bool(lock_absent), "lock_exists": not lock_absent,
        "lock_path": str(LOCK_PATH), "mem_available_mib": mem, "MemAvailable_MiB": mem,
        "mem_min_mib": float(MIN_MEM_AVAILABLE_MIB), "mem_ok": bool(mem_ok), "path_ok": bool(path_ok),
        "preflight_reasons": reasons,
        "preflight_ok": bool(files_ok and lock_absent and mem_ok and path_ok),
        "preflight_rc": rc, "core_files": core,
    }


def plan_entry():
    out_pattern = str(OUT_BASE / (ARM_PREFIX + "_<YYYYmmdd_HHMMSS>"))
    return {
        "arm_id": ARM_ID, "arm_label": ARM_LABEL, "seed": SEED, "PYTHONHASHSEED": str(SEED),
        "intervention": INTERVENTION, "paired_control": PAIRED, "output_dir_pattern": out_pattern,
        "status_file_pattern": str(OUT_BASE / "RUN9_A0_STATUS_<YYYYmmdd_HHMMSS>.json"),
        "cmd": [str(LM25_PYTHON), os.path.abspath(__file__), "--_arm-driver", "--output-dir", out_pattern],
        "sim_args": {"--sim-time": SIM_TIME, "--seed": str(SEED), "--rss-limit-mib": RSS_LIMIT_MIB,
                     "--hook-interval": "1", "--output-interval": "1", "--sim-type": "cme-ode"},
        "communicate_run8C_sha256": COMM8C_SHA,
    }


def dry_run(parent_audit):
    pf = preflight_check(parent_audit)
    report = {"case_id": CASE_ID, "signer": SIGNER, "mode": "dry-run", "at_taipei": now_taipei_iso(),
              "root": str(ROOT), "arms_planned": [ARM_ID], "plan": [plan_entry()], "path_audit": parent_audit}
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
        ap.add_argument("--output-dir", required=True)
        ap.add_argument("--root", default=None)
        ns = ap.parse_args(argv)
        return _entry_arm_driver(ns.output_dir)

    parent_audit = apply_sanitized_path("parent")
    ap = argparse.ArgumentParser(description="Run 9-A0 standalone runner (1 x 7,200 s, PATH locked)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--root", default=None, help="project root (default: ALIFE_BOARD_ROOT from environment or .env, else the repo root containing prep_ops/)")
    ns = ap.parse_args(argv)

    if ns.dry_run:
        return dry_run(parent_audit)

    pf = preflight_check(parent_audit)
    if not pf["preflight_ok"]:
        pf_out = dict(pf, case_id=CASE_ID, signer=SIGNER, mode="preflight-before-execution",
                      at_taipei=now_taipei_iso(), root=str(ROOT), arms_planned=[ARM_ID], path_audit=parent_audit)
        print(json.dumps(pf_out, ensure_ascii=False, sort_keys=True, indent=2))
        sys.stderr.write("ERROR: preflight failed: %s\n" % "; ".join(pf["preflight_reasons"]))
        return int(pf["preflight_rc"])
    core_info = dict((n, {"path": v["path"], "sha256": v["sha256"], "match": True})
                     for n, v in pf["core_files"].items())
    OUT_BASE.mkdir(parents=True, exist_ok=True)
    ts = now_taipei_compact()
    status_path = OUT_BASE / ("RUN9_A0_STATUS_%s.json" % ts)
    status = {"case_id": CASE_ID, "signer": SIGNER, "arm_id": ARM_ID, "arm_label": ARM_LABEL,
              "started_taipei": now_taipei_iso(), "state": "starting", "lock_released": None,
              "runner_sha256": sha256_file(os.path.abspath(__file__)), "path_audit_parent_start": parent_audit,
              "suite_status_untouched": str(SUITE_STATUS_FORBIDDEN)}
    write_json_excl(status_path, status)

    owned = False
    overall_rc = 0
    try:
        acquire_lock()
        owned = True
        status["state"] = "running_A0"
        write_json_replace(status_path, status)
        res = run_a0(core_info, parent_audit)
        res["MemAvailable_before_MiB"] = pf["mem_available_mib"]
        status["result"] = res
        overall_rc = res["returncode"]
        status["state"] = "finished" if overall_rc == 0 else "finished_with_failure"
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
