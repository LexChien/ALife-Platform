#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline unit tests + open-loop curvature for Run 10 Stage 2 Option B.

Signer: GrokBot ALife (Andreeva)
Written: 2026-12-24 Asia/Taipei
Case: RUN10-STAGE2-CAL-20261224-01

Mac-only. Never touches the board. Never modifies original Stage 2 artifacts.
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import math
import os
import py_compile
import subprocess
import sys
import tempfile
from pathlib import Path

CASE_ID = "RUN10-STAGE2-CAL-20261224-01"
SIGNER = "GrokBot ALife (Andreeva)"
ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "log/2026-12-24/run10_stage2_cal_prep"
OUT_JSON = OUT_DIR / "run10_stage2_cal_offline_unit_tests.json"

COMM_CAL = ROOT / "third_party/wcm/full/prep_run10_stage2/communicate_run10_stage2_cal.py"
COMM_ORIG = ROOT / "third_party/wcm/full/prep_run10_stage2/communicate_run10_stage2.py"
RUNNER = ROOT / "prep_ops/run10_stage2_cal_runner.py"
VERIFY = ROOT / "prep_ops/verify_run10_stage2_cal_g2.py"
RUNNER_ORIG = ROOT / "prep_ops/run10_stage2_runner.py"
VERIFY_ORIG = ROOT / "prep_ops/verify_run10_stage2_g2.py"

EXPECTED_ORIG_COMM = "f5844e482d3a9ecdc7cbb4f012e58c04da0c4c320679e73c0f5d8c1a375a2e0b"
EXPECTED_ORIG_RUNNER = "95df286f5ded5148f321eeb149829f98cd90ac2f78940e4e9e2b68ea060a74da"
EXPECTED_ORIG_VERIFY = "969af340c1f431661e30cea06174ec8cb8cb35fdd102219698751441dd1f3de5"

EC_GRID = [0.45, 0.50, 0.52, 0.55, 0.58, 0.60, 0.629, 0.65, 0.70, 0.75, 0.80]
CANDS = [
    ("orig_k058_n8", 0.58, 8.0, 0.75),
    ("C1_k052_n6", 0.52, 6.0, 0.75),
    ("C2_k050_n6", 0.50, 6.0, 0.75),
    ("C3_k055_n6", 0.55, 6.0, 0.75),
]
S2_B0_OFF = ROOT / "runs/wcm_run10_stage2/run10_S2_B0_off_7200_20261222_125427"
S2_B0_EC = ROOT / "runs/wcm_run10_stage2/run10_S2_B0_ec_7200_20261222_202823"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            c = f.read(1 << 20)
            if not c:
                break
            h.update(c)
    return h.hexdigest()


def hill_f_ec(ec, k, n, ec_ref):
    ec = min(1.0, max(0.0, float(ec)))
    kn = k ** n
    ecn = ec ** n
    refn = ec_ref ** n
    num = ecn / (kn + ecn)
    den = refn / (kn + refn)
    return min(1.0, max(0.0, num / den))


def rate_limit(f_target, f_prev, max_df=0.02):
    if f_prev is None:
        f = f_target
    else:
        f = min(max(f_target, f_prev - max_df), f_prev + max_df)
    return min(1.0, max(0.0, f))


