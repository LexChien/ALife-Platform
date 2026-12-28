#!/usr/bin/env python3
# Reseed phase1 STATUS watcher (add-only). Signer: GrokBot ALife (Andreeva). 2026-12-26 Asia/Taipei.
# Does not start/stop runs; only refreshes RUN10_STAGE2_CAL_RESEED_STATUS_*.json from live evidence.
from __future__ import print_function
import datetime, glob, json, os, time
from pathlib import Path

ROOT = Path(os.path.expanduser("~/Documents/ALife-Platform"))
OUT = ROOT / "runs/wcm_run10_stage2_cal"
STATUS = OUT / "RUN10_STAGE2_CAL_RESEED_STATUS_20261226_012941.json"
TAGS = [
    ("A1_k044_n6", 0.44, 1),
    ("A2_k046_n6", 0.46, 2),
    ("A3_k048_n6", 0.48, 3),
    ("A4_k050_n6", 0.50, 4),
]
TZ = datetime.timezone(datetime.timedelta(hours=8))

def now():
    return datetime.datetime.now(TZ).isoformat(timespec="seconds")

def read_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))

def write_json(p, doc):
    p = Path(p)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)

def child_status_for_tag(tag, k):
    # Prefer STATUS files whose cal_tag matches
    cands = sorted(OUT.glob("RUN10_STAGE2_CAL_STATUS_*.json"), key=lambda p: p.stat().st_mtime)
    hits = []
    for p in cands:
        try:
            d = read_json(p)
        except Exception:
            continue
        if d.get("cal_tag") == tag and abs(float(d.get("k_ec") or -1) - float(k)) < 1e-9:
            hits.append((p, d))
    return hits[-1] if hits else None

def find_arm_dir(tag):
    # New A0_ec dirs after 20261226_012942; confirm via proof cal_tag
    dirs = sorted(OUT.glob("run10_S2cal_A0_ec_7200_20261226_*"))
    for d in dirs:
        proof = d / "loaded_communicate_proof.json"
        if not proof.is_file():
            continue
        try:
            p = read_json(proof)
        except Exception:
            continue
        if p.get("cal_tag") == tag:
            return d
    return None

def refresh():
    doc = read_json(STATUS)
    finished = 0
    failed = 0
    running_tag = None
    for tag, k, order in TAGS:
        arm = None
        for a in doc["arms"]:
            if a.get("order") == order:
                arm = a
                break
        hit = child_status_for_tag(tag, k)
        adir = find_arm_dir(tag)
        if adir is not None:
            arm["arm_dir"] = str(adir)
            proof = adir / "loaded_communicate_proof.json"
            if proof.is_file():
                p = read_json(proof)
                arm["proof"] = {
                    "k_ec": p.get("k_ec"), "n_ec": p.get("n_ec"),
                    "ec_ref": p.get("ec_ref"), "cal_tag": p.get("cal_tag"),
                    "seed": p.get("seed"),
                }
        if hit is None:
            if arm.get("state") not in ("finished", "failed", "running"):
                arm["state"] = "queued"
            continue
        pth, d = hit
        arm["child_status"] = str(pth)
        st = d.get("state")
        if st == "finished" or (d.get("overall_rc") == 0 and d.get("lock_released") is True):
            arm["state"] = "finished"
            arm["finished_taipei"] = d.get("finished_taipei")
            arm["overall_rc"] = d.get("overall_rc")
            finished += 1
        elif st and str(st).startswith("stopped"):
            arm["state"] = "failed"
            arm["child_state"] = st
            arm["overall_rc"] = d.get("overall_rc")
            failed += 1
        elif st and str(st).startswith("running"):
            arm["state"] = "running"
            arm["child_state"] = st
            running_tag = tag
        else:
            arm["child_state"] = st
    if failed:
        doc["state"] = "stopped_after_failure_%s" % (running_tag or "unknown")
    elif finished == 4:
        doc["state"] = "finished"
        doc["finished_taipei"] = now()
    elif running_tag:
        doc["state"] = "running_%s" % running_tag
    elif finished:
        doc["state"] = "between_arms"
    doc["written_taipei"] = now()
    doc["watcher"] = "reseed_phase1_status_watcher_20261226.py"
    write_json(STATUS, doc)
    print(now(), doc["state"], "finished=%d failed=%d" % (finished, failed))

def main():
    while True:
        try:
            refresh()
        except Exception as exc:
            print(now(), "watcher_error", type(exc).__name__, exc)
        # stop if finished or failed terminal and no runner
        try:
            doc = read_json(STATUS)
            if doc.get("state") == "finished" or str(doc.get("state","")).startswith("stopped_after_failure"):
                # ensure no runner left
                import subprocess
                rc = subprocess.call(["pgrep", "-f", "run10_stage2_cal_runner_r2.py"], stdout=subprocess.DEVNULL)
                if rc != 0:
                    print(now(), "watcher_exit", doc.get("state"))
                    break
        except Exception:
            pass
        time.sleep(60)

if __name__ == "__main__":
    main()
