#!/usr/bin/env python3
"""
Run 10 Stage 1 CTP membrane-synthesis gating: unit tests and offline zero-regression self-check.

Signer: GrokBot ALife Andreeva
Date: 2026-12-20 Asia/Taipei
Case: RUN10-STAGE1-20261220-01

Run from the repo root:
  PYTHONDONTWRITEBYTECODE=1 python3 -B prep_ops/test_run10_stage1_coupling.py [--out <json>]

Offline only. Reads Run 9 outputs on this machine; does not run any simulation.
"""
import sys
sys.dont_write_bytecode = True

import argparse
import csv
import glob
import hashlib
import importlib.util
import json
import math
import os
import types

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(REPO, "third_party/wcm/full/prep_run8C/communicate_run8C.py")
NEW = os.path.join(REPO, "third_party/wcm/full/prep_run10_stage1/communicate_run10_stage1.py")
BASE_SHA = "59abfe4a38ce4869c1f034b5e3ba122dff10a801bf5955a3493241e175532126"
SUITE = os.path.join(REPO, "runs/wcm_run9_suite")

LIPIDS = ['M_clpn_c', 'M_chsterol_c', 'M_sm_c', 'M_pc_c', 'M_pg_c',
          'M_galfur12dgr_c', 'M_12dgr_c', 'M_pa_c', 'M_cdpdag_c']
K_CTP = 0.164
C_REF = 1.5
NA = 6.022e23
RADIUS_CAP = 2.52e-7


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---- import stubs: updateSA needs numpy, h5py and initiation.getMPCounts ----
_MP = {"value": 0}


def _install_stubs():
    if "h5py" not in sys.modules:
        try:
            import h5py  # noqa: F401
        except ImportError:
            sys.modules["h5py"] = types.ModuleType("h5py")
    ic = types.ModuleType("initiation")

    def getMPCounts(sim_properties):
        v = _MP["value"]
        return (v, 0, 0, 0, v)

    ic.getMPCounts = getMPCounts
    sys.modules["initiation"] = ic


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def arm_dir(prefix):
    hits = sorted(glob.glob(os.path.join(SUITE, prefix + "_*")))
    hits = [h for h in hits if os.path.isdir(h)]
    assert len(hits) == 1, (prefix, hits)
    return hits[0]


def load_arm(prefix):
    d = arm_dir(prefix)
    with open(os.path.join(d, "counts_1.csv"), newline="") as f:
        rows = list(csv.reader(f))
    times = [float(x) for x in rows[0][1:]]
    want = set(LIPIDS + ["M_ctp_c"])
    sp = {r[0]: [float(x) for x in r[1:]] for r in rows[1:] if r[0] in want}
    with open(os.path.join(d, "SA_1.csv"), newline="") as f:
        sa_rows = list(csv.reader(f))
    sa = {r[0]: [float(x) for x in r[1:]] for r in sa_rows[1:]}
    assert len(times) == 7201 and len(sa["SA_lipid"]) == 7201
    return {"dir": os.path.relpath(d, REPO), "times": times, "counts": sp, "sa": sa}


def new_props(arm, switches):
    sa = arm["sa"]
    p = {
        "counts": {k: [arm["counts"][k][0]] for k in LIPIDS + ["M_ctp_c"]},
        "SA": {
            "SA_lipid": [int(sa["SA_lipid"][0])],
            "SA_ptn": [int(sa["SA_ptn"][0])],
            "SA_nm2": [int(sa["SA_nm2"][0])],
            "SA_m2": [sa["SA_m2"][0]],
        },
        "volume_L": [sa["volume_L"][0]],
        "division_started": [False],
        "avg_MP_area": 1.0,  # stub: getMPCounts returns the recorded SA_ptn
    }
    p.update(switches)
    return p


def replay(mod, arm, switches):
    p = new_props(arm, switches)
    for t in range(1, 7201):
        for k in LIPIDS + ["M_ctp_c"]:
            p["counts"][k] = [arm["counts"][k][t]]
        _MP["value"] = int(arm["sa"]["SA_ptn"][t])
        mod.updateSA(p)
    return p


