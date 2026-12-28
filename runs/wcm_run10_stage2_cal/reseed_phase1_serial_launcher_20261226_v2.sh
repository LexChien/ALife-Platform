#!/bin/bash
# RUN10-STAGE2-CAL-RESEED-20261226-01 Phase-1 serial launcher
# Signer: GrokBot ALife (Andreeva)
# Written: 2026-12-26 Asia/Taipei
# Runs A1->A2->A3->A4 one-at-a-time. Each child acquires/releases HEAVY_JOB.lock.
set -u
ROOT="$HOME/Documents/ALife-Platform"
cd "$ROOT" || exit 1
PY="$ROOT/third_party/wcm_run3_clean/envs/lm25/bin/python"
RUNNER="$ROOT/prep_ops/run10_stage2_cal_runner_r2.py"
OUT_BASE="$ROOT/runs/wcm_run10_stage2_cal"
STAMP=$(date +%Y%m%d_%H%M%S)
STATUS="$OUT_BASE/RUN10_STAGE2_CAL_RESEED_STATUS_${STAMP}.json"
LAUNCH_LOG="$OUT_BASE/runner_launch_reseed_phase1_${STAMP}.log"
export STATUS LAUNCH_LOG STAMP ROOT PY RUNNER OUT_BASE

"$PY" - <<'PY'
import json, os, datetime
from pathlib import Path
tz = datetime.timezone(datetime.timedelta(hours=8))
now = datetime.datetime.now(tz).isoformat(timespec="seconds")
stamp = os.environ["STAMP"]
status_path = Path(os.environ["STATUS"])
arms = [
  {"order":1,"arm_id":"A0_ec","k_ec":0.44,"n_ec":6,"ec_ref":0.75,"cal_tag":"A1_k044_n6","seed":20261207,"state":"queued"},
  {"order":2,"arm_id":"A0_ec","k_ec":0.46,"n_ec":6,"ec_ref":0.75,"cal_tag":"A2_k046_n6","seed":20261207,"state":"queued"},
  {"order":3,"arm_id":"A0_ec","k_ec":0.48,"n_ec":6,"ec_ref":0.75,"cal_tag":"A3_k048_n6","seed":20261207,"state":"queued","note":"MAIN"},
  {"order":4,"arm_id":"A0_ec","k_ec":0.50,"n_ec":6,"ec_ref":0.75,"cal_tag":"A4_k050_n6","seed":20261207,"state":"queued"},
]
doc = {
  "case_id":"RUN10-STAGE2-CAL-RESEED-20261226-01",
  "signer":"GrokBot ALife (Andreeva)",
  "phase":"reseed_phase1_A0_ec",
  "seed":20261207,
  "n_ec":6,"ec_ref":0.75,
  "order":["A1_k044_n6","A2_k046_n6","A3_k048_n6","A4_k050_n6"],
  "arms":arms,
  "arms_done":[],
  "state":"starting",
  "started_taipei":now,
  "written_taipei":now,
  "status_file":str(status_path),
  "launch_log":os.environ["LAUNCH_LOG"],
  "stamp":stamp,
  "launcher":"reseed_phase1_serial_launcher_20261226_v2.sh",
}
status_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
print(str(status_path))
PY

