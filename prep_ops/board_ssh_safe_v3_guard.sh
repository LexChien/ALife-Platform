# board_ssh_safe_v3 remote guard (runs on the board, fed through `bash -s`). Not executable on its own.
# 簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 00:55 Asia/Taipei。依據：GrokBot 李雅英 2026-12-12 00:28 對 v2 的複核（不通過）。v1、v2 不動。
# args: $1 base64(command)  $2 whitelisted(0/1, Mac claim)  $3 denied tokens (Mac claim, comma list or -)  $4 strict(0/1)  $5 caller
#       $6 light(0/1, Mac claim)  $7 base64(policy.py)
# v3: the guard does NOT trust $2/$3/$6. It re-classifies the command itself with the shipped policy (python3, stdin script) and uses its own
#     verdict; any disagreement is only recorded in BSS_META (reclass=match|mismatch). If the re-classification cannot be done -> exit 79 (fail closed).
# Gate: light -> MemAvailable >= 2560 MiB ; normal -> >= 3072 MiB. meminfo missing / duplicated / not "MemAvailable: <digits> kB" -> exit 75.
# Light tier: cat / tail only read REGULAR files (readlink -f + test -f; symlinks, devices, FIFOs, sockets, /proc /dev /sys refused), fixed /proc
#     reads go through a hard-coded whitelist, tail output is cut at 65536 bytes, total output at 262144 bytes, hard timeout 10 s.
# Normal tier: v2 limits kept (cat of a file > 1 MiB refused) plus: cat refuses devices / FIFOs / sockets, timeout 60 s (run active or --strict) / 600 s (idle).
set -u
CMD64=$1; WL_IN=$2; DEN_IN=$3; STRICT=$4; CALLER=$5; LIGHT_IN=${6:-0}; POL64=${7:-}
ROOT=${BSS_ROOT:-$HOME/Documents/ALife-Platform}
MEMF=${BSS_MEMINFO:-/proc/meminfo}
PYBIN=${BSS_PY:-python3}
GATE_NORMAL_MIB=3072
GATE_LIGHT_MIB=2560
TIMEOUT_LIGHT_S=10
TIMEOUT_NORMAL_ACTIVE_S=60
TIMEOUT_NORMAL_IDLE_S=600
# test hooks may only LOWER a timeout, never raise it
clamp() { case "${2:-}" in ''|*[!0-9]*) echo "$1";; *) if [ "$2" -ge 1 ] && [ "$2" -le "$1" ]; then echo "$2"; else echo "$1"; fi;; esac; }
TIMEOUT_LIGHT_S=$(clamp "$TIMEOUT_LIGHT_S" "${BSS_TIMEOUT_LIGHT:-}")
TIMEOUT_NORMAL_ACTIVE_S=$(clamp "$TIMEOUT_NORMAL_ACTIVE_S" "${BSS_TIMEOUT_NORMAL_ACTIVE:-}")
TIMEOUT_NORMAL_IDLE_S=$(clamp "$TIMEOUT_NORMAL_IDLE_S" "${BSS_TIMEOUT_NORMAL_IDLE:-}")
meta() { echo "BSS_META tier=${TIER:-unclassified} gate_mib=${GATE_MIB:-$GATE_LIGHT_MIB} avail_mib=${avail_mib:--1} active=${active:-0} why=${why:--} strict=$STRICT wl=${WL:-?} claim_wl=$WL_IN claim_light=$LIGHT_IN reclass=${RECLASS:-none} timeout_s=${TMO:--} caller=$CALLER" >&2; }

# ---- 1. memory: strict parse, fail closed (rc 75) ----
avail_mib=-1
n_ma=$(grep -c '^MemAvailable:' "$MEMF" 2>/dev/null); n_ma=${n_ma:-0}
ma_line=$(grep -m1 '^MemAvailable:' "$MEMF" 2>/dev/null)
re_ma='^MemAvailable:[[:space:]]+([0-9]{1,12})[[:space:]]+kB[[:space:]]*$'
if [ "$n_ma" != 1 ] || ! [[ $ma_line =~ $re_ma ]]; then
  meta; echo "BSS_REFUSED meminfo_malformed: MemAvailable line count=$n_ma or format invalid in $MEMF (refused, not queued)" >&2; exit 75
fi
avail_kb=${BASH_REMATCH[1]}
avail_mib=$(( avail_kb / 1024 ))
if [ "$avail_mib" -lt "$GATE_LIGHT_MIB" ]; then
  GATE_MIB=$GATE_LIGHT_MIB; TIER=unclassified; meta
  echo "BSS_REFUSED low_memory: MemAvailable ${avail_mib} MiB < ${GATE_LIGHT_MIB} MiB (lowest gate; nothing classified or run; refused, not queued)" >&2; exit 75
fi

