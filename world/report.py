"""Independent recomputation of D0 gates from raw sealed artifacts (Plan 46 §10 `--verify`,
Plan 49 §12.2). Reads only events.jsonl, ledger.jsonl, journal.sqlite (read-only) and
run_result*.json; never imports the kernel.

  python -m world.report verify RUN_DIR [RUN_DIR...]
  python -m world.report compare RUN_A RUN_B
"""
from __future__ import annotations

import glob
import json
import os
import sqlite3
import sys
from fractions import Fraction

from .canonical import GENESIS, canonical_json, chain, sha256_file

RTOL, ATOL = Fraction(1, 10 ** 9), Fraction(0)
HASH_KEYS = ("final_state_hash", "event_chain", "ledger_chain", "last_seq", "final_tick")


def latest_result(run_dir: str) -> dict:
    files = sorted(glob.glob(os.path.join(run_dir, "run_result*.json")), key=os.path.getmtime)
    with open(files[-1], encoding="utf-8") as f:
        r = json.load(f)
    r["_file"] = os.path.basename(files[-1])
    return r


def verify(run_dir: str) -> dict:
    res = latest_result(run_dir)
    out = {"run_dir": run_dir, "result_file": res["_file"], "status": res["status"]}
    # events
    h, prev_seq, canon_ok, types = GENESIS, 0, True, {}
    gaps = 0
    for line in open(os.path.join(run_dir, "events.jsonl"), encoding="utf-8"):
        line = line.rstrip("\n")
        ev = json.loads(line)
        canon_ok &= canonical_json(ev) == line
        if ev["seq"] != prev_seq + 1:
            gaps += 1
        prev_seq = ev["seq"]
        h = chain(h, ev)
        types[ev["type"]] = types.get(ev["type"], 0) + 1
    out["events"] = {"rows": prev_seq, "seq_gaps_or_duplicates": gaps, "canonical_lines": canon_ok,
                     "recomputed_chain": h, "chain_matches_result": h == res["event_chain"],
                     "sha256": sha256_file(os.path.join(run_dir, "events.jsonl")),
                     "sha_matches_seal": sha256_file(os.path.join(run_dir, "events.jsonl")) == res["sealed"]["events"]["sha256"],
                     "types": types}
    # ledger: exact-rational recomputation
    lh, prev_after, prev_tick = GENESIS, None, None
    max_step, max_cum, viol, cont_break, tick_gaps = Fraction(0), Fraction(0), 0, 0, 0
    init, cin, cout = {}, {}, {}
    for line in open(os.path.join(run_dir, "ledger.jsonl"), encoding="utf-8"):
        rec = json.loads(line)
        lh = chain(lh, rec)
        if prev_tick is not None and rec["tick"] != prev_tick + 1:
            tick_gaps += 1
        prev_tick = rec["tick"]
        for s, v in rec["species"].items():
            b, a = Fraction(v["before"]), Fraction(v["after"])
            if s not in init:
                init[s], cin[s], cout[s] = b, Fraction(0), Fraction(0)
            if prev_after is not None and prev_after.get(s) != v["before"]:
                cont_break += 1
            inp = sum((Fraction(t["amount"]) for t in rec["transfers"]
                       if t["species"] == s and t["to_account"] == f"grid:{s}"), Fraction(0))
            outp = sum((Fraction(t["amount"]) for t in rec["transfers"]
                        if t["species"] == s and t["from_account"] == f"grid:{s}"), Fraction(0))
            r = a - b - (inp - outp)
            sc = max(abs(b), abs(a), inp, outp)
            cin[s] += inp
            cout[s] += outp
            cr = a - (init[s] + cin[s] - cout[s])
            cs = max(abs(init[s]), abs(a), cin[s], cout[s])
            if abs(r) > ATOL + RTOL * sc or abs(cr) > ATOL + RTOL * cs:
                viol += 1
            if sc:
                max_step = max(max_step, abs(r) / sc)
            if cs:
                max_cum = max(max_cum, abs(cr) / cs)
        prev_after = {s: v["after"] for s, v in rec["species"].items()}
    out["ledger"] = {"recomputed_chain": lh, "chain_matches_result": lh == res["ledger_chain"],
                     "max_step_rel_residual": float(max_step), "max_cum_rel_residual": float(max_cum),
                     "violations": viol, "before_after_continuity_breaks": cont_break, "tick_gaps": tick_gaps,
                     "sha_matches_seal": sha256_file(os.path.join(run_dir, "ledger.jsonl")) == res["sealed"]["ledger"]["sha256"]}
    db = sqlite3.connect(f"file:{os.path.join(run_dir, 'journal.sqlite')}?mode=ro", uri=True)
    ticks = [r[0] for r in db.execute("SELECT tick FROM commits ORDER BY tick")]
    cmds = db.execute("SELECT idempotency_key,status FROM commands ORDER BY idempotency_key").fetchall()
    last = db.execute("SELECT tick,state_hash,event_chain,ledger_chain,last_seq FROM commits ORDER BY tick DESC LIMIT 1").fetchone()
    db.close()
    out["journal"] = {"commit_rows": len(ticks), "unique_commit_ticks": len(set(ticks)) == len(ticks),
                      "last_commit_matches_result": list(last) == [res["final_committed_tick"], res["final_state_hash"],
                                                                     res["event_chain"], res["ledger_chain"], res["last_seq"]],
                      "commands": cmds}
    out["hashes"] = {k: res.get(k) for k in HASH_KEYS}
    out["hashes"]["events_sha256"] = res["sealed"]["events"]["sha256"]
    out["hashes"]["ledger_sha256"] = res["sealed"]["ledger"]["sha256"]
    out["all_internal_checks_pass"] = bool(
        canon_ok and gaps == 0 and out["events"]["chain_matches_result"] and out["events"]["sha_matches_seal"]
        and out["ledger"]["chain_matches_result"] and viol == 0 and cont_break == 0 and tick_gaps == 0
        and out["ledger"]["sha_matches_seal"] and out["journal"]["unique_commit_ticks"]
        and out["journal"]["last_commit_matches_result"] and types.get("invariant_violation", 0) == 0)
    return out


def compare(a: str, b: str) -> dict:
    ra, rb = verify(a), verify(b)
    keys = list(ra["hashes"])
    eq = {k: ra["hashes"][k] == rb["hashes"][k] for k in keys}
    return {"a": a, "b": b, "equal": eq, "all_equal": all(eq.values()), "none_equal_science":
            not any(eq[k] for k in ("final_state_hash", "event_chain", "ledger_chain", "events_sha256", "ledger_sha256"))}


if __name__ == "__main__":
    if sys.argv[1] == "verify":
        print(json.dumps([verify(d) for d in sys.argv[2:]], indent=1, sort_keys=True))
    elif sys.argv[1] == "compare":
        print(json.dumps(compare(sys.argv[2], sys.argv[3]), indent=1, sort_keys=True))