update_status() {
  local idx="$1" state="$2" extra_json="${3:-{}}"
  STATUS_PATH="$STATUS" IDX="$idx" ST="$state" EXTRA="$extra_json" "$PY" - <<'PY'
import json, os, datetime
from pathlib import Path
tz = datetime.timezone(datetime.timedelta(hours=8))
now = datetime.datetime.now(tz).isoformat(timespec="seconds")
p = Path(os.environ["STATUS_PATH"])
doc = json.loads(p.read_text(encoding="utf-8"))
idx = int(os.environ["IDX"])
st = os.environ["ST"]
extra = json.loads(os.environ["EXTRA"] or "{}")
for a in doc["arms"]:
    if a["order"] == idx:
        a["state"] = st
        a.update(extra)
        break
if st == "running":
    doc["state"] = "running_%s" % extra.get("cal_tag", idx)
elif st in ("finished", "failed"):
    failed = [a for a in doc["arms"] if a.get("state") == "failed"]
    queued = [a for a in doc["arms"] if a.get("state") == "queued"]
    running = [a for a in doc["arms"] if a.get("state") == "running"]
    if failed and not running and not queued:
        doc["state"] = "stopped_after_failure_%s" % failed[-1].get("cal_tag")
        doc["finished_taipei"] = now
    elif failed and not running:
        doc["state"] = "stopped_after_failure_%s" % failed[-1].get("cal_tag")
        doc["finished_taipei"] = now
    elif queued:
        doc["state"] = "between_arms"
    else:
        doc["state"] = "finished"
        doc["finished_taipei"] = now
doc["written_taipei"] = now
tmp = p.with_suffix(".json.tmp")
tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
tmp.replace(p)
PY
}

run_one() {
  local idx="$1" k="$2" tag="$3"
  local arm_log="$OUT_BASE/runner_launch_reseed_${tag}_$(date +%Y%m%d_%H%M%S).log"
  echo "[RESEED] $(date '+%F %T %z') START order=$idx tag=$tag k_ec=$k" | tee -a "$LAUNCH_LOG"
  update_status "$idx" "running" "{\"cal_tag\":\"$tag\",\"k_ec\":$k,\"launch_log\":\"$arm_log\",\"started_taipei\":\"$(date -Iseconds)\"}"
  local waited=0
  while [ -e "$ROOT/runs/HEAVY_JOB.lock" ]; do
    echo "[RESEED] waiting for HEAVY_JOB.lock to clear (waited=${waited}s)" | tee -a "$LAUNCH_LOG"
    sleep 30
    waited=$((waited+30))
    if [ "$waited" -gt 86400 ]; then
      echo "[RESEED] FATAL: lock held >24h" | tee -a "$LAUNCH_LOG"
      update_status "$idx" "failed" "{\"error\":\"lock_timeout\"}"
      exit 2
    fi
  done
  "$PY" "$RUNNER" --arms A0_ec --k-ec "$k" --n-ec 6 --cal-tag "$tag" >"$arm_log" 2>&1
  local rc=$?
  echo "[RESEED] $(date '+%F %T %z') DONE order=$idx tag=$tag rc=$rc log=$arm_log" | tee -a "$LAUNCH_LOG"
  local child_status
  child_status=$(ls -1t "$OUT_BASE"/RUN10_STAGE2_CAL_STATUS_*.json 2>/dev/null | head -1 || true)
  if [ "$rc" -eq 0 ]; then
    update_status "$idx" "finished" "{\"cal_tag\":\"$tag\",\"k_ec\":$k,\"rc\":0,\"child_status\":\"$child_status\",\"launch_log\":\"$arm_log\",\"finished_taipei\":\"$(date -Iseconds)\"}"
  else
    update_status "$idx" "failed" "{\"cal_tag\":\"$tag\",\"k_ec\":$k,\"rc\":$rc,\"child_status\":\"$child_status\",\"launch_log\":\"$arm_log\",\"finished_taipei\":\"$(date -Iseconds)\"}"
    echo "[RESEED] STOP after failure tag=$tag rc=$rc" | tee -a "$LAUNCH_LOG"
    exit "$rc"
  fi
}

{
  echo "[RESEED] launcher start $(date -Iseconds) STATUS=$STATUS"
  echo "[RESEED] runner sha: $(sha256sum "$RUNNER")"
  echo "[RESEED] communicate sha: $(sha256sum "$ROOT/third_party/wcm/full/prep_run10_stage2/communicate_run10_stage2_cal.py")"
  run_one 1 0.44 A1_k044_n6
  run_one 2 0.46 A2_k046_n6
  run_one 3 0.48 A3_k048_n6
  run_one 4 0.50 A4_k050_n6
  echo "[RESEED] all four finished $(date -Iseconds)"
} >>"$LAUNCH_LOG" 2>&1
