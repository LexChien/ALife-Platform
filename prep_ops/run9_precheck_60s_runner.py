#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run 9 60-Second Controlled Isolation Pre-check Unified Runner (RUN9-PRECHECK60S-20261219-01).

Signer: GrokBot ALife (Andreeva)
Date: 2026-12-19 Asia/Taipei (+0800)
Approvals:
  - Lex (Owner): 2026-12-19 06:14 approved 60s test + 06:22 direct override ("直接通過")
  - GrokBot 李雅英 (ALife Coordinator): RUN9-PRECHECK60S-20261219-01_GrokBot_Yaying_APPROVAL_20261219_0616.md
    (SHA-256 cf30dd25c97f4b0c2ad159284e1e3663a62ee400661814cf619a159630ae092b)

Runs Arm A (official communicate.py) and Arm B (communicate_run8C.py) serially (60 s each)
through the exact same unified child entry, with zero run7 event hooks imported.
Python 3.7 compatible.
"""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import platform
import runpy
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

ROOT = Path(os.environ.get("ALIFE_BOARD_ROOT") or Path(__file__).resolve().parent.parent)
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
        "59abfe4a38ce4869c1f034b5e3ba122dff10a801bf5955a3493241e175532126",
    ),
}

LOCK_PATH = ROOT / "runs/HEAVY_JOB.lock"
OUT_BASE = ROOT / "runs/wcm_run9_precheck_60s"
SEED = "20261207"
SIM_TIME = "60"
RSS_LIMIT_MIB = "2560.0"

TAIPEI_TZ = datetime.timezone(datetime.timedelta(hours=8))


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


def verify_core_files():
    results = {}
    for name, (path, expected) in CORE_FILES.items():
        if not path.is_file():
            raise FileNotFoundError("Missing core file: %s" % path)
        got = sha256_file(path)
        if got != expected:
            raise RuntimeError(
                "SHA-256 mismatch for %s (%s): got %s, expected %s"
                % (name, path, got, expected)
            )
        results[name] = {"path": str(path), "sha256": got, "match": True}
    return results


def _load_communicate_for_child():
    comm_mode = os.environ["RUN9_PRECHECK_COMM_MODE"]
    arm_dir = Path(os.environ["RUN9_PRECHECK_ARM_DIR"])
    if "communicate" in sys.modules:
        raise RuntimeError(
            "communicate already in sys.modules before controlled load; refusing silent fallback"
        )
    if comm_mode == "official":
        target_path, expected_sha = CORE_FILES["communicate.py"]
    elif comm_mode == "run8c_locusnum":
        target_path, expected_sha = CORE_FILES["communicate_run8C.py"]
    else:
        raise ValueError("Unsupported RUN9_PRECHECK_COMM_MODE: %s" % comm_mode)

    actual_sha = sha256_file(target_path)
    if actual_sha != expected_sha:
        raise RuntimeError(
            "Child SHA-256 mismatch for %s: got %s expected %s"
            % (target_path, actual_sha, expected_sha)
        )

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
        src_text = fh.read()
    has_locusnum_fix = "locusNum = locusTag.split('_')[1]" in src_text

    proof = {
        "case_id": "RUN9-PRECHECK60S-20261219-01",
        "signer": "GrokBot ALife (Andreeva)",
        "timestamp_taipei": now_taipei_iso(),
        "comm_mode": comm_mode,
        "module_name": "communicate",
        "communicate___file__": loaded_file,
        "realpath": loaded_realpath,
        "sha256": loaded_sha,
        "expected_sha256": expected_sha,
        "sha256_match": (loaded_sha == expected_sha),
        "has_locusNum_fix": has_locusnum_fix,
        "cwd": os.getcwd(),
        "pid": os.getpid(),
        "python_executable": sys.executable,
        "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED"),
    }
    proof_path = arm_dir / "loaded_communicate_proof.json"
    with open(str(proof_path), "x", encoding="utf-8") as fh:
        json.dump(proof, fh, ensure_ascii=False, sort_keys=True, indent=2)
        fh.write("\n")

    sys.stdout.write(
        "[RUN9-PRECHECK60S] loaded communicate.__file__=%s sha256=%s has_locusNum_fix=%s\n"
        % (loaded_file, loaded_sha, has_locusnum_fix)
    )
    sys.stdout.flush()
    return mod


def _entry_internal_child(argv):
    orig_run_path = runpy.run_path

    def wrapped_run_path(path, *a, **kw):
        _load_communicate_for_child()
        return orig_run_path(path, *a, **kw)

    runpy.run_path = wrapped_run_path
    sys.path.insert(0, str(HARNESS_DIR))
    import run_cmeode_seeded as seeded
    return seeded.main(argv)


def _entry_arm_driver(comm_mode, output_dir):
    os.environ["RUN9_PRECHECK_COMM_MODE"] = comm_mode
    os.environ["RUN9_PRECHECK_ARM_DIR"] = output_dir
    os.environ["PYTHONHASHSEED"] = SEED
    sys.path.insert(0, str(HARNESS_DIR))
    import run_cmeode_seeded as seeded

    seeded.__file__ = os.path.abspath(__file__)
    seeded_argv = [
        "--sim-time", SIM_TIME,
        "--seed", SEED,
        "--sim-type", "cme-ode",
        "--hook-interval", "1",
        "--output-interval", "1",
        "--rss-limit-mib", RSS_LIMIT_MIB,
        "--output-dir", output_dir,
        "--python", str(LM25_PYTHON),
    ]
    return seeded.main(seeded_argv)


def write_arm_pre_snapshots(arm_dir, core_info, arm_name, comm_mode):
    pip_res = subprocess.run(
        [str(LM25_PYTHON), "-m", "pip", "freeze"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
        check=False,
    )
    (arm_dir / "pip_freeze.txt").write_text(
        pip_res.stdout + (("\n# STDERR:\n" + pip_res.stderr) if pip_res.stderr else ""),
        encoding="utf-8",
    )

    py_ver = subprocess.run(
        [str(LM25_PYTHON), "--version"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        check=False,
    ).stdout.strip()
    uname_str = " ".join(platform.uname())
    env_lines = [
        "case_id=RUN9-PRECHECK60S-20261219-01",
        "arm_name=%s" % arm_name,
        "comm_mode=%s" % comm_mode,
        "timestamp_taipei=%s" % now_taipei_iso(),
        "uname=%s" % uname_str,
        "lm25_python=%s" % LM25_PYTHON,
        "lm25_python_version=%s" % py_ver,
        "PYTHONHASHSEED=%s" % SEED,
        "SEED=%s" % SEED,
        "SIM_TIME=%s" % SIM_TIME,
        "RSS_LIMIT_MIB=%s" % RSS_LIMIT_MIB,
        "PATH=%s" % os.environ.get("PATH", ""),
        "LANG=%s" % os.environ.get("LANG", ""),
        "OMP_NUM_THREADS=%s" % os.environ.get("OMP_NUM_THREADS", ""),
        "OPENBLAS_NUM_THREADS=%s" % os.environ.get("OPENBLAS_NUM_THREADS", ""),
    ]
    (arm_dir / "env_snapshot.txt").write_text("\n".join(env_lines) + "\n", encoding="utf-8")

    sha_lines = []
    for name in sorted(core_info.keys()):
        item = core_info[name]
        sha_lines.append("%s  %s" % (item["sha256"], item["path"]))
    (arm_dir / "input_sha256.txt").write_text("\n".join(sha_lines) + "\n", encoding="utf-8")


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
    seal_lines = ["%s  %s" % (digest, rel) for rel, digest in entries]
    (arm_dir / "SEAL_SHA256.txt").write_text("\n".join(seal_lines) + "\n", encoding="utf-8")
    return len(entries)


def run_single_arm(arm_key, core_info):
    ts = now_taipei_compact()
    if arm_key == "armA_official":
        dir_name = "armA_official_comm_s%s_%s" % (SEED, ts)
        comm_mode = "official"
    elif arm_key == "armB_locusnum":
        dir_name = "armB_locusnum_fix_s%s_%s" % (SEED, ts)
        comm_mode = "run8c_locusnum"
    else:
        raise ValueError("Unknown arm_key: %s" % arm_key)

    arm_dir = OUT_BASE / dir_name
    arm_dir.mkdir(parents=True, exist_ok=False)
    write_arm_pre_snapshots(arm_dir, core_info, arm_key, comm_mode)

    cmd = [
        str(LM25_PYTHON),
        os.path.abspath(__file__),
        "--_arm-driver",
        "--comm-mode", comm_mode,
        "--output-dir", str(arm_dir),
    ]
    env = os.environ.copy()
    env["PYTHONHASHSEED"] = SEED

    t0_iso = now_taipei_iso()
    t0 = time.monotonic()
    stdout_path = arm_dir / "runner_stdout.log"
    stderr_path = arm_dir / "runner_stderr.log"
    with open(str(stdout_path), "w", encoding="utf-8") as fout, open(
        str(stderr_path), "w", encoding="utf-8"
    ) as ferr:
        proc = subprocess.run(cmd, stdout=fout, stderr=ferr, env=env, check=False)
    elapsed_s = round(time.monotonic() - t0, 3)
    t1_iso = now_taipei_iso()

    (arm_dir / "runner_exitcode.txt").write_text("%d\n" % proc.returncode, encoding="utf-8")
    timing = {
        "arm_key": arm_key,
        "comm_mode": comm_mode,
        "arm_dir": str(arm_dir),
        "start_taipei": t0_iso,
        "end_taipei": t1_iso,
        "elapsed_s": elapsed_s,
        "returncode": proc.returncode,
    }
    (arm_dir / "runner_timing.json").write_text(
        json.dumps(timing, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )

    sealed_count = write_seal_sha256(arm_dir)
    timing["sealed_files"] = sealed_count
    print(
        "[RUN9-PRECHECK60S] %s finished: rc=%d elapsed_s=%.3f sealed_files=%d dir=%s"
        % (arm_key, proc.returncode, elapsed_s, sealed_count, arm_dir),
        flush=True,
    )
    return timing


def acquire_lock():
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        {
            "case_id": "RUN9-PRECHECK60S-20261219-01",
            "caller": "Andreeva",
            "pid": os.getpid(),
            "started_taipei": now_taipei_iso(),
            "script": os.path.abspath(__file__),
        },
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
    ) + "\n"
    fd = os.open(str(LOCK_PATH), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    try:
        os.write(fd, payload.encode("utf-8"))
    finally:
        os.close(fd)


def release_lock():
    try:
        os.unlink(str(LOCK_PATH))
    except FileNotFoundError:
        pass


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--_internal-child" in argv:
        return _entry_internal_child(argv)

    if len(argv) >= 1 and argv[0] == "--_arm-driver":
        ap = argparse.ArgumentParser()
        ap.add_argument("--_arm-driver", action="store_true")
        ap.add_argument("--comm-mode", required=True, choices=["official", "run8c_locusnum"])
        ap.add_argument("--output-dir", required=True)
        ns = ap.parse_args(argv)
        return _entry_arm_driver(ns.comm_mode, ns.output_dir)

    ap = argparse.ArgumentParser(description="Run 9 60s Controlled Isolation Pre-check Runner")
    ap.add_argument(
        "--arm",
        default="both",
        choices=["armA_official", "armB_locusnum", "both"],
        help="Which arm(s) to run serially (default: both).",
    )
    ns = ap.parse_args(argv)

    if LOCK_PATH.exists():
        sys.stderr.write("ERROR: %s already exists; aborting.\n" % LOCK_PATH)
        return 2

    core_info = verify_core_files()
    OUT_BASE.mkdir(parents=True, exist_ok=True)

    lock_acquired = False
    results = []
    overall_rc = 0
    try:
        acquire_lock()
        lock_acquired = True
        arms = ["armA_official", "armB_locusnum"] if ns.arm == "both" else [ns.arm]
        for arm_key in arms:
            res = run_single_arm(arm_key, core_info)
            results.append(res)
            if res["returncode"] != 0:
                overall_rc = res["returncode"]
                break
    finally:
        if lock_acquired:
            release_lock()

    summary = {
        "case_id": "RUN9-PRECHECK60S-20261219-01",
        "finished_taipei": now_taipei_iso(),
        "overall_rc": overall_rc,
        "lock_exists_after_exit": LOCK_PATH.exists(),
        "arms": results,
    }
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2), flush=True)
    return overall_rc


if __name__ == "__main__":
    sys.exit(main())

