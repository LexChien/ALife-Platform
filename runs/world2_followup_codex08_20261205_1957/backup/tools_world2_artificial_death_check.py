#!/usr/bin/env python3
"""Isolated A/B check for the OPTIONAL artificial death test rule (board only).

ALife Project - Andreeva, 2026-12-05.
ZH：在板上以獨立輸出目錄跑短測試，不碰正式 run 目錄；每次執行先取得 runs/HEAVY_JOB.lock（既有 owner 會擋住）。
    run     ：用指定程式樹（原始副本或現行）跑 N 個 tick，輸出 canonical.json（不含 wall time/run_id/source_digest）。
    inspect ：讀已封存 run 的 journal，輸出同格式 canonical.json 與帳本恆等式檢查。
    compare ：逐筆比較兩份 canonical.json（事件串、指標計數、科學狀態雜湊）。
EN: Isolated output dirs only; takes the heavy-job lock first. Never touches official run dirs.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

REAL = Path(__file__).resolve().parents[1]
DROP_METRIC = {"run_id", "wall_time", "state_hash", "steps_per_s", "commit_ms", "commit_ms_status"}


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def sha(obj):
    return hashlib.sha256(canon(obj).encode()).hexdigest()


def build(events, metrics, scientific, state_hash_fn):
    ev = [{k: v for k, v in e.items() if k != "run_id"} for e in events]
    mt = [{k: v for k, v in m.items() if k not in DROP_METRIC} for m in metrics]
    sci = {k: v for k, v in scientific.items() if k not in ("source_digest", "config_hash")}
    kinds = {}
    for e in ev:
        kinds[e["type"]] = kinds.get(e["type"], 0) + 1
    viol = []
    for m in metrics:
        exp = (m["founders_total"] + m["daughter_births_total"] - m["division_parent_retired_total"]
               - m["biological_deaths_total"] - m["outflow_total"] - m.get("simulated_deaths_total", 0))
        if exp != m["alive"]:
            viol.append({"commit_seq": m["commit_seq"], "issue": "alive identity", "alive": m["alive"], "expected": exp})
        if m["daughter_births_total"] != 2 * m["divisions_total"]:
            viol.append({"commit_seq": m["commit_seq"], "issue": "births != 2 x divisions"})
        if m["division_parent_retired_total"] != m["divisions_total"]:
            viol.append({"commit_seq": m["commit_seq"], "issue": "retired != divisions"})
        if m["growing"] + m["arrested"] != m["alive"]:
            viol.append({"commit_seq": m["commit_seq"], "issue": "growing+arrested != alive"})
    n_death = kinds.get("simulated_death", 0)
    last = metrics[-1]
    if last.get("simulated_deaths_total", 0) != n_death:
        viol.append({"issue": "simulated_death events != simulated_deaths_total", "events": n_death,
                     "counter": last.get("simulated_deaths_total", 0)})
    if sum(m.get("simulated_deaths_delta", 0) for m in metrics) != n_death:
        viol.append({"issue": "sum(simulated_deaths_delta) != simulated_death events"})
    if kinds.get("division_parent_retired", 0) != last["division_parent_retired_total"]:
        viol.append({"issue": "division_parent_retired events != retired counter"})
    if kinds.get("division", 0) != last["divisions_total"] or kinds.get("daughter_birth", 0) != last["daughter_births_total"]:
        viol.append({"issue": "division/daughter_birth events != counters"})
    return {
        "events_sha256": sha(ev), "metrics_sha256": sha(mt), "science_sha256_excl_source_and_config_hash": state_hash_fn(sci),
        "events_n": len(ev), "metrics_n": len(mt), "event_types": kinds,
        "first_alive": metrics[0]["alive"], "final_alive": last["alive"], "max_alive": max(m["alive"] for m in metrics),
        "final_counts": {k: last[k] for k in last if k.endswith("_total") or k in ("alive", "growing", "arrested", "tick", "sim_time_s")},
        "invariant_violations": viol, "invariant_violation_total": len(viol),
        "retirements": last["division_parent_retired_total"], "divisions": last["divisions_total"],
        "births": last["daughter_births_total"], "simulated_deaths": last.get("simulated_deaths_total", 0),
    }


def cmd_run(a):
    sys.path.insert(0, str(Path(a.tree).resolve()))
    import world2.run as R
    from world2.codec import state_hash
    from world2.lock import HeavyJobLock
    assert Path(R.__file__).resolve().parents[1] == Path(a.tree).resolve(), "imported world2 is not from --tree"
    cfg_path = REAL / "configs/world2/syn3a_sat_cal_v1.json"
    cfg = R.validate_config(json.loads(cfg_path.read_text()))
    if a.rule_json:
        cfg["life"]["artificial_death"] = json.loads(a.rule_json)
        cfg = R.validate_config(cfg)
    run_id = R.new_run_id(a.label)
    lock = HeavyJobLock(REAL / "runs/HEAVY_JOB.lock", run_id)
    lock.acquire()
    t0 = time.monotonic()
    job = None
    try:
        out = Path(a.out)
        job = R.WorldRun.create(cfg, root=out, tag=a.label, run_id=run_id, mode="unpaced_engineering_test")
        for _ in range(a.ticks):
            job.step()
        events, metrics = job.journal.records("events"), job.journal.records("metrics")
        result = build(events, metrics, job.state["scientific"], state_hash)
        result.update(label=a.label, tree=str(Path(a.tree).resolve()), run_id=run_id, ticks=a.ticks,
                      wall_s=time.monotonic() - t0, config_sha256=hashlib.sha256(cfg_path.read_bytes()).hexdigest(),
                      rule=cfg["life"].get("artificial_death"), status="OK")
        job.stop("requested_tick_limit")
        job.seal()
        result["final_status"] = job.state["status"]
        (job.root / "canonical_summary.json").write_text(json.dumps(result, indent=1, ensure_ascii=False))
        print(json.dumps({k: result[k] for k in ("label", "run_id", "events_sha256", "metrics_sha256",
              "science_sha256_excl_source_and_config_hash", "invariant_violation_total", "wall_s")}, indent=1))
    finally:
        if job:
            job.close()
        lock.release()


def cmd_inspect(a):
    sys.path.insert(0, str(REAL))
    from world2.codec import state_hash
    from world2.journal import Journal
    run = Path(a.run_dir)
    with Journal(run / "journal.sqlite3") as j:
        head = j.head()
        events, metrics = j.records("events"), j.records("metrics")
    result = build(events, metrics, head["scientific"], state_hash)
    result.update(run_id=run.name, status="OK", final_status=head["status"], reason=head["reason"],
                  rule=head["scientific"]["life"]["life_config"].get("artificial_death"))
    Path(a.out).write_text(json.dumps(result, indent=1, ensure_ascii=False))
    print(json.dumps({k: result[k] for k in ("run_id", "metrics_n", "events_n", "event_types", "first_alive", "final_alive",
          "max_alive", "retirements", "divisions", "births", "simulated_deaths", "invariant_violation_total")}, indent=1))


def cmd_compare(a):
    x, y = (json.loads(Path(p).read_text()) for p in (a.a, a.b))
    keys = ("events_sha256", "metrics_sha256", "science_sha256_excl_source_and_config_hash", "events_n", "metrics_n",
            "event_types", "final_counts")
    rows = {k: {"a": x[k], "b": y[k], "equal": x[k] == y[k]} for k in keys}
    ok = all(r["equal"] for r in rows.values()) and not x["invariant_violation_total"] and not y["invariant_violation_total"]
    print(json.dumps({"identical": ok, "compared": rows}, indent=1))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("--tree", required=True); r.add_argument("--out", required=True)
    r.add_argument("--ticks", type=int, required=True); r.add_argument("--label", required=True)
    r.add_argument("--rule-json"); r.set_defaults(fn=cmd_run)
    i = sub.add_parser("inspect"); i.add_argument("run_dir"); i.add_argument("--out", required=True); i.set_defaults(fn=cmd_inspect)
    c = sub.add_parser("compare"); c.add_argument("a"); c.add_argument("b"); c.set_defaults(fn=cmd_compare)
    a = ap.parse_args()
    sys.exit(a.fn(a) or 0)


if __name__ == "__main__":
    main()