def series(p):
    out = {k: list(p["SA"][k]) for k in ("SA_lipid", "SA_ptn", "SA_nm2", "SA_m2")}
    out["volume_L"] = list(p["volume_L"])
    out["division_started"] = list(p["division_started"])
    return out


def compare(a, b):
    diffs = 0
    per = {}
    for k in a:
        n = 0
        la, lb = a[k], b[k]
        n += abs(len(la) - len(lb))
        for x, y in zip(la, lb):
            if x != y or type(x) != type(y):
                n += 1
        per[k] = n
        diffs += n
    return diffs, per


def compare_recorded(p, arm):
    diffs = 0
    per = {}
    for k in ("SA_lipid", "SA_ptn", "SA_nm2"):
        n = sum(int(x) != int(y) for x, y in zip(p["SA"][k], arm["sa"][k]))
        per[k] = n
        diffs += n
    # Float fields: the Run 9 CSV was written by the board's numpy/Python; the Mac numpy 2.x
    # differs by at most a couple of ULPs in volume_L. Report exact and <=2 ULP counts.
    ulp = {}
    for k, got in (("SA_m2", p["SA"]["SA_m2"]), ("volume_L", p["volume_L"])):
        n = sum(float(x) != float(y) for x, y in zip(got, arm["sa"][k]))
        far = sum(abs(float(x) - float(y)) > 2 * math.ulp(float(y)) for x, y in zip(got, arm["sa"][k]))
        per[k] = far
        ulp[k] = {"exact_mismatch": n, "beyond_2_ulp": far,
                  "max_ulp": max(abs(float(x) - float(y)) / math.ulp(float(y)) for x, y in zip(got, arm["sa"][k]))}
        diffs += far
    per["float_ulp"] = ulp
    return diffs, per


def first_cap_time(p):
    for i, v in enumerate(p["volume_L"]):
        r = math.sqrt(p["SA"]["SA_m2"][i] / (4 * math.pi))
        if r > RADIUS_CAP:
            return i
    return None


def t_reach(vals, target):
    for i, v in enumerate(vals):
        if v >= target:
            return i
    return None


def finite_all(p):
    for k in ("SA_lipid", "SA_ptn", "SA_nm2", "SA_m2"):
        for x in p["SA"][k]:
            if not math.isfinite(float(x)):
                return False
    return all(math.isfinite(float(x)) for x in p["volume_L"])


RESULTS = []