# ---- 2. limits on this guard + its python helper ----
if [ "${BSS_SKIP_ULIMIT:-0}" != 1 ]; then ulimit -v 1572864 || { echo "BSS_REFUSED ulimit_failed" >&2; exit 78; }; fi
command -v timeout >/dev/null 2>&1 || { echo "BSS_REFUSED timeout_command_missing (coreutils timeout is required)" >&2; exit 78; }

# ---- 3. re-classify on the board (do not trust the Mac-side flags) ----
CMD=$(printf %s "$CMD64" | base64 -d 2>/dev/null)
if [ -z "$POL64" ] || [ -z "$CMD" ]; then echo "BSS_REFUSED reclassify_failed: no policy or empty command" >&2; exit 79; fi
RE=$(printf %s "$POL64" | base64 -d 2>/dev/null | "$PYBIN" -B - classify-env "$CMD" 2>/dev/null)
HARD=; ENC=; WL=; LIGHT=; DEN=; OKV=
while IFS== read -r k v; do
  case "$k" in HARD) HARD=$v;; ENC) ENC=$v;; WL) WL=$v;; LIGHT) LIGHT=$v;; DEN) DEN=$v;; OK) OKV=$v;; esac
done <<< "$RE"
case "$WL$LIGHT" in 00|01|10|11) ;; *) OKV=0;; esac
if [ "$OKV" != 1 ] || [ -z "$DEN" ]; then echo "BSS_REFUSED reclassify_failed: board-side policy gave no usable verdict (python3 / policy problem); failing closed" >&2; exit 79; fi
RECLASS=match
[ "$WL" = "$WL_IN" ] && [ "$LIGHT" = "$LIGHT_IN" ] && [ "$DEN" = "$DEN_IN" ] || RECLASS=mismatch
if [ -n "$HARD" ]; then meta; echo "BSS_REFUSED hard: sudo is never allowed" >&2; exit 76; fi
if [ -n "$ENC" ]; then meta; echo "BSS_REFUSED encoding_or_wrapper (board-side): $ENC" >&2; exit 77; fi
if [ "$LIGHT" = 1 ]; then GATE_MIB=$GATE_LIGHT_MIB; TIER=light; else GATE_MIB=$GATE_NORMAL_MIB; TIER=normal; fi

# ---- 4. run state + tier gate ----
active=0; why=""
if [ -e "$ROOT/runs/HEAVY_JOB.lock" ]; then active=1; why="HEAVY_JOB.lock"; fi
if [ "${BSS_FAKE_RUN:-0}" = 1 ]; then active=1; why="${why:+$why,}fake_run(test)"; fi
if [ "${BSS_NO_PGREP:-0}" != 1 ] && pgrep -f '(run7_engine|run7_child|run7_start|run7_launch|run8_engine|run8_child|run8A?_start|run8B_start|run8B_launch|run3_abort_monitor|ode_witness|run_cmeode_seeded|full_cycle_run3)[A-Za-z0-9_]*\.py' >/dev/null 2>&1; then
  active=1; why="${why:+$why,}run_process"
fi
if [ "$active" = 1 ] || [ "$STRICT" = 1 ]; then TMO_N=$TIMEOUT_NORMAL_ACTIVE_S; else TMO_N=$TIMEOUT_NORMAL_IDLE_S; fi
if [ "$TIER" = light ]; then TMO=$TIMEOUT_LIGHT_S; else TMO=$TMO_N; fi
meta
if [ "$avail_mib" -lt "$GATE_MIB" ]; then
  echo "BSS_REFUSED low_memory: MemAvailable ${avail_mib} MiB < ${GATE_MIB} MiB (tier=$TIER; refused, not queued)" >&2
  exit 75
fi
if [ "$active" = 1 ] || [ "$STRICT" = 1 ]; then
  if [ "$WL" != 1 ]; then
    echo "BSS_REFUSED not_whitelisted: a formal run or HEAVY lock is active (active=$active why=${why:--} strict=$STRICT); only read-only whitelist commands are allowed (board-side verdict)" >&2
    exit 77
  fi
  if [ "$DEN" != "-" ]; then
    echo "BSS_REFUSED denied_tokens: $DEN (no csv/chunks/xlsx/git/python analysis on the board while a run is active; copy to the Mac first)" >&2
    exit 77
  fi
fi