def load_module_cal(k=None, n=None, ec_ref=None, cal_tag=None):
    # Isolate env for import
    env_keys = ["ALIFE_RUN10_K_EC", "ALIFE_RUN10_N_EC", "ALIFE_RUN10_EC_REF", "ALIFE_RUN10_CAL_TAG"]
    saved = {k_: os.environ.get(k_) for k_ in env_keys}
    try:
        for k_ in env_keys:
            os.environ.pop(k_, None)
        if k is not None:
            os.environ["ALIFE_RUN10_K_EC"] = str(k)
        if n is not None:
            os.environ["ALIFE_RUN10_N_EC"] = str(n)
        if ec_ref is not None:
            os.environ["ALIFE_RUN10_EC_REF"] = str(ec_ref)
        if cal_tag is not None:
            os.environ["ALIFE_RUN10_CAL_TAG"] = str(cal_tag)
        # Unique module name each time so re-import picks new env
        name = "communicate_cal_test_%s" % hashlib.md5(
            ("%s|%s|%s|%s" % (k, n, ec_ref, cal_tag)).encode()
        ).hexdigest()[:8]
        # Provide stub initiation so import of communicate succeeds without full WCM stack.
        # The cal module imports initiation as IC at top level; we only need math helpers here.
        # Instead of full import, exec only the coupling helpers by compiling a stripped loader.
        spec = importlib.util.spec_from_file_location(name, str(COMM_CAL))
        # Pre-insert a fake initiation module
        import types
        fake_ic = types.ModuleType("initiation")
        fake_ic.getMPCounts = lambda sim_properties: (0, 0, 0, 0, 0)
        sys.modules["initiation"] = fake_ic
        # numpy/h5py may be present; if not, stub
        if "numpy" not in sys.modules:
            try:
                import numpy  # noqa: F401
            except ImportError:
                fake_np = types.ModuleType("numpy")
                fake_np.sqrt = math.sqrt
                fake_np.pi = math.pi
                sys.modules["numpy"] = fake_np
        if "h5py" not in sys.modules:
            try:
                import h5py  # noqa: F401
            except ImportError:
                sys.modules["h5py"] = types.ModuleType("h5py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        if k is not None:
            mod.set_coupling_params(k_ec=k, n_ec=n, ec_ref=ec_ref or 0.75, cal_tag=cal_tag or "test")
        return mod
    finally:
        for k_, v in saved.items():
            if v is None:
                os.environ.pop(k_, None)
            else:
                os.environ[k_] = v


def ma60(series):
    out = []
    hist = []
    for x in series:
        hist.append(x)
        if len(hist) > 60:
            del hist[0]
        out.append(sum(hist) / len(hist))
    return out


def open_loop_on_ec_series(ec_raw, k, n, ec_ref):
    ec_ma = ma60(ec_raw)
    f_prev = None
    f_series = []
    for e in ec_ma:
        ft = hill_f_ec(e, k, n, ec_ref)
        f = rate_limit(ft, f_prev)
        f_series.append(f)
        f_prev = f
    late = f_series[5999:] if len(f_series) >= 6000 else f_series
    mean_late = sum(late) / len(late) if late else 0.0
    var_late = sum((x - mean_late) ** 2 for x in late) / len(late) if late else 0.0
    dfs = [f_series[i] - f_series[i - 1] for i in range(1, len(f_series))]
    tv = sum(abs(d) for d in dfs) if dfs else 0.0
    # estimated integral scaling = mean of f over trajectory
    return {
        "f_ec_min": min(f_series) if f_series else None,
        "f_ec_mean": (sum(f_series) / len(f_series)) if f_series else None,
        "late_std_6000_7200": math.sqrt(var_late),
        "TV": tv,
        "integral_scaling_mean_f": (sum(f_series) / len(f_series)) if f_series else None,
        "ec_ma_min": min(ec_ma) if ec_ma else None,
        "ec_raw_min": min(ec_raw) if ec_raw else None,
    }


def load_ec_from_counts(arm_dir: Path):
    counts = {}
    with (arm_dir / "counts_1.csv").open(newline="") as f:
        r = csv.reader(f)
        next(r)
        for row in r:
            if row and row[0] in ("M_atp_c", "M_adp_c", "M_amp_c"):
                counts[row[0]] = [float(x) for x in row[1:]]
    n = len(counts["M_atp_c"])
    ec = []
    for i in range(n):
        atp, adp, amp = counts["M_atp_c"][i], counts["M_adp_c"][i], counts["M_amp_c"][i]
        pool = atp + adp + amp
        ec.append((atp + 0.5 * adp) / pool if pool > 0 else float("nan"))
    return ec


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "case_id": CASE_ID,
        "signer": SIGNER,
        "written_taipei": "2026-12-24 Asia/Taipei",
        "tests": {},
        "pass": True,
    }

    # 1) syntax / import
    compile_ok = True
    compile_errs = []
    for p in (COMM_CAL, RUNNER, VERIFY):
        try:
            py_compile.compile(str(p), doraise=True)
        except Exception as exc:
            compile_ok = False
            compile_errs.append("%s: %s" % (p.name, exc))
    report["tests"]["py_compile"] = {"pass": compile_ok, "errors": compile_errs}
    report["pass"] = report["pass"] and compile_ok

    # originals untouched
    orig = {
        "communicate_run10_stage2.py": {
            "sha256": sha256_file(COMM_ORIG),
            "expected": EXPECTED_ORIG_COMM,
            "match": sha256_file(COMM_ORIG) == EXPECTED_ORIG_COMM,
        },
        "run10_stage2_runner.py": {
            "sha256": sha256_file(RUNNER_ORIG),
            "expected": EXPECTED_ORIG_RUNNER,
            "match": sha256_file(RUNNER_ORIG) == EXPECTED_ORIG_RUNNER,
        },
        "verify_run10_stage2_g2.py": {
            "sha256": sha256_file(VERIFY_ORIG),
            "expected": EXPECTED_ORIG_VERIFY,
            "match": sha256_file(VERIFY_ORIG) == EXPECTED_ORIG_VERIFY,
        },
    }
    report["tests"]["originals_untouched"] = {
        "pass": all(v["match"] for v in orig.values()),
        "files": orig,
    }
    report["pass"] = report["pass"] and report["tests"]["originals_untouched"]["pass"]

    # 2) Hill math + parameterization via module
    hill_tests = []
    hill_ok = True
    for tag, k, n, ec_ref in CANDS:
        mod = load_module_cal(k=k, n=n, ec_ref=ec_ref, cal_tag=tag)
        params = mod.get_effective_coupling_params()
        f_ref = mod.coupling_f_ec_target(ec_ref)
        # rate limit first step
        f1 = mod.coupling_rate_limit(0.5, None)
        f2 = mod.coupling_rate_limit(1.0, 0.5)  # +0.5 requested -> capped +0.02
        f3 = mod.coupling_rate_limit(0.0, 0.5)  # -0.5 requested -> capped -0.02
        # product
        f_total = 0.8 * 0.7
        row = {
            "tag": tag,
            "params": params,
            "f_ec_at_ec_ref": f_ref,
            "f_ec_at_ec_ref_is_1": abs(f_ref - 1.0) < 1e-12,
            "rate_limit_first": f1,
            "rate_limit_up_capped": abs(f2 - 0.52) < 1e-12,
            "rate_limit_down_capped": abs(f3 - 0.48) < 1e-12,
            "f_total_product_demo": abs(f_total - 0.56) < 1e-12,
            "validate_rejects_nonpositive": False,
        }
        try:
            mod.set_coupling_params(k_ec=0.0, n_ec=6, ec_ref=0.75)
        except ValueError:
            row["validate_rejects_nonpositive"] = True
        # restore
        mod.set_coupling_params(k_ec=k, n_ec=n, ec_ref=ec_ref, cal_tag=tag)
        ok = (
            row["f_ec_at_ec_ref_is_1"]
            and row["rate_limit_up_capped"]
            and row["rate_limit_down_capped"]
            and row["validate_rejects_nonpositive"]
            and abs(params["k_ec"] - k) < 1e-12
            and abs(params["n_ec"] - n) < 1e-12
        )
        row["pass"] = ok
        hill_ok = hill_ok and ok
        # curvature on fixed grid
        row["grid_f_ec"] = {str(ec): hill_f_ec(ec, k, n, ec_ref) for ec in EC_GRID}
        hill_tests.append(row)
    report["tests"]["hill_math"] = {"pass": hill_ok, "rows": hill_tests}
    report["pass"] = report["pass"] and hill_ok

    # Open-loop curvature table: grid + trajectories
    ec_off = load_ec_from_counts(S2_B0_OFF)
    ec_ec = load_ec_from_counts(S2_B0_EC)
    curvature = {"grid": {}, "B0_off_trajectory": {}, "B0_ec_trajectory": {}}
    for tag, k, n, ec_ref in CANDS:
        curvature["grid"][tag] = {str(ec): hill_f_ec(ec, k, n, ec_ref) for ec in EC_GRID}
        curvature["B0_off_trajectory"][tag] = open_loop_on_ec_series(ec_off, k, n, ec_ref)
        curvature["B0_ec_trajectory"][tag] = open_loop_on_ec_series(ec_ec, k, n, ec_ref)
    # key numbers at EC=0.629
    key_at_0629 = {tag: curvature["grid"][tag]["0.629"] for tag, *_ in CANDS}
    report["tests"]["open_loop_curvature"] = {
        "pass": True,
        "key_f_ec_at_0_629": key_at_0629,
        "curvature": curvature,
        "notes": (
            "Open-loop only: applies Hill+rate-limit on recorded EC trajectories; "
            "does not re-simulate closed-loop feedback."
        ),
    }

    # 3) Gate 0 off-mode: coupling disabled -> no trace / scaling bypassed
    mod = load_module_cal(k=0.52, n=6, ec_ref=0.75, cal_tag="off_mode_test")
    # coupling_active_modes with enable False
    use_ctp, use_ec = mod.coupling_active_modes({})
    off_ok = (use_ctp is False and use_ec is False)
    # updateSA path: without enable switch, should not create coupling_trace
    # Build minimal sim_properties stub
    sim = {
        "counts": {
            "M_clpn_c": [0], "M_chsterol_c": [0], "M_sm_c": [0], "M_pc_c": [0],
            "M_pg_c": [0], "M_galfur12dgr_c": [0], "M_12dgr_c": [0], "M_pa_c": [0],
            "M_cdpdag_c": [0],
            "M_atp_c": [1000], "M_adp_c": [100], "M_amp_c": [10], "M_ctp_c": [500],
        },
        "SA": {"SA_lipid": [1000], "SA_ptn": [0], "SA_nm2": [1000], "SA_m2": [1000 / 1e18]},
        "volume_L": [1e-15],
        "avg_MP_area": 0.0,
        "division_started": [],
        "time_second": [0],
    }
    # Populate lipid counts so lipidSA changes
    for lipid in ("M_clpn_c", "M_pc_c", "M_pg_c"):
        sim["counts"][lipid] = [100]
    mod.updateSA(sim)
    off_ok = off_ok and ("coupling_trace" not in sim)
    # With enable but no sub-switch still False via active_modes
    sim2 = dict(sim)
    sim2["SA"] = {k: list(v) for k, v in sim["SA"].items()}
    sim2["counts"] = {k: list(v) for k, v in sim["counts"].items()}
    sim2["volume_L"] = list(sim["volume_L"])
    sim2["division_started"] = []
    sim2["enable_volume_metabolism_coupling"] = False
    mod.updateSA(sim2)
    off_ok = off_ok and ("coupling_trace" not in sim2)
    report["tests"]["gate0_off_mode"] = {
        "pass": off_ok,
        "active_modes_default": [use_ctp, use_ec],
        "trace_absent_when_disabled": "coupling_trace" not in sim and "coupling_trace" not in sim2,
    }
    report["pass"] = report["pass"] and off_ok

    # 4) Runner dry-run B1 / B2
    dry = {}
    for args, key in (
        (["--dry-run", "--phase", "B1"], "B1"),
        (["--dry-run", "--phase", "B2", "--k-ec", "0.52", "--n-ec", "6", "--cal-tag", "C1_k052_n6"], "B2"),
    ):
        proc = subprocess.run(
            [sys.executable, str(RUNNER), *args],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        ok = proc.returncode == 0
        payload = None
        try:
            payload = json.loads(proc.stdout)
        except Exception:
            ok = False
        checks = {}
        if payload:
            checks["out_base_endswith_cal"] = str(payload.get("out_base", "")).replace("\\", "/").endswith(
                "runs/wcm_run10_stage2_cal"
            )
            plan = payload.get("plan") or []
            checks["arm_order"] = [r["arm_id"] for r in plan]
            if key == "B1":
                checks["expected_order"] = ["C1_B0_ec", "C2_B0_ec", "C3_B0_ec"]
                checks["order_ok"] = checks["arm_order"] == checks["expected_order"]
            else:
                checks["expected_order"] = ["B0_off", "B1_ec", "A0_ec", "B3_ec_ctp"]
                checks["order_ok"] = checks["arm_order"] == checks["expected_order"]
                checks["k_ec"] = payload.get("k_ec")
                checks["n_ec"] = payload.get("n_ec")
            checks["uses_MyOwnSolver"] = payload.get("uses_MyOwnSolver") is True
            checks["WCM_CMEODE_Hook_import_deferred"] = payload.get("WCM_CMEODE_Hook_import_deferred") is True
            # Static source checks (no module-level WCM import)
            src = RUNNER.read_text(encoding="utf-8")
            checks["no_module_level_WCM_import"] = (
                "import WCM_CMEODE_Hook" not in src.split("def ")[0]
                and "WCM_CMEODE_Hook_import_deferred" in src
            )
            checks["mentions_MyOwnSolver"] = "hookSolver_CMEODE.MyOwnSolver" in src
            ok = ok and checks["out_base_endswith_cal"] and checks["order_ok"] and checks["uses_MyOwnSolver"]
            ok = ok and checks["WCM_CMEODE_Hook_import_deferred"] and checks["no_module_level_WCM_import"]
        dry[key] = {
            "pass": ok,
            "returncode": proc.returncode,
            "stderr_tail": (proc.stderr or "")[-500:],
            "checks": checks,
        }
        report["pass"] = report["pass"] and ok
    report["tests"]["runner_dry_run"] = dry

    # File SHAs for new artifacts
    report["new_files"] = {
        "communicate_run10_stage2_cal.py": sha256_file(COMM_CAL),
        "run10_stage2_cal_runner.py": sha256_file(RUNNER),
        "verify_run10_stage2_cal_g2.py": sha256_file(VERIFY),
    }

    OUT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("WROTE", OUT_JSON.as_posix())
    print("PASS", report["pass"])
    print("KEY_F_EC_AT_0.629", json.dumps(key_at_0629, indent=2))
    print("B0_OFF_TRAJ_SUMMARY")
    for tag, *_ in CANDS:
        s = curvature["B0_off_trajectory"][tag]
        print(tag, "f_min", round(s["f_ec_min"], 6), "mean_f", round(s["f_ec_mean"], 6),
              "late_std", round(s["late_std_6000_7200"], 6), "TV", round(s["TV"], 6))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