def record(name, ok, detail):
    RESULTS.append({"test": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + " :: " + json.dumps(detail, ensure_ascii=False, default=str))


def test1(base, new):
    out = {}
    ok_all = True
    for prefix in ("run9_A0", "run9_B0"):
        arm = load_arm(prefix)
        pb = replay(base, arm, {})
        for label, sw in (
            ("default_no_keys", {}),
            ("explicit_all_false", {k: False for k in new.COUPLING_SWITCH_KEYS}),
            ("master_true_subs_false", {"enable_volume_metabolism_coupling": True}),
            ("master_false_ctp_true", {"enable_volume_metabolism_coupling": False, "coupling_use_ctp": True}),
        ):
            pn = replay(new, arm, dict(sw))
            d, per = compare(series(pb), series(pn))
            rb, _ = compare_recorded(pb, arm)
            rn, per_rec = compare_recorded(pn, arm)
            state_clean = "_coupling_state" not in pn and "coupling_trace" not in pn
            ok = d == 0 and rb == 0 and rn == 0 and state_clean
            ok_all &= ok
            out[prefix + "/" + label] = {
                "diff_vs_baseline_updateSA": d, "per_field": per,
                "baseline_vs_recorded_SA_1": rb, "new_vs_recorded_SA_1": rn,
                "per_field_recorded": per_rec, "no_coupling_state": state_clean,
                "n_timepoints": len(pn["SA"]["SA_lipid"]), "pass": ok,
            }
    # Stage 2/3 guard
    guard = {}
    for key in ("coupling_use_ec", "coupling_use_pi"):
        try:
            new.updateSA({"enable_volume_metabolism_coupling": True, key: True})
            guard[key] = "no error"
        except NotImplementedError:
            guard[key] = "NotImplementedError"
        except Exception as e:  # pragma: no cover
            guard[key] = type(e).__name__
    guard_ok = all(v == "NotImplementedError" for v in guard.values())
    ok_all &= guard_ok
    out["stage2_stage3_guard"] = guard
    record("Test1_disabled_zero_regression_A0_B0", ok_all, out)


def test2(new):
    detail = {}
    ok_all = True
    # analytical f_CTP
    ref = C_REF / (K_CTP + C_REF)
    expected = {0.043: 0.230, 0.164: 0.554, 0.340: 0.748, 0.470: 0.822, 1.5: 1.000}
    fa = {}
    for c, e in expected.items():
        got = new.coupling_f_ctp_target(c)
        hand = min(1.0, (c / (K_CTP + c)) / ref)
        ok = abs(got - hand) < 1e-12 and abs(got - e) < 1e-3  # v2 table values are rounded to 3 d.p.
        ok_all &= ok
        fa[str(c)] = {"module": got, "hand": hand, "v2_rounded_3dp": e, "pass": ok}
    detail["analytical_f_ctp"] = fa

    # sub-integer increments accumulate in float
    sf = 1000.0
    for _ in range(10):
        sf = new.coupling_step_float(sf, 1.0, 0.9)
    naive = 1000
    for _ in range(10):
        naive += int(0.9 * 1)
    ok = abs(sf - 1009.0) < 1e-9 and new.coupling_round_output(sf) == 1009 and naive == 1000
    ok_all &= ok
    detail["float_accumulator_sub_integer"] = {"float_after_10x(0.9*1)": sf, "rounded": new.coupling_round_output(sf), "naive_int_truncation": naive, "pass": ok}

    # negative raw increment passes unscaled
    sf2 = new.coupling_step_float(500.0, -7.0, 0.2)
    ok = sf2 == 493.0
    ok_all &= ok
    detail["negative_increment_unscaled"] = {"result": sf2, "expected": 493.0, "pass": ok}

    # f = 1 -> identical to raw accumulation
    sf3, raw = 100.0, 100.0
    deltas = [5, 0, 3, -2, 7, 1]
    for d in deltas:
        sf3 = new.coupling_step_float(sf3, d, 1.0)
        raw += d
    ok = sf3 == raw
    ok_all &= ok
    detail["f_equals_1_identity"] = {"float": sf3, "raw": raw, "pass": ok}

    # rate limiter
    f_prev = None
    seq = []
    targets = [0.75, 0.75, 0.1, 0.1, 0.1, 1.0, 1.0]
    max_step = 0.0
    for tg in targets:
        f = new.coupling_rate_limit(tg, f_prev)
        if f_prev is not None:
            max_step = max(max_step, abs(f - f_prev))
        seq.append(f)
        f_prev = f
    ok = max_step <= 0.02 + 1e-12 and seq[0] == 0.75
    ok_all &= ok
    detail["rate_limit"] = {"targets": targets, "f_sequence": seq, "max_abs_step": max_step, "pass": ok}

    # rounding rule
    rr = {str(x): new.coupling_round_output(x) for x in (2.5, 3.5, 2.4, 2.6, 1009.49)}
    ok = rr == {"2.5": 2, "3.5": 4, "2.4": 2, "2.6": 3, "1009.49": 1009}
    ok_all &= ok
    detail["rounding_int_round"] = {"values": rr, "pass": ok}

    # concentration conversion
    vol = 3.3510321638291117e-17
    cnt = 12345
    got = new.coupling_ctp_mM(cnt, vol)
    hand = cnt * 1000.0 / (NA * vol)
    ok = got == hand
    ok_all &= ok
    detail["concentration_conversion"] = {"module": got, "hand": hand, "pass": ok}
    record("Test2_recurrence_float_accumulator_units", ok_all, detail)


def summarize(p):
    v0 = p["volume_L"][0]
    return {
        "first_radius_cap_t": first_cap_time(p),
        "t_volume_ge_1.5V0": t_reach(p["volume_L"], 1.5 * v0),
        "SA_lipid_7200": p["SA"]["SA_lipid"][-1],
        "SA_ptn_7200": p["SA"]["SA_ptn"][-1],
        "SA_nm2_7200": p["SA"]["SA_nm2"][-1],
        "volume_L_3600": p["volume_L"][3600],
        "volume_L_7200": p["volume_L"][-1],
        "volume_ratio_7200": p["volume_L"][-1] / v0,
    }


def test3(new):
    detail = {}
    ok_all = True
    arms = {}
    for prefix in ("run9_B0", "run9_B3", "run9_A0"):
        arm = load_arm(prefix)
        off = replay(new, arm, {})
        try:
            on = replay(new, arm, {"enable_volume_metabolism_coupling": True, "coupling_use_ctp": True})
            err = None
        except Exception as e:
            on, err = None, repr(e)
        if on is None:
            ok_all = False
            detail[prefix] = {"exception": err}
            continue
        tr = on["coupling_trace"]
        fs = [x["f_ctp"] for x in tr]
        max_df = max(abs(fs[i] - fs[i - 1]) for i in range(1, len(fs)))
        finite = finite_all(on) and all(math.isfinite(x) for x in fs)
        mono = all(on["SA"]["SA_lipid"][i] >= on["SA"]["SA_lipid"][i - 1] for i in range(1, 7201))
        cap_off = first_cap_time(off)
        pre = [x["f_ctp"] for i, x in enumerate(tr) if cap_off is None or (i + 1) <= cap_off]
        info = {
            "off": summarize(off),
            "on": summarize(on),
            "f_ctp_min": min(fs), "f_ctp_max": max(fs), "f_ctp_mean_all": sum(fs) / len(fs),
            "f_ctp_mean_until_off_cap": sum(pre) / len(pre),
            "f_ctp_first": fs[0], "f_ctp_last": fs[-1],
            "max_abs_df_per_step": max_df,
            "finite": finite, "sa_lipid_monotone": mono,
            "trace_len": len(tr),
        }
        info["SA_lipid_7200_on_minus_off_pct"] = 100.0 * (info["on"]["SA_lipid_7200"] - info["off"]["SA_lipid_7200"]) / info["off"]["SA_lipid_7200"]
        info["cap_delay_on_minus_off_s"] = (None if info["on"]["first_radius_cap_t"] is None or cap_off is None
                                            else info["on"]["first_radius_cap_t"] - cap_off)
        ok_all &= finite and max_df <= 0.02 + 1e-12
        detail[prefix] = info
        arms[prefix] = (off, on)

    if "run9_B0" in arms and "run9_B3" in arms:
        b0_off, b0_on = arms["run9_B0"]
        b3_off, b3_on = arms["run9_B3"]
        # compare B3-on vs B0-on (coupling effect) and gating effect within each arm
        gap_7200 = b3_on["SA"]["SA_lipid"][-1] - b0_on["SA"]["SA_lipid"][-1]
        gap_off = b3_off["SA"]["SA_lipid"][-1] - b0_off["SA"]["SA_lipid"][-1]
        # volume before cap: max relative deficit of B3-on vs B0-on while both below cap
        cap = min(x for x in (first_cap_time(b0_on), first_cap_time(b3_on)) if x is not None)
        rel = [(b3_on["volume_L"][t] - b0_on["volume_L"][t]) / b0_on["volume_L"][t] for t in range(0, cap)]
        comp = {
            "SA_lipid_7200_B3on_minus_B0on": gap_7200,
            "SA_lipid_7200_B3on_vs_B0on_pct": 100.0 * gap_7200 / b0_on["SA"]["SA_lipid"][-1],
            "SA_lipid_7200_B3off_minus_B0off": gap_off,
            "SA_lipid_7200_B3off_vs_B0off_pct": 100.0 * gap_off / b0_off["SA"]["SA_lipid"][-1],
            "cap_t_B0on": first_cap_time(b0_on), "cap_t_B3on": first_cap_time(b3_on),
            "min_rel_volume_B3on_vs_B0on_before_cap": min(rel),
            "t_of_min_rel_volume": rel.index(min(rel)),
        }
        slow = gap_7200 < gap_off and comp["SA_lipid_7200_B3on_vs_B0on_pct"] < -1.0
        comp["B3_clear_slowdown_vs_B0"] = slow
        ok_all &= slow
        detail["B3on_vs_B0on"] = comp
    record("Test3_offline_open_loop_replay_B0_B3", ok_all, detail)


def test4_nan_guard(new):
    """NaN / inf / non-positive volume guardrails (added 2026-12-20 Asia/Taipei, Andreeva)."""
    detail = {}
    ok_all = True
    nan, inf, ninf = float("nan"), float("inf"), float("-inf")
    vol_ok = 3.3510321638291117e-17

    def expect_value_error(fn, *a):
        try:
            v = fn(*a)
            return {"raised": None, "returned": repr(v), "pass": False}
        except ValueError as e:
            return {"raised": "ValueError", "message": str(e), "pass": True}
        except Exception as e:
            return {"raised": type(e).__name__, "pass": False}

    cases = {}
    for label, args in (
        ("ctp_count_nan", (nan, vol_ok)),
        ("ctp_count_inf", (inf, vol_ok)),
        ("ctp_count_neg_inf", (ninf, vol_ok)),
        ("volume_nan", (12345, nan)),
        ("volume_inf", (12345, inf)),
        ("volume_neg_inf", (12345, ninf)),
        ("volume_zero", (12345, 0.0)),
        ("volume_negative", (12345, -vol_ok)),
    ):
        r = expect_value_error(new.coupling_ctp_mM, *args)
        ok_all &= r["pass"]
        cases["coupling_ctp_mM/" + label] = r
    for label, x in (("nan", nan), ("inf", inf), ("neg_inf", ninf)):
        r = expect_value_error(new.coupling_f_ctp_target, x)
        ok_all &= r["pass"]
        cases["coupling_f_ctp_target/" + label] = r
    detail["guard_cases"] = cases

    # valid inputs unchanged
    ok = new.coupling_ctp_mM(12345, vol_ok) == 12345 * 1000.0 / (NA * vol_ok) and new.coupling_f_ctp_target(-0.5) == 0.0
    ok_all &= ok
    detail["valid_inputs_unchanged"] = {"pass": ok}

    # end-to-end: coupled updateSA raises ValueError on NaN CTP or zero volume
    arm = load_arm("run9_B0")
    e2e = {}
    for label, mut in (
        ("nan_ctp_count", lambda p: p["counts"].__setitem__("M_ctp_c", [nan])),
        ("zero_volume", lambda p: p.__setitem__("volume_L", [0.0])),
        ("nan_volume", lambda p: p.__setitem__("volume_L", [nan])),
    ):
        p = new_props(arm, {"enable_volume_metabolism_coupling": True, "coupling_use_ctp": True})
        for k in LIPIDS + ["M_ctp_c"]:
            p["counts"][k] = [arm["counts"][k][1]]
        _MP["value"] = int(arm["sa"]["SA_ptn"][1])
        mut(p)
        r = expect_value_error(new.updateSA, p)
        ok_all &= r["pass"]
        e2e[label] = r
    detail["coupled_updateSA_end_to_end"] = e2e
    record("Test4_nan_inf_nonpositive_volume_guard", ok_all, detail)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    sha_before = sha256(BASE)
    _install_stubs()
    base = load_module("communicate_run8C", BASE)
    new = load_module("communicate_run10_stage1", NEW)
    test1(base, new)
    test2(new)
    test3(new)
    test4_nan_guard(new)
    sha_after = sha256(BASE)
    base_ok = sha_before == BASE_SHA == sha_after
    record("baseline_communicate_run8C_sha_unchanged", base_ok, {"before": sha_before, "after": sha_after})
    all_ok = all(r["pass"] for r in RESULTS)
    report = {
        "case": "RUN10-STAGE1-20261220-01",
        "signer": "GrokBot ALife Andreeva",
        "date": "2026-12-20 Asia/Taipei",
        "module_sha256": sha256(NEW),
        "baseline_sha256": sha_after,
        "all_pass": all_ok,
        "results": RESULTS,
    }
    if args.out:
        if os.path.exists(args.out):
            raise SystemExit("refusing to overwrite existing " + args.out)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2, default=str)
    print("ALL_PASS" if all_ok else "SOME_FAIL")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
