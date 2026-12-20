# board_ssh_safe_v2 remote guard (runs on the board, fed through `bash -s`). Not executable on its own.
# 簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 00:10 Asia/Taipei。依據：李雅英 2026-12-11 23:58 第 3 點（兩段門檻）。
# args: $1 base64(command)  $2 whitelisted(0/1)  $3 denied tokens (comma list or -)  $4 strict(0/1)  $5 caller  $6 light(0/1)
# Gate: light=1 -> MemAvailable >= 2560 MiB ; light=0 -> MemAvailable >= 3072 MiB. Everything else is the v1 guard (limits unchanged).
set -u
CMD64=$1; WL=$2; DEN=$3; STRICT=$4; CALLER=$5; LIGHT=${6:-0}
ROOT=${BSS_ROOT:-$HOME/Documents/ALife-Platform}
MEMF=${BSS_MEMINFO:-/proc/meminfo}
GATE_NORMAL_MIB=3072
GATE_LIGHT_MIB=2560
if [ "$LIGHT" = 1 ]; then GATE_MIB=$GATE_LIGHT_MIB; CAT_CAP=65536; TIER=light; else GATE_MIB=$GATE_NORMAL_MIB; CAT_CAP=1048576; TIER=normal; fi
avail_kb=$(awk '/^MemAvailable:/{print $2}' "$MEMF" 2>/dev/null)
avail_mib=$(( ${avail_kb:-0} / 1024 ))
active=0; why=""
if [ -e "$ROOT/runs/HEAVY_JOB.lock" ]; then active=1; why="HEAVY_JOB.lock"; fi
if [ "${BSS_FAKE_RUN:-0}" = 1 ]; then active=1; why="${why:+$why,}fake_run(test)"; fi
if [ "${BSS_NO_PGREP:-0}" != 1 ] && pgrep -f '(run7_engine|run7_child|run7_start|run7_launch|run8_engine|run8_child|run8A?_start|run8B_start|run8B_launch|run3_abort_monitor|ode_witness|run_cmeode_seeded|full_cycle_run3)[A-Za-z0-9_]*\.py' >/dev/null 2>&1; then
  active=1; why="${why:+$why,}run_process"
fi
echo "BSS_META tier=$TIER gate_mib=$GATE_MIB avail_mib=$avail_mib active=$active why=${why:--} strict=$STRICT wl=$WL caller=$CALLER" >&2
if [ "$avail_mib" -lt "$GATE_MIB" ]; then
  echo "BSS_REFUSED low_memory: MemAvailable ${avail_mib} MiB < ${GATE_MIB} MiB (tier=$TIER; refused, not queued)" >&2
  exit 75
fi
if [ "$active" = 1 ] || [ "$STRICT" = 1 ]; then
  if [ "$WL" != 1 ]; then
    echo "BSS_REFUSED not_whitelisted: a formal run or HEAVY lock is active (active=$active why=${why:--} strict=$STRICT); only read-only whitelist commands are allowed" >&2
    exit 77
  fi
  if [ "$DEN" != "-" ]; then
    echo "BSS_REFUSED denied_tokens: $DEN (no csv/chunks/xlsx/git/python analysis on the board while a run is active; copy to the Mac first)" >&2
    exit 77
  fi
fi
BSS_CAT_CAP=$CAT_CAP exec nice -n 19 bash -c '
if [ "${BSS_SKIP_ULIMIT:-0}" != 1 ]; then ulimit -v 1572864 || { echo "BSS_REFUSED ulimit_failed" >&2; exit 78; }; fi
echo 1000 > /proc/$$/oom_score_adj 2>/dev/null || true
cat() { local f; for f in "$@"; do case "$f" in -*) ;; *) if [ -f "$f" ] && [ "$(stat -L -c %s -- "$f")" -gt "${BSS_CAT_CAP:-1048576}" ]; then echo "BSS_REFUSED cat_file_over_${BSS_CAT_CAP:-1048576}_bytes: $f" >&2; return 77; fi;; esac; done; command cat "$@"; }
eval "$(printf %s "$1" | base64 -d)"
' bss "$CMD64" </dev/null
