#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run 9 A/B paired suite runner (RUN9-DESIGN-20261219-01) - 7 chained 7,200 s runs.

Signer: GrokBot ALife (Andreeva)
Written: 2026-12-19 Asia/Taipei (+0800)
Status: DRAFT for sign-off by GrokBot 李雅英 and Codex ALife. Not deployed, not launched.
v2 2026-12-19: preflight_ok = files_ok AND lock_absent AND mem_ok (Codex ALife 07:21 finding);
  dry-run and normal execution both refuse with rc 3 (files) / 4 (lock) / 5 (memory).

Decisions implemented:
  - Lex 2026-12-19 06:53 Asia/Taipei: Run 8-C (locusNum fix, communicate_run8C.py 59abfe4a...32126,
    seed 20261207, 7,200 s) is the official Run 9 control baseline. Historical Run 7 Control stays
    strictly isolated and is never used here.
  - Lex 2026-12-19 06:54 and 06:56 Asia/Taipei: Group A (seed 20261207) A1/A2/A3 paired with Run 8-C;
    Group B (seed 20261219) B0 new-seed control + B1/B2/B3 paired with B0. Chained order
    A1 -> A2 -> A3 -> B0 -> B1 -> B2 -> B3 on the board.

Every arm loads communicate_run8C.py under the module name 'communicate' (same trick as
prep_run8C/run8C_child.py and prep_ops/run9_precheck_60s_runner.py) and then installs the arm
intervention with the original mechanism:
  - ATP halving (A1, B1): prep_run7/event_effects.py AtpHalfToAdpPi + run7_hook_install.py
    (after_ode: hookSolver line 117 after, line 120 updateODEtoCME before), single event at t=3840 s.
  - Pi clamp (A2, B2): prep_run8/pi_clamp_effect.py PiClampToInitial(17.823999 mM) +
    run8_hook_install.py, every hook second including the endpoint second.
  - CTPS2 kcat x0.615 (A3, B3): prep_run8B/ctps2_scale_effect.py PdShim on rxns_ODE.pd at model build.
  - Control (B0): no intervention.
