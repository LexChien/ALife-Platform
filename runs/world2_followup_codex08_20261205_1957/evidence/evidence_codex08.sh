set -u
cd ~/Documents/ALife-Platform
F=$(cat /tmp/andreeva_followup_dir); E=$F/evidence; mkdir -p $E/measure_old $E/measure_new
[ -e runs/HEAVY_JOB.lock ] && { echo "HEAVY_JOB.lock present, abort"; cat runs/HEAVY_JOB.lock; exit 3; }
ON=runs/world2_death_rule_test_20261205_1137/on_runs/20261205_1149_ruleon_035046e5
OFF=runs/world2/20261205_0358_live_530c07fe
fp(){ find "$1" -printf '%P %s %T@\n' | sort | sha256sum | cut -c1-64; }
echo "OFF fingerprint before: $(fp $OFF)"; echo "ON fingerprint before: $(fp $ON)"
for r in $OFF $ON; do
  .venv/bin/python $F/backup/tools_world2_viewer_measure_run.py $r --out $E/measure_old > $E/measure_old/$(basename $r).stdout 2>&1; echo "old $(basename $r) rc=$?"
  .venv/bin/python tools/world2_viewer/measure_run.py $r --out $E/measure_new > $E/measure_new/$(basename $r).stdout 2>&1; echo "new $(basename $r) rc=$?"
done
.venv/bin/python - $E <<'PY'
import json,sys,pathlib
E=pathlib.Path(sys.argv[1])
def strip(o):
    if isinstance(o,dict): return {k:strip(v) for k,v in o.items() if k not in ("measured_at_utc","measure_wall_s")}
    if isinstance(o,list): return [strip(x) for x in o]
    return o
for f in sorted((E/"measure_old").glob("*_measure.json")):
    a=json.loads(f.read_text()); b=json.loads((E/"measure_new"/f.name).read_text())
    diff=[k for k in set(a)|set(b) if strip(a.get(k))!=strip(b.get(k))]
    print(f.name, "status_old=",a.get("status","OK"), "status_new=",b.get("status","OK"), "differing_top_keys=",sorted(diff))
    for k in sorted(diff): print("  ",k,"old=",json.dumps(a.get(k))[:200],"new=",json.dumps(b.get(k))[:200])
PY
for r in $ON $OFF; do
  [ -d $r/sealed ] || { echo "$(basename $r) not sealed, inspect skipped"; continue; }
  b=$(fp $r); .venv/bin/python tools/world2_artificial_death_check.py inspect $r --out $E/inspect_$(basename $r).json > $E/inspect_$(basename $r).stdout 2>&1; rc=$?; a=$(fp $r)
  echo "inspect $(basename $r) rc=$rc fingerprint_before=$b after=$a same=$([ $a = $b ] && echo yes || echo NO)"
  ls $r | grep -E "wal|shm|journal$" ; ls $r/sealed | grep -E "wal|shm|lock|journal$"
done
echo "OFF fingerprint after: $(fp $OFF)"; echo "ON fingerprint after: $(fp $ON)"
