"""Measure a world2 run from its committed projections (board only). ALife Project - Andreeva, 2026-12-05.

ZH：只讀 runs/world2/<run_id>/ 的 projection/index.json 指到的 metrics／events 段與 state/latest.json，
算出族群時間序列、出生／分裂／死亡／流出累計、步速統計，並逐列核對計數恆等式。未啟用的過程照實標「未啟用」，
不把帳本 0 說成量測到 0。輸出 runs/world2_archive/reports/<run_id>_measure.json 與 .md。
EN: Reads only index-listed projections. Reports population series, cumulative births/divisions/deaths/outflow,
step-rate statistics and count-identity checks; disabled processes are reported as disabled, never as measured zero.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class MeasureError(Exception):
    """Projection evidence is inconsistent; the report must say ERROR, never silently skip."""


def rows_from(run: Path, idx: dict, stream: str, key: str, through: int):
    """Read index-listed segments up to visible_bytes, pinned to commit_seq <= through (Codex review 19:28Z).

    A complete line that fails to parse, a conflicting duplicate, or a key regression raises MeasureError.
    Only an incomplete tail after the last newline (still being written) is ignored."""
    out, seen = [], {}
    for seg in idx.get(f"{stream}_segments") or []:
        p = run / seg["path"]
        bound = int(seg.get("visible_bytes") or 0)
        with open(p, "rb") as f:
            data = f.read(bound)
        lines = data.split(b"\n")[:-1]  # drop incomplete tail (no trailing newline)
        for n, raw in enumerate(lines, 1):
            if not raw.strip():
                continue
            try:
                r = json.loads(raw)
                k, c = int(r[key]), int(r["commit_seq"])
            except Exception as e:
                raise MeasureError(f"{seg['path']} line {n}: unparsable/keyless row ({e})")
            if c > through:
                continue
            if k in seen:
                if seen[k] != r:
                    raise MeasureError(f"{stream} {key}={k}: conflicting duplicate rows")
                continue
            if out and k < int(out[-1][key]):
                raise MeasureError(f"{stream} {key} regressed {out[-1][key]} -> {k}")
            seen[k] = r
            out.append(r)
    return out


def telemetry_from(run: Path, through: int):
    p = run / "commit_telemetry.jsonl"
    if not p.is_file():
        return []
    rows = []
    for raw in p.read_bytes().split(b"\n")[:-1]:
        try:
            r = json.loads(raw)
        except ValueError:
            raise MeasureError("commit_telemetry.jsonl: unparsable complete line")
        if int(r.get("commit_seq", -1)) <= through and isinstance(r.get("sqlite_commit_ms"), (int, float)):
            rows.append(r["sqlite_commit_ms"])
    return rows


def pct(xs, q):
    if not xs:
        return None
    xs = sorted(xs)
    i = (len(xs) - 1) * q
    lo, hi = int(i), min(int(i) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)


def iso(t):
    return datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp()


def measure(run: Path):
    # Pin: one snapshot bound for state, metrics and events (state is published last by the core).
    state = json.loads((run / "state" / "latest.json").read_text())
    idx = json.loads((run / "projection" / "index.json").read_text())
    pin = int(state["commit_seq"])
    if int(idx.get("committed_through_commit_seq") or 0) < pin:
        raise MeasureError(f"PROJECTION_LAG: index head {idx.get('committed_through_commit_seq')} < state commit {pin}")
    metrics = rows_from(run, idx, "metrics", "commit_seq", pin)
    events = rows_from(run, idx, "events", "event_seq", pin)
    if not metrics or int(metrics[-1]["commit_seq"]) != pin:
        raise MeasureError(f"metrics do not reach the pinned snapshot commit {pin}")
    tele = telemetry_from(run, pin)
    ps = state.get("process_status") or {}
    viol = []
    need = ("founders_total", "daughter_births_total", "division_parent_retired_total", "biological_deaths_total",
            "outflow_total", "alive", "growing", "arrested", "divisions_total", "tick", "sim_time_s", "wall_time")
    missing = sorted({k for m in metrics for k in need if k not in m})
    if missing:
        raise SystemExit(f"metrics rows missing contract F1 keys: {missing}")
    for m in metrics:
        exp = (m["founders_total"] + m["daughter_births_total"] - m["division_parent_retired_total"]
               - m["biological_deaths_total"] - m["outflow_total"] - m.get("simulated_deaths_total", 0))
        if exp != m["alive"]:
            viol.append({"commit_seq": m["commit_seq"], "alive": m["alive"], "expected": exp})
        if m["daughter_births_total"] != 2 * m["divisions_total"] or m["division_parent_retired_total"] != m["divisions_total"]:
            viol.append({"commit_seq": m["commit_seq"], "issue": "binary division identity"})
        if m["growing"] + m["arrested"] != m["alive"]:
            viol.append({"commit_seq": m["commit_seq"], "issue": "growing+arrested != alive"})
    sps = [m["steps_per_s"] for m in metrics if isinstance(m.get("steps_per_s"), (int, float))]
    cms = [m["commit_ms"] for m in metrics if isinstance(m.get("commit_ms"), (int, float))]
    # independent cross-check: ticks per wall second between first and last commit (wall_time is UTC ISO from core)
    indep = None
    if len(metrics) >= 2:
        dt = iso(metrics[-1]["wall_time"]) - iso(metrics[0]["wall_time"])
        if dt > 0:
            indep = (metrics[-1]["tick"] - metrics[0]["tick"]) / dt
    ev_types = {}
    for e in events:
        ev_types[e.get("type")] = ev_types.get(e.get("type"), 0) + 1
    first, last = (metrics[0], metrics[-1]) if metrics else ({}, {})
    n = max(1, len(metrics) // 24)
    series = [{"commit_seq": m["commit_seq"], "sim_time_h": round(m["sim_time_s"] / 3600, 4), "wall_time": m["wall_time"],
               "alive": m["alive"], "growing": m["growing"], "arrested": m["arrested"],
               "daughter_births_total": m["daughter_births_total"], "divisions_total": m["divisions_total"]}
              for m in metrics[::n]] + ([] if not metrics or metrics[-1] is metrics[::n][-1] else [{
                  "commit_seq": last["commit_seq"], "sim_time_h": round(last["sim_time_s"] / 3600, 4), "wall_time": last["wall_time"],
                  "alive": last["alive"], "growing": last["growing"], "arrested": last["arrested"],
                  "daughter_births_total": last["daughter_births_total"], "divisions_total": last["divisions_total"]}])
    def proc(name):
        p = ps.get(name) or {}
        return {"enabled": p.get("enabled"), "measurement_status": p.get("measurement_status"),
                "label": "未啟用 / disabled" if p.get("enabled") is False else "enabled"}
    return {
        "who": "ALife Project - Andreeva (tools/world2_viewer/measure_run.py)",
        "measured_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "run_id": run.name, "state_status": state.get("status"), "scientific_status": state.get("scientific_status"),
        "model_scope": state.get("model_scope"), "coupling_status": state.get("coupling_status"),
        "pinned_commit_seq": pin, "status": "OK",
        "commits_measured": len(metrics), "events_measured": len(events), "event_types": ev_types,
        "projection_head": idx.get("committed_through_commit_seq"),
        "wall_span": [first.get("wall_time"), last.get("wall_time")],
        "wall_span_s": (iso(last["wall_time"]) - iso(first["wall_time"])) if len(metrics) >= 2 else None,
        "sim_span_h": [first.get("sim_time_s", 0) / 3600, last.get("sim_time_s", 0) / 3600] if metrics else None,
        "ticks": [first.get("tick"), last.get("tick")],
        "population": {"first_alive": first.get("alive"), "final_alive": last.get("alive"),
                       "max_alive": max((m["alive"] for m in metrics), default=None),
                       "final_growing": last.get("growing"), "final_arrested": last.get("arrested")},
        "births_and_deaths": dict({"founders_total": last.get("founders_total"), "daughter_births_total": last.get("daughter_births_total"),
                              "divisions_total": last.get("divisions_total"),
                              "division_parent_retired_total": last.get("division_parent_retired_total"),
                              "biological_deaths_total_ledger": last.get("biological_deaths_total"),
                              "biological_death": proc("biological_death"),
                              "outflow_total_ledger": last.get("outflow_total"), "outflow": proc("outflow")},
                              # present only when the OPTIONAL artificial test rule produced the counter
                              **({"simulated_deaths_total_ledger": last["simulated_deaths_total"],
                                  "artificial_simulated_death": proc("artificial_simulated_death")}
                                 if "simulated_deaths_total" in last else {})),
        "step_rate": {"core_steps_per_s": {"n": len(sps), "mean": statistics.fmean(sps) if sps else None,
                                           "median": pct(sps, .5), "p5": pct(sps, .05), "p95": pct(sps, .95),
                                           "min": min(sps, default=None), "max": max(sps, default=None)},
                      "independent_ticks_per_wall_s": indep,
                      "commit_ms": {"median": pct(cms, .5), "p95": pct(cms, .95), "max": max(cms, default=None),
                                    "note": "atomic metrics commit_ms (null by design in core v1)"},
                      "sqlite_commit_ms_postcommit_audit": {"status": "POSTCOMMIT_AUDIT_ONLY", "n": len(tele),
                                    "median": pct(tele, .5), "p95": pct(tele, .95), "max": max(tele, default=None)}},
        "count_identity_violations": viol[:50], "count_identity_violation_total": len(viol),
        "budgets": state.get("budgets"), "series_sample": series,
    }


def to_md(r):
    bd, sr, pop = r["births_and_deaths"], r["step_rate"], r["population"]
    f = lambda v, d=3: "—" if v is None else (f"{v:.{d}f}" if isinstance(v, float) else str(v))
    L = [f"# world2 量測 / measurement：{r['run_id']}", "",
         f"- WHO：{r['who']}　WHEN（UTC）：{r['measured_at_utc']}；釘選 pinned commit_seq {r['pinned_commit_seq']}（state、metrics、events 同一上界）",
         f"- 狀態 status：{r['state_status']}；科學狀態 scientific_status：{r['scientific_status']}；scope：{r['model_scope']}；coupling：{r['coupling_status']}",
         f"- 提交數 commits：{r['commits_measured']}；事件數 events：{r['events_measured']} {r['event_types']}",
         f"- 牆鐘區間 wall span：{r['wall_span'][0]} → {r['wall_span'][1]}（{f(r['wall_span_s'],1)} s）；模擬時間 sim：{f(r['sim_span_h'][0] if r['sim_span_h'] else None)} → {f(r['sim_span_h'][1] if r['sim_span_h'] else None)} h；tick {r['ticks']}", "",
         "## 族群 / Population", f"- 起始 first alive {pop['first_alive']}；最終 final {pop['final_alive']}（growing {pop['final_growing']}, arrested {pop['final_arrested']}）；最大 max {pop['max_alive']}", "",
         "## 出生與死亡 / Births and deaths",
         f"- 創始 founders {bd['founders_total']}；子代出生 daughter births {bd['daughter_births_total']}；分裂 divisions {bd['divisions_total']}；親代退役 retired {bd['division_parent_retired_total']}",
         f"- 生物死亡 biological death：{bd['biological_death']['label']}（{bd['biological_death']['measurement_status']}；帳本 ledger {bd['biological_deaths_total_ledger']}，不是量測到 0 / not a measured zero）",
         f"- 流出 outflow：{bd['outflow']['label']}（{bd['outflow']['measurement_status']}；帳本 ledger {bd['outflow_total_ledger']}）"] + (
         [f"- 模擬死亡 simulated death（人工測試規則 ARTIFICIAL_TEST_RULE，不是生物學 / not biology；與分裂親代退役分開記帳 / separate from division retirement）：帳本 ledger {bd['simulated_deaths_total_ledger']}（{bd['artificial_simulated_death']['measurement_status']}）"]
         if "simulated_deaths_total_ledger" in bd else []) + [""] + [
         "## 步速 / Step rate",
         f"- 核心 steps_per_s：n={sr['core_steps_per_s']['n']} mean {f(sr['core_steps_per_s']['mean'],1)} median {f(sr['core_steps_per_s']['median'],1)} p5 {f(sr['core_steps_per_s']['p5'],1)} p95 {f(sr['core_steps_per_s']['p95'],1)} min {f(sr['core_steps_per_s']['min'],1)} max {f(sr['core_steps_per_s']['max'],1)}",
         f"- 獨立核對 independent ticks / wall s（首末 commit 的 tick 差 ÷ wall_time 差）：{f(sr['independent_ticks_per_wall_s'],2)}",
         f"- metrics commit_ms：median {f(sr['commit_ms']['median'],2)}（核心 v1 原子 metrics 內為 null）",
         f"- SQLite 提交耗時（commit_telemetry.jsonl，POSTCOMMIT_AUDIT_ONLY）：n={sr['sqlite_commit_ms_postcommit_audit']['n']} median {f(sr['sqlite_commit_ms_postcommit_audit']['median'],2)} ms p95 {f(sr['sqlite_commit_ms_postcommit_audit']['p95'],2)} max {f(sr['sqlite_commit_ms_postcommit_audit']['max'],2)}", "",
         f"## 計數恆等式 / Count identities：違反 {r['count_identity_violation_total']} 筆", "",
         "## 抽樣時間序列 / Sampled series", "| commit | sim h | wall UTC | alive | growing | arrested | births_total | divisions_total |", "|---|---|---|---|---|---|---|---|"]
    for s in r["series_sample"]:
        L.append(f"| {s['commit_seq']} | {s['sim_time_h']} | {s['wall_time']} | {s['alive']} | {s['growing']} | {s['arrested']} | {s['daughter_births_total']} | {s['divisions_total']} |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--out", default=str(ROOT / "runs" / "world2_archive" / "reports"))
    a = ap.parse_args(argv)
    run = Path(a.run_dir)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    try:
        r = measure(run)
    except MeasureError as e:
        err = {"run_id": run.name, "status": "ERROR", "error": str(e),
               "measured_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        (out / f"{run.name}_measure.json").write_text(json.dumps(err, ensure_ascii=False, indent=1))
        (out / f"{run.name}_measure.md").write_text(f"# world2 量測 ERROR：{run.name}\n\n- {e}\n- 不產生統計；投影證據不一致。/ No statistics; projection evidence inconsistent.\n")
        print(json.dumps(err, ensure_ascii=False))
        return 2
    (out / f"{run.name}_measure.json").write_text(json.dumps(r, ensure_ascii=False, indent=1))
    (out / f"{run.name}_measure.md").write_text(to_md(r))
    print(json.dumps({k: r[k] for k in ("run_id", "commits_measured", "population", "count_identity_violation_total")}, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