Official files are never modified. Python 3.7 compatible.
"""
from __future__ import print_function

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import platform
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

CASE_ID = "RUN9-DESIGN-20261219-01"
SIGNER = "GrokBot ALife (Andreeva)"

ROOT = Path(os.environ.get("RUN9_SUITE_ROOT") or os.environ.get("ALIFE_BOARD_ROOT") or Path(__file__).resolve().parent.parent)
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
COMM8C_SHA = CORE_FILES["communicate_run8C.py"][1]

LOCK_PATH = ROOT / "runs/HEAVY_JOB.lock"
OUT_BASE = ROOT / "runs/wcm_run9_suite"
SIM_TIME = "7200"
RSS_LIMIT_MIB = "2560.0"
MIN_MEM_AVAILABLE_MIB = 3072

SEED_A = 20261207
SEED_B = 20261219
ATP_EVENT_T = 3840
PI_TARGET_MM = 17.823999
CTPS2_SCALE = 0.615
NA = 6.022e23

# arm id -> (dir prefix, label, group, seed, intervention, paired control)
ARMS = {
    "A1": ("run9_A1_atp_halving_7200", "Run 9-A1 (seed 20261207, t=3840 s ATP halving)", "A", SEED_A, "atp_halving", "Run 8-C"),
    "A2": ("run9_A2_pi_clamp_7200", "Run 9-A2 (seed 20261207, Pi clamp 17.824 mM)", "A", SEED_A, "pi_clamp", "Run 8-C"),
    "A3": ("run9_A3_ctps2_kcat_7200", "Run 9-A3 (seed 20261207, CTPS2 kcat x0.615)", "A", SEED_A, "ctps2_kcat", "Run 8-C"),
    "B0": ("run9_B0_control_7200", "Run 9-B0 (seed 20261219, no-event control)", "B", SEED_B, "none", "self (Group B control)"),
    "B1": ("run9_B1_atp_halving_7200", "Run 9-B1 (seed 20261219, t=3840 s ATP halving)", "B", SEED_B, "atp_halving", "Run 9-B0"),
    "B2": ("run9_B2_pi_clamp_7200", "Run 9-B2 (seed 20261219, Pi clamp 17.824 mM)", "B", SEED_B, "pi_clamp", "Run 9-B0"),
    "B3": ("run9_B3_ctps2_kcat_7200", "Run 9-B3 (seed 20261219, CTPS2 kcat x0.615)", "B", SEED_B, "ctps2_kcat", "Run 9-B0"),
}
ORDER_ALL = ["A1", "A2", "A3", "B0", "B1", "B2", "B3"]
ALIASES = {"9-1": "A1", "9-2": "A2", "9-3": "A3"}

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


def write_json_excl(path, obj):
    with open(str(path), "x", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, sort_keys=True, indent=2)
        fh.write("\n")


def write_json_replace(path, obj):
    """Status file owned by this suite run: write temp then os.replace (never touches other files)."""
    tmp = Path(str(path) + ".tmp")
    with open(str(tmp), "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, sort_keys=True, indent=2)
        fh.write("\n")
    os.replace(str(tmp), str(path))


def append_jsonl(path, obj):
    with open(str(path), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")


def verify_core_files():
    results = {}
    for name in sorted(CORE_FILES.keys()):
        path, expected = CORE_FILES[name]
        if not path.is_file():
            raise RuntimeError("Missing core file: %s" % path)
        got = sha256_file(path)
        if got != expected:
            raise RuntimeError("SHA-256 mismatch for %s (%s): got %s, expected %s" % (name, path, got, expected))
        results[name] = {"path": str(path), "sha256": got, "match": True}
    return results


def mem_available_mib():
    # RUN9_SUITE_MEMINFO_PATH is a synthetic-test override only; default is /proc/meminfo.
    try:
        with open(os.environ.get("RUN9_SUITE_MEMINFO_PATH", "/proc/meminfo"), "r") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


# ---------------------------------------------------------------------------
# Interventions (faithful re-implementations of the historical mechanisms)
# ---------------------------------------------------------------------------

def _same_type(orig, value):
    try:
        return type(orig)(value)
    except (TypeError, ValueError):
        return value


def _num(v):
    return int(v) if float(v).is_integer() else float(v)


class AtpHalfToAdpPi(object):
    """run7 atp_half_to_adp_pi: ATP -> floor(ATP/2); removed added to ADP and to Pi (counts[...][-1])."""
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


class PiClampToInitial(object):
    """run8-A pi_clamp_to_initial: M_pi_c[-1] = round(17.823999 mM * NA * volume_L[-1] / 1000)."""
    name = "pi_clamp_to_initial"
    PI = "M_pi_c"

    def __init__(self, conc_mM=PI_TARGET_MM):
        self.conc_mM = float(conc_mM)
        self.cumulative_added = 0.0

    def apply(self, props):
        counts = props["counts"]
        vol = float(props["volume_L"][-1])
        pre = counts[self.PI][-1]
        tgt = int(round(self.conc_mM * NA * vol / 1000.0))
        counts[self.PI][-1] = _same_type(pre, tgt)
        added = tgt - float(pre)
        self.cumulative_added += added
        return dict(pre=_num(pre), post=tgt, added=added, cumulative_added=self.cumulative_added,
                    volume_L=vol, target_count=tgt)


IN_HOOK_ORDER = "after_117_before_120"
ENDPOINT_ORDER = "endpoint_after_301_before_flush"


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
            append_jsonl(ledger_path, dict(kind="apply", case_id=CASE_ID, effect_name=effect.name,
                                           event_id="run9_atp_half_t%d" % int(t_event),
                                           hook_time_s=state["time"],
                                           frame_time_s=float(props["time_second"][-1]),
                                           order_in_hook=order, pre=pre, post=post, result=res,
                                           state_changed=(pre != post), written_at=now_taipei_iso()))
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


def install_pi_clamp(solver_cls, communicate_mod, hook_cmeode_mod, ledger_path):
    effect = PiClampToInitial(PI_TARGET_MM)
    state = {"time": None, "in_hook": False, "last_frame": None, "applied": 0}
    orig_hook = solver_cls.hookSimulation
    orig_o2c = communicate_mod.updateODEtoCME
    orig_hcm = hook_cmeode_mod.hook_CMEODE

    def fire(props, order):
        frame = float(props["time_second"][-1])
        if state["last_frame"] is not None and frame == state["last_frame"]:
            return
        r = effect.apply(props)
        append_jsonl(ledger_path, dict(kind="apply", case_id=CASE_ID, effect_name=effect.name,
                                       event_id="pi_clamp_t%d" % int(round(frame)),
                                       hook_time_s=state["time"], frame_time_s=frame, order_in_hook=order,
                                       pre={"M_pi_c": r["pre"]}, post={"M_pi_c": r["post"]},
                                       volume_L=r["volume_L"], target_count=r["target_count"],
                                       added=r["added"], cumulative_added=r["cumulative_added"],
                                       written_at=now_taipei_iso()))
        state["last_frame"] = frame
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


CTPS2_SHEET = "Nucleotide"
CTPS2_REACTION = "CTPS2"
CTPS2_PARAM_TYPES = ("Substrate Catalytic Rate Constant", "Product Catalytic Rate Constant")
CTPS2_PARAMS_FILE = "kinetic_params.xlsx"


def _scaled(orig, scale):
    prod = float(orig) * float(scale)
    return repr(prod) if isinstance(orig, str) else prod


def scale_nucleotide_frame(df, scale=CTPS2_SCALE):
    for col in ("Reaction Name", "Parameter Type", "Value"):
        if col not in df.columns:
            raise ValueError("Nucleotide sheet lacks column %s" % col)
    new = df.copy(deep=True)
    pre, post, rows = {}, {}, {}
    for ptype in CTPS2_PARAM_TYPES:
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
    expected = sorted((rows[p], "Value") for p in CTPS2_PARAM_TYPES)
    ok = sorted(changed) == expected and len(df) == len(new)
    rec = dict(sheet=CTPS2_SHEET, reaction=CTPS2_REACTION, scale=float(scale), rows=rows,
               pre=dict((k, (v if isinstance(v, str) else repr(float(v)))) for k, v in pre.items()),
               post=dict((k, (v if isinstance(v, str) else repr(float(v)))) for k, v in post.items()),
               ratio=dict((k, float(post[k]) / float(pre[k])) for k in CTPS2_PARAM_TYPES),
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


def install_ctps2(rxns_ode_mod, arm_dir, ledger_path):
    state = {"calls": 0, "record_written": False}

    def on_apply(rec, xlsx_path, ncall):
        state["calls"] = ncall
        if ncall != 1:
            return
        full = dict(rec, case_id=CASE_ID, signer=SIGNER, xlsx_path=xlsx_path, xlsx_sha256=sha256_file(xlsx_path),
                    note="Run 9 CTPS2 arm: only the two CTPS2 Value cells change in memory; input files untouched")
        write_json_excl(Path(arm_dir) / "run9_ctps2_param_record.json", full)
        append_jsonl(ledger_path, dict(kind="apply", case_id=CASE_ID, effect_name="ctps2_kcat_x0p615",
                                       event_id="ctps2_x0p615", frame_time_s=0.0,
                                       order_in_hook="model_build_before_first_ode",
                                       pre=rec["pre"], post=rec["post"], ratio=rec["ratio"],
                                       n_changed_cells=rec["n_changed_cells"],
                                       only_expected_two_cells_changed=rec["only_expected_two_cells_changed"],
                                       written_at=now_taipei_iso()))
        state["record_written"] = True

    rxns_ode_mod.pd = _PdShim(rxns_ode_mod.pd, on_apply, CTPS2_SCALE)
    return state


# ---------------------------------------------------------------------------
# Child side: controlled communicate load + intervention install
# ---------------------------------------------------------------------------

def _load_communicate_run8c(arm_id, arm_dir):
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
    prefix, label, group, seed, intervention, paired = ARMS[arm_id]
    proof = {
        "case_id": CASE_ID, "signer": SIGNER, "timestamp_taipei": now_taipei_iso(),
        "arm_id": arm_id, "arm_label": label, "group": group, "seed": seed,
        "intervention": intervention, "paired_control": paired,
        "module_name": "communicate", "communicate___file__": loaded_file, "realpath": loaded_realpath,
        "sha256": loaded_sha, "expected_sha256": expected_sha, "sha256_match": (loaded_sha == expected_sha),
        "has_locusNum_fix": has_fix, "cwd": os.getcwd(), "pid": os.getpid(),
        "python_executable": sys.executable, "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED"),
    }
    write_json_excl(Path(arm_dir) / "loaded_communicate_proof.json", proof)
    sys.stdout.write("[RUN9-SUITE] %s loaded communicate.__file__=%s sha256=%s has_locusNum_fix=%s\n"
                     % (arm_id, loaded_file, loaded_sha, has_fix))
    sys.stdout.flush()
    if loaded_sha != expected_sha or not has_fix:
        raise RuntimeError("loaded communicate is not communicate_run8C.py; aborting")
    return mod


def _install_intervention(arm_id, arm_dir, communicate_mod):
    intervention = ARMS[arm_id][4]
    ledger_path = Path(arm_dir) / "run9_event_ledger.jsonl"
    append_jsonl(ledger_path, dict(kind="ledger_open", case_id=CASE_ID, arm_id=arm_id, arm_label=ARMS[arm_id][1],
                                   intervention=intervention, seed=ARMS[arm_id][3],
                                   communicate_sha256=sha256_file(getattr(communicate_mod, "__file__")),
                                   written_at=now_taipei_iso()))
    state = None
    if intervention == "atp_halving":
        import hookSolver_CMEODE
        import hook_CMEODE
        state = install_atp_event(hookSolver_CMEODE.MyOwnSolver, communicate_mod, hook_CMEODE, ledger_path)
    elif intervention == "pi_clamp":
        import hookSolver_CMEODE
        import hook_CMEODE
        state = install_pi_clamp(hookSolver_CMEODE.MyOwnSolver, communicate_mod, hook_CMEODE, ledger_path)
    elif intervention == "ctps2_kcat":
        import rxns_ODE
        state = install_ctps2(rxns_ODE, arm_dir, ledger_path)
    hooked_same = None
    if intervention in ("atp_halving", "pi_clamp"):
        import hookSolver_CMEODE as _hs
        hooked_same = (_hs.communicate is communicate_mod)
    write_json_excl(Path(arm_dir) / "run9_intervention_install.json", {
        "case_id": CASE_ID, "arm_id": arm_id, "intervention": intervention,
        "hookSolver_uses_loaded_communicate": hooked_same,
        "communicate_module_file": getattr(communicate_mod, "__file__", None),
        "installed_at_taipei": now_taipei_iso(),
    })
    return state


def _entry_internal_child(argv):
    import runpy
    arm_id = os.environ["RUN9_SUITE_ARM"]
    arm_dir = os.environ["RUN9_SUITE_ARM_DIR"]
    orig_run_path = runpy.run_path

    def wrapped_run_path(path, *a, **kw):
        mod = _load_communicate_run8c(arm_id, arm_dir)
        _install_intervention(arm_id, arm_dir, mod)
        return orig_run_path(path, *a, **kw)

    runpy.run_path = wrapped_run_path
    sys.path.insert(0, str(HARNESS_DIR))
    import run_cmeode_seeded as seeded
    return seeded.main(argv)


def _entry_arm_driver(arm_id, output_dir):
    seed = ARMS[arm_id][3]
    os.environ["RUN9_SUITE_ARM"] = arm_id
    os.environ["RUN9_SUITE_ARM_DIR"] = output_dir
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

def write_arm_pre_snapshots(arm_dir, core_info, arm_id):
    prefix, label, group, seed, intervention, paired = ARMS[arm_id]
    try:
        pip_res = subprocess.run([str(LM25_PYTHON), "-m", "pip", "freeze"], stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, universal_newlines=True, check=False)
        pip_text = pip_res.stdout + (("\n# STDERR:\n" + pip_res.stderr) if pip_res.stderr else "")
    except OSError as exc:
        pip_text = "# pip freeze unavailable: %s\n" % exc
    (arm_dir / "pip_freeze.txt").write_text(pip_text, encoding="utf-8")
    try:
        py_ver = subprocess.run([str(LM25_PYTHON), "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                universal_newlines=True, check=False).stdout.strip()
    except OSError as exc:
        py_ver = "unavailable: %s" % exc
    lines = [
        "case_id=%s" % CASE_ID, "arm_id=%s" % arm_id, "arm_label=%s" % label, "group=%s" % group,
        "intervention=%s" % intervention, "paired_control=%s" % paired,
        "timestamp_taipei=%s" % now_taipei_iso(), "uname=%s" % " ".join(platform.uname()),
        "lm25_python=%s" % LM25_PYTHON, "lm25_python_version=%s" % py_ver,
        "PYTHONHASHSEED=%s" % seed, "SEED=%s" % seed, "SIM_TIME=%s" % SIM_TIME, "RSS_LIMIT_MIB=%s" % RSS_LIMIT_MIB,
        "runner=%s" % os.path.abspath(__file__), "runner_sha256=%s" % sha256_file(os.path.abspath(__file__)),
        "PATH=%s" % os.environ.get("PATH", ""), "LANG=%s" % os.environ.get("LANG", ""),
    ]
    (arm_dir / "env_snapshot.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    sha_lines = ["%s  %s" % (core_info[n]["sha256"], core_info[n]["path"]) for n in sorted(core_info.keys())]
    (arm_dir / "input_sha256.txt").write_text("\n".join(sha_lines) + "\n", encoding="utf-8")
    write_json_excl(arm_dir / "RUN9_ARM_LABEL.json", {
        "case_id": CASE_ID, "arm_id": arm_id, "arm_label": label, "group": group, "seed": seed,
        "intervention": intervention, "paired_control": paired, "sim_time_s": int(SIM_TIME),
        "communicate": "communicate_run8C.py", "communicate_sha256": COMM8C_SHA,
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
    (arm_dir / "SEAL_SHA256.txt").write_text("\n".join("%s  %s" % (d, r) for r, d in entries) + "\n", encoding="utf-8")
    return len(entries)


def run_single_arm(arm_id, core_info):
    prefix, label, group, seed, intervention, paired = ARMS[arm_id]
    arm_dir = OUT_BASE / ("%s_%s" % (prefix, now_taipei_compact()))
    arm_dir.mkdir(parents=True, exist_ok=False)
    write_arm_pre_snapshots(arm_dir, core_info, arm_id)
    cmd = [str(LM25_PYTHON), os.path.abspath(__file__), "--_arm-driver", "--arm-id", arm_id,
           "--output-dir", str(arm_dir)]
    env = os.environ.copy()
    env["PYTHONHASHSEED"] = str(seed)
    t0_iso, t0 = now_taipei_iso(), time.time()
    with open(str(arm_dir / "runner_stdout.log"), "w", encoding="utf-8") as fout, \
            open(str(arm_dir / "runner_stderr.log"), "w", encoding="utf-8") as ferr:
        proc = subprocess.run(cmd, stdout=fout, stderr=ferr, env=env, check=False)
    rc = proc.returncode
    proof_ok = False
    proof_path = arm_dir / "loaded_communicate_proof.json"
    if proof_path.is_file():
        try:
            p = json.loads(proof_path.read_text(encoding="utf-8"))
            proof_ok = bool(p.get("sha256_match")) and p.get("sha256") == COMM8C_SHA and bool(p.get("has_locusNum_fix"))
        except ValueError:
            proof_ok = False
    if rc == 0 and not proof_ok:
        rc = 4  # finished but module-load proof missing/invalid
    timing = {
        "case_id": CASE_ID, "arm_id": arm_id, "arm_label": label, "group": group, "seed": seed,
        "intervention": intervention, "paired_control": paired, "arm_dir": str(arm_dir),
        "start_taipei": t0_iso, "end_taipei": now_taipei_iso(), "elapsed_s": round(time.time() - t0, 3),
        "child_returncode": proc.returncode, "returncode": rc, "loaded_communicate_proof_ok": proof_ok,
        "cmd": cmd,
    }
    write_json_excl(arm_dir / "runner_exitcode.json", timing)
    (arm_dir / "runner_exitcode.txt").write_text("%d\n" % rc, encoding="utf-8")
    timing["sealed_files"] = write_seal_sha256(arm_dir)
    print("[RUN9-SUITE] %s (%s) finished rc=%d proof_ok=%s dir=%s" % (arm_id, label, rc, proof_ok, arm_dir), flush=True)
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


def resolve_arms(sel):
    sel = ALIASES.get(sel, sel)
    if sel == "all":
        return list(ORDER_ALL)
    if sel == "A":
        return ["A1", "A2", "A3"]
    if sel == "B":
        return ["B0", "B1", "B2", "B3"]
    if sel in ARMS:
        return [sel]
    raise ValueError("unknown --arm %s" % sel)


RC_PREFLIGHT_FILES = 3
RC_PREFLIGHT_LOCK = 4
RC_PREFLIGHT_MEM = 5


def preflight_check():
    """v2 (Codex ALife 2026-12-19 07:21 finding): preflight_ok requires ALL THREE:
    files_ok (4 core files exist and match SHA-256), lock_absent (no runs/HEAVY_JOB.lock),
    mem_ok (MemAvailable readable and >= 3072 MiB). Used by --dry-run and normal execution."""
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
    if not files_ok:
        rc = RC_PREFLIGHT_FILES
    elif not lock_absent:
        rc = RC_PREFLIGHT_LOCK
    elif not mem_ok:
        rc = RC_PREFLIGHT_MEM
    else:
        rc = 0
    return {
        "files_ok": bool(files_ok),
        "lock_absent": bool(lock_absent),
        "lock_exists": not lock_absent,
        "lock_path": str(LOCK_PATH),
        "mem_available_mib": mem,
        "MemAvailable_MiB": mem,
        "mem_min_mib": float(MIN_MEM_AVAILABLE_MIB),
        "mem_ok": bool(mem_ok),
        "preflight_reasons": reasons,
        "preflight_ok": bool(files_ok and lock_absent and mem_ok),
        "preflight_rc": rc,
        "core_files": core,
    }


def dry_run(arms):
    pf = preflight_check()
    report = {"case_id": CASE_ID, "mode": "dry-run", "at_taipei": now_taipei_iso(), "root": str(ROOT),
              "arms_planned": arms, "plan": []}
    report.update(pf)
    for arm_id in arms:
        prefix, label, group, seed, intervention, paired = ARMS[arm_id]
        out_pattern = str(OUT_BASE / (prefix + "_<YYYYmmdd_HHMMSS>"))
        report["plan"].append({
            "arm_id": arm_id, "arm_label": label, "seed": seed, "PYTHONHASHSEED": str(seed),
            "intervention": intervention, "paired_control": paired, "output_dir_pattern": out_pattern,
            "cmd": [str(LM25_PYTHON), os.path.abspath(__file__), "--_arm-driver", "--arm-id", arm_id,
                    "--output-dir", out_pattern],
            "sim_args": {"--sim-time": SIM_TIME, "--seed": str(seed), "--rss-limit-mib": RSS_LIMIT_MIB,
                         "--hook-interval": "1", "--output-interval": "1"},
        })
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    return int(pf["preflight_rc"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--_internal-child" in argv:
        return _entry_internal_child(argv)
    if len(argv) >= 1 and argv[0] == "--_arm-driver":
        ap = argparse.ArgumentParser()
        ap.add_argument("--_arm-driver", action="store_true")
        ap.add_argument("--arm-id", required=True, choices=sorted(ARMS.keys()))
        ap.add_argument("--output-dir", required=True)
        ns = ap.parse_args(argv)
        return _entry_arm_driver(ns.arm_id, ns.output_dir)

    ap = argparse.ArgumentParser(description="Run 9 A/B paired suite runner (7 x 7,200 s)")
    ap.add_argument("--arm", default="all",
                    choices=["all", "A", "B", "A1", "A2", "A3", "B0", "B1", "B2", "B3", "9-1", "9-2", "9-3"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--continue-on-failure", action="store_true",
                    help="Keep chaining after a failed arm (default: stop the chain, record it).")
    ns = ap.parse_args(argv)
    arms = resolve_arms(ns.arm)

    if ns.dry_run:
        return dry_run(arms)

    pf = preflight_check()
    if not pf["preflight_ok"]:
        pf_out = dict(pf, case_id=CASE_ID, mode="preflight-before-execution", at_taipei=now_taipei_iso(),
                      root=str(ROOT), arms_planned=arms)
        print(json.dumps(pf_out, ensure_ascii=False, sort_keys=True, indent=2))
        sys.stderr.write("ERROR: preflight failed: %s\n" % "; ".join(pf["preflight_reasons"]))
        return int(pf["preflight_rc"])
    core_info = verify_core_files()
    OUT_BASE.mkdir(parents=True, exist_ok=True)
    suite_ts = now_taipei_compact()
    status_path = OUT_BASE / ("RUN9_SUITE_STATUS_%s.json" % suite_ts)
    status = {"case_id": CASE_ID, "signer": SIGNER, "suite_started_taipei": now_taipei_iso(),
              "selection": ns.arm, "arms_planned": arms, "arms_done": [], "state": "starting",
              "lock_released": None, "runner_sha256": sha256_file(os.path.abspath(__file__))}
    write_json_excl(status_path, status)

    owned = False
    overall_rc = 0
    try:
        acquire_lock()
        owned = True
        for arm_id in arms:
            mem = mem_available_mib()
            if mem is None or mem < MIN_MEM_AVAILABLE_MIB:
                status["arms_done"].append({"arm_id": arm_id, "skipped": True,
                                            "reason": "MemAvailable_MiB=%s < %d or unreadable" % (mem, MIN_MEM_AVAILABLE_MIB)})
                status["state"] = "stopped_low_memory_before_%s" % arm_id
                overall_rc = 5
                write_json_replace(status_path, status)
                break
            status["state"] = "running_%s" % arm_id
            write_json_replace(status_path, status)
            res = run_single_arm(arm_id, core_info)
            res["MemAvailable_before_MiB"] = mem
            status["arms_done"].append(res)
            write_json_replace(status_path, status)
            if res["returncode"] != 0:
                overall_rc = res["returncode"]
                if not ns.continue_on_failure:
                    status["state"] = "stopped_after_failure_%s" % arm_id
                    break
        else:
            status["state"] = "finished"
    except BaseException as exc:  # preserve the failure in status, then re-raise after cleanup
        overall_rc = overall_rc or 1
        status["state"] = "exception"
        status["exception"] = "%s: %s" % (type(exc).__name__, exc)
        raise
    finally:
        release_lock(owned)
        status["overall_rc"] = overall_rc
        status["lock_released"] = owned and not LOCK_PATH.exists()
        status["lock_exists_after_exit"] = LOCK_PATH.exists()
        status["suite_finished_taipei"] = now_taipei_iso()
        write_json_replace(status_path, status)
        latest = OUT_BASE / "RUN9_SUITE_STATUS.json"
        try:
            write_json_replace(latest, dict(status, status_file=str(status_path)))
        except OSError:
            pass
    print(json.dumps(status, ensure_ascii=False, sort_keys=True, indent=2), flush=True)
    return overall_rc


if __name__ == "__main__":
    sys.exit(main())