# ---- 5. execution: nice 19, timeout, memory limit, oom_score_adj 1000, stdin from /dev/null ----
IFS= read -r -d '' INNER <<'EOS' || true
if [ "${BSS_SKIP_ULIMIT:-0}" != 1 ]; then ulimit -v 1572864 || { echo "BSS_REFUSED ulimit_failed" >&2; exit 78; }; fi
{ echo 1000 > /proc/$$/oom_score_adj; } 2>/dev/null || true
TIER=${BSS_TIER:-normal}
CAP=65536
CAPN=1048576
_refuse() { echo "BSS_REFUSED $1" >&2; }
_resolve_reg() {
  local f=$1 r
  case "$f" in ""|-*) _refuse "bad_path: $f"; return 77;; esac
  if [ -L "$f" ]; then _refuse "symlink_not_allowed: $f"; return 77; fi
  r=$(readlink -f -- "$f" 2>/dev/null) || r=""
  if [ -z "$r" ]; then _refuse "unresolvable_path: $f"; return 77; fi
  case "$r" in /proc|/proc/*|/dev|/dev/*|/sys|/sys/*) _refuse "special_path_not_allowed: $f -> $r"; return 77;; esac
  if [ -L "$r" ] || [ ! -f "$r" ] || [ -p "$r" ] || [ -c "$r" ] || [ -b "$r" ] || [ -S "$r" ]; then _refuse "not_a_regular_file: $f"; return 77; fi
  REG=$r
  return 0
}
_proc_ok() {
  case "$1" in /proc/meminfo|/proc/loadavg|/proc/uptime|/proc/swaps|/proc/stat|/proc/vmstat|/proc/pressure/memory|/proc/pressure/cpu|/proc/pressure/io) return 0;; esac
  local re='^/proc/([0-9]+|self)/(status|limits|oom_score_adj|oom_score|stat|statm|cmdline)$'
  [[ $1 =~ $re ]]
}
if [ "$TIER" = light ]; then
  cat() {
    local f sz i=0 rc=0
    local -a regs=() kinds=()
    if [ $# -lt 1 ] || [ $# -gt 4 ]; then _refuse "light_cat_needs_1_to_4_files"; return 77; fi
    for f in "$@"; do
      if _proc_ok "$f"; then regs[$i]=$f; kinds[$i]=proc
      else
        _resolve_reg "$f" || return 77
        sz=$(command wc -c < "$REG"); sz=${sz//[[:space:]]/}
        if [ "${sz:-0}" -gt "$CAP" ]; then _refuse "cat_file_over_${CAP}_bytes: $f"; return 77; fi
        regs[$i]=$REG; kinds[$i]=file
      fi
      i=$((i+1))
    done
    i=0
    for f in "${regs[@]}"; do
      command head -c "$CAP" < "$f" || rc=$?
      i=$((i+1))
    done
    return $rc
  }
  tail() {
    local n="" f="" nf=0 a rc
    while [ $# -gt 0 ]; do
      a=$1
      case "$a" in
        -n) n=${2:-}; if [ $# -ge 2 ]; then shift 2; else shift; fi;;
        -n[0-9]*) n=${a#-n}; shift;;
        -[0-9]*) n=${a#-}; shift;;
        -*) _refuse "light_tail_option_not_allowed: $a"; return 77;;
        *) f=$a; nf=$((nf+1)); shift;;
      esac
    done
    case "$n" in ""|*[!0-9]*) _refuse "light_tail_needs_numeric_n"; return 77;; esac
    if [ "$n" -lt 1 ] || [ "$n" -gt 50 ]; then _refuse "light_tail_n_out_of_range_1_50"; return 77; fi
    if [ "$nf" -eq 0 ]; then command tail -n "$n" | command head -c "$CAP"; rc=${PIPESTATUS[0]}; [ "$rc" -eq 141 ] && rc=0; return $rc; fi
    if [ "$nf" -ne 1 ]; then _refuse "light_tail_needs_exactly_one_file"; return 77; fi
    _resolve_reg "$f" || return 77
    command tail -n "$n" < "$REG" | command head -c "$CAP"
    rc=${PIPESTATUS[0]}
    [ "$rc" -eq 141 ] && rc=0
    return $rc
  }
else
  cat() {
    local f r sz
    for f in "$@"; do
      case "$f" in
        -*) ;;
        *)
          r=$(readlink -f -- "$f" 2>/dev/null) || r=$f
          case "$r" in /proc/*|/sys/*) continue;; esac
          if [ -c "$r" ] || [ -b "$r" ] || [ -p "$r" ] || [ -S "$r" ] || { [ -e "$r" ] && [ ! -f "$r" ] && [ ! -d "$r" ]; }; then _refuse "cat_not_a_regular_file: $f"; return 77; fi
          case "$r" in /dev/*) _refuse "cat_dev_path_refused: $f"; return 77;; esac
          if [ -f "$r" ]; then
            sz=$(command wc -c < "$r"); sz=${sz//[[:space:]]/}
            if [ "${sz:-0}" -gt "$CAPN" ]; then _refuse "cat_file_over_${CAPN}_bytes: $f"; return 77; fi
          fi
          ;;
      esac
    done
    command cat "$@"
  }
fi
CMD=$(printf %s "$1" | base64 -d)
if [ "$TIER" = light ]; then
  eval "$CMD" | command head -c 262144
  rc=${PIPESTATUS[0]}
  [ "$rc" -eq 141 ] && rc=0
  exit "$rc"
fi
eval "$CMD"
EOS
export BSS_TIER=$TIER
exec nice -n 19 timeout -k 2 "$TMO" bash -c "$INNER" bss "$CMD64" </dev/null
