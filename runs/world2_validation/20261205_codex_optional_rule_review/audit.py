"""Codex independent board audit. Run from the project root with PYTHONPATH=."""
import argparse
from collections import Counter, defaultdict
import copy
from hashlib import sha256
import json
import math
from pathlib import Path

from world2.codec import load_checkpoint_npz, state_hash
from tools.world2_viewer.measure_run import measure

ROOT = Path(__file__).resolve().parent
ARCHIVE = Path("runs/world2/20261205_0358_live_530c07fe/sealed")
N = 64

def read(path):
    return json.loads(path.read_text())

def rows(path, through=None):
    with path.open() as source:
        for line in source:
            row = json.loads(line)
            if through is not None and row["commit_seq"] > through:
                break
            yield row

def clean(row, ignored):
    return {k: v for k, v in row.items() if k not in ignored}

def check_run(label):
    paths = list((ROOT / "cli_runs").glob(f"*_{label}_*"))
    assert len(paths) == 1, paths
    path = paths[0]
    latest = read(path / "state/latest.json")
    manifest = read(path / "manifest.json")
    assert latest["status"] == "STOPPED" and latest["reason"] == "requested_tick_limit"
    assert latest["tick"] == N and latest["commit_seq"] == N + 1
    assert latest["scientific_status"] == "UNASSESSED"
    metrics = list(rows(path / "metrics.jsonl"))
    events = list(rows(path / "events.jsonl"))
    assert [m["commit_seq"] for m in metrics] == list(range(N + 2))
    assert [evt["event_seq"] for evt in events] == list(range(1, len(events) + 1))
    at = defaultdict(list)
    for event in events:
        assert event["run_id"] == path.name
        at[event["commit_seq"]].append(event)
    counters = dict(founder="founders", daughter_birth="daughter_births", division="divisions",
                    division_parent_retired="division_parent_retired", simulated_death="simulated_deaths")
    total = Counter()
    live, ever, retired, dead = set(), set(), set(), set()
    births_by_parent = defaultdict(list)
    divides = {}
    mass_removed = []
    for metric in metrics:
        seq = metric["commit_seq"]
        delta = Counter()
        for evt in at[seq]:
            tag, ident = evt["type"], evt["id"]
            assert tag in counters and ident not in dead and ident not in retired, (seq, tag, ident)
            total[tag] += 1
            delta[tag] += 1
            if tag in ("founder", "daughter_birth"):
                assert ident not in ever
                if tag == "daughter_birth":
                    assert evt["parent_id"] in divides
                    births_by_parent[evt["parent_id"]].append(ident)
                live.add(ident)
                ever.add(ident)
            elif tag == "division":
                assert ident in live and ident not in divides
                divides[ident] = evt["payload"]["daughter_ids"]
            elif tag == "division_parent_retired":
                assert ident in divides and evt["payload"]["biological_death"] is False
                live.remove(ident)
                retired.add(ident)
            elif tag == "simulated_death":
                payload = evt["payload"]
                assert ident in live and evt["cause"] == "artificial_test_rule"
                assert payload["artificial_test_rule"] is True and payload["biological_death"] is False
                assert payload["classification"] == "ARTIFICIAL_TEST_RULE"
                mass_removed.append(payload["mass"])
                live.remove(ident)
                dead.add(ident)
        for tag, field in counters.items():
            if tag == "simulated_death" and label != "on":
                assert not total[tag] and field + "_total" not in metric and field + "_delta" not in metric
                continue
            assert metric[field + "_total"] == total[tag], (seq, tag, "total")
            if tag != "founder":
                assert metric[field + "_delta"] == delta[tag], (seq, tag, "delta")
        assert metric["alive"] == len(live) == total["founder"] + total["daughter_birth"] - len(retired) - len(dead)
        assert metric["biological_deaths_total"] == metric["outflow_total"] == 0
        ps = metric["process_status"]
        assert ps["biological_death"]["measurement_status"] == "GAP_DISABLED" and not ps["outflow"]["enabled"]
        if label == "on":
            assert ps["artificial_simulated_death"]["measurement_status"] == "ARTIFICIAL_NOT_BIOLOGY"
        else:
            assert "artificial_simulated_death" not in ps
    assert set(divides) == retired and not (retired & dead)
    assert all(sorted(children) == sorted(births_by_parent[parent]) and len(set(children)) == 2 for parent, children in divides.items())
    assert live == {o["id"] for o in latest["organisms"]} and retired
    if label == "on":
        assert dead
        assert math.isclose(math.fsum(mass_removed), latest["ledger"]["biomass"]["simulated_death_biomass_removed_total"], rel_tol=1e-12)
    viewer = measure(path)
    assert viewer["count_identity_violation_total"] == 0
    assert viewer["event_types"] == dict(total)
    assert viewer["births_and_deaths"]["division_parent_retired_total"] == len(retired)
    if label == "on":
        assert viewer["births_and_deaths"]["simulated_deaths_total_ledger"] == len(dead)
    result = dict(run_id=path.name, commits=len(metrics), ticks=N, events=dict(total), final_alive=len(live),
                  ids_retired=sorted(retired), ids_simulated_death=sorted(dead), both_categories=len(dead & retired),
                  last_state_hash=latest["state_hash"], seed=manifest["seed"], source_digest=manifest["source_digest"],
                  disabled_biological_death=ps["biological_death"]["measurement_status"], readout_violations=viewer["count_identity_violation_total"])
    if label == "on":
        return result
    frozen = read(ARCHIVE/"manifest.json")
    ignore = {"wall_time","run_id","state_hash","steps_per_s","commit_ms"}
    previous = list(rows(ARCHIVE/"metrics.jsonl", N))
    assert [clean(m, ignore) for m in previous] == [clean(m, ignore) for m in metrics[:N+1]]
    old_events = list(rows(ARCHIVE/"events.jsonl", N))
    assert [clean(v, {"run_id"}) for v in old_events] == [clean(v, {"run_id"}) for v in events]
    checked = {}
    for file in sorted((path/"checkpoints").glob("*.npz")):
        snap = load_checkpoint_npz(file)
        state = copy.deepcopy(snap["scientific"])
        assert snap["state_hash"] == state_hash(state)
        assert state["config_hash"] == manifest["config_hash"] and state["source_digest"] == manifest["source_digest"]
        state["source_digest"] = frozen["source_digest"]
        if label == "off":
            original = copy.deepcopy(manifest["config"])
            assert original["life"].pop("artificial_death")["enabled"] is False
            assert original == frozen["config"]
            state["config_hash"] = frozen["config_hash"]
        value = state_hash(state)
        assert value == previous[state["tick"]]["state_hash"]
        checked[state["tick"]] = value
    assert sorted(checked) == [0,60,64]
    result.update(legacy_metrics_matched=len(previous),legacy_events_matched=len(old_events),full_state_after_normalizing_provenance=checked)
    return result

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("labels",nargs="+",choices=["default","off","on"])
    args=parser.parse_args()
    print(json.dumps({label:check_run(label) for label in args.labels},indent=2))
