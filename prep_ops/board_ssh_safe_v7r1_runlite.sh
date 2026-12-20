#!/usr/bin/env bash
# board_ssh_safe_v7r1_runlite.sh — Mac-side entry of the run-time minimal read-only mode (only while a formal run / HEAVY_JOB.lock is active).
# Mac 端 v7r1：run 進行中專用最輕唯讀模式入口（v7 runlite 的修正版）。簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 10:19 Asia/Taipei（實際寫檔時間）。
# 依據：GrokBot 李雅英 2026-12-12 10:15 複審的 v7r1 要求 1–4。全新檔案；v7 與 v1–v6 不動；尚未被任何 routine 採用，不部署。
#
# Usage: board_ssh_safe_v7r1_runlite.sh --caller NAME -- 'cat /proc/meminfo' | 'ps' | 'tail -n N PATH'
#   PATH (relative to the project root, or under ${ALIFE_BOARD_ROOT}/ from the environment or .env) must be one of
#     third_party/wcm/full/prep_run8/status/RUN8A_WAITER_STATUS_v6r3.jsonl
#     third_party/wcm/full/prep_run8B/status/RUN8B_WAITER_STATUS[A-Za-z0-9._-]*.jsonl      (character class, not a shell glob)
#     third_party/wcm/full/prep_run8/status/run8A_v6_stdout_[A-Za-z0-9._-]+.log
#     runs/wcm_run8A/[A-Za-z0-9._-]+.log                                                  (first level only)
#   N is 1..50. ps runs with fixed columns (pid,ppid,etime,stat,rss,args; lines cut at 300 chars, at most 400 lines).
# Board side: HEAVY_JOB.lock must exist; MemAvailable >= 2560 MiB (else 75); the opened descriptor must be a regular file at the expected real path (else 77);
#   the read is bounded (last 64 KiB, at most N lines), there is no file-size gate;
#   MemAvailable before and after the read is written to the call log.
# At most one call that reaches the board per 10 minutes (shared by every caller on this Mac; append-only timestamp file under an fcntl lock); rate-limited: 73 (not 75, not 79).
# Exit codes: 0 ok, 64 usage, 73 rate limit / rate state unusable, 75 low memory or meminfo unreadable (board), 77 refused, 78 timeout missing on the board, 124 Mac-side timeout, 255 ssh failed.
set -u
export LC_ALL=C
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"

# Local .env (repo root, untracked): provides ALIFE_* variables; existing environment variables win.
_ALIFE_ENV_FILE="$ROOT/.env"
if [ -f "$_ALIFE_ENV_FILE" ]; then
  while IFS= read -r _alife_line || [ -n "$_alife_line" ]; do
    case "$_alife_line" in ''|'#'*) continue;; esac
    _alife_line="${_alife_line#export }"
    case "$_alife_line" in *=*) ;; *) continue;; esac
    _alife_key="${_alife_line%%=*}"
    _alife_val="${_alife_line#*=}"
    _alife_key="${_alife_key//[[:space:]]/}"
    case "$_alife_val" in
      \"*\") _alife_val="${_alife_val#\"}"; _alife_val="${_alife_val%\"}";;
      \'*\') _alife_val="${_alife_val#\'}"; _alife_val="${_alife_val%\'}";;
    esac
    if [ -n "$_alife_key" ] && [ -z "${!_alife_key+x}" ]; then
      export "$_alife_key=$_alife_val"
    fi
  done < "$_ALIFE_ENV_FILE"
fi
unset _ALIFE_ENV_FILE _alife_line _alife_key _alife_val
LOGFILE="${BOARD_SSH_LOG:-$ROOT/log/board_ssh_safe_calls.jsonl}"
STATE="${BSS_RUNLITE_STATE:-$ROOT/log/board_ssh_safe_v7r1_runlite_calls.txt}"
SSH_BIN="${BOARD_SSH_BIN:-ssh}"
HOST="${BOARD_HOST:-alife-ubuntu}"
PY="${BOARD_PY:-python3}"
CALLER="${BOARD_SSH_CALLER:-}"
INTERVAL=600
BOARD_PREFIX="${ALIFE_BOARD_ROOT:-$ROOT}"
BOARD_PREFIX="${BOARD_PREFIX%/}/"
USAGE="usage: $0 --caller NAME -- 'cat /proc/meminfo' | 'ps' | 'tail -n N PATH'"
while [ $# -gt 0 ]; do
  case "$1" in
    --caller) CALLER="${2:-}"; shift 2;;
    --) shift; break;;
    *) echo "$USAGE" >&2; exit 64;;
  esac
done
CMD="${*:-}"
[ -n "$CMD" ] || { echo "$USAGE" >&2; exit 64; }
[ -n "$CALLER" ] || CALLER="unspecified(mac_ppid=$PPID)"
POL="$HERE/board_ssh_safe_v7_policy.py"   # only its "log" sub-command is used (accepted v7 file, unchanged)
log() { "$PY" -B "$POL" log --file "$LOGFILE" --caller "$CALLER" --cmd "$CMD" --result "$1" --rc "$2" --meta "v=7r1runlite ${3:-}"; }
refuse() { echo "BSS_REFUSED runlite: $1" >&2; log "refused_policy" 77 "local=$1"; exit 77; }

# 1. exact command forms only (checked on the Mac, checked again on the board)
case "$CMD" in *[!A-Za-z0-9\ ._/-]*) refuse "not_whitelisted (only: cat /proc/meminfo | ps | tail -n N PATH)";; esac
read -r -a W <<< "$CMD"
MODE=""; N=0; REL="-"
if [ "${#W[@]}" = 2 ] && [ "${W[0]}" = cat ] && [ "${W[1]}" = /proc/meminfo ]; then MODE=meminfo
elif [ "${#W[@]}" = 1 ] && [ "${W[0]}" = ps ]; then MODE=ps
elif [ "${#W[@]}" = 4 ] && [ "${W[0]}" = tail ] && [ "${W[1]}" = -n ]; then
  MODE=tail; N="${W[2]}"; REL="${W[3]}"
  case "$N" in ''|*[!0-9]*) refuse "bad_line_count";; esac
  N=$((10#$N))
  { [ "$N" -ge 1 ] && [ "$N" -le 50 ]; } || refuse "line_count_not_1_to_50"
  case "$REL" in "$BOARD_PREFIX"*) REL="${REL#"$BOARD_PREFIX"}";; esac
  RX='^(third_party/wcm/full/prep_run8/status/RUN8A_WAITER_STATUS_v6r3\.jsonl|third_party/wcm/full/prep_run8B/status/RUN8B_WAITER_STATUS[A-Za-z0-9._-]*\.jsonl|third_party/wcm/full/prep_run8/status/run8A_v6_stdout_[A-Za-z0-9._-]+\.log|runs/wcm_run8A/[A-Za-z0-9._-]+\.log)$'
  [[ "$REL" =~ $RX ]] || refuse "path_not_whitelisted"
  case "/$REL/" in */./*|*/../*) refuse "path_not_whitelisted";; esac
else
  refuse "not_whitelisted (only: cat /proc/meminfo | ps | tail -n N PATH)"
fi

# 2. at most one board call per 10 minutes (append-only file, fcntl lock; the slot is taken before ssh starts)
WAIT="$("$PY" -B - "$STATE" "$INTERVAL" "$CALLER" <<'PYEOF'
import fcntl, os, sys, time
path, interval, caller = sys.argv[1], int(sys.argv[2]), sys.argv[3]
fd = os.open(path + ".lock", os.O_RDWR | os.O_CREAT, 0o600)
fcntl.flock(fd, fcntl.LOCK_EX)
now = time.time()
last = 0.0
try:
    with open(path, "rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - 4096))
        rows = [x for x in f.read().decode("utf-8", "replace").splitlines() if x.strip()]
    if rows:
        last = float(rows[-1].split()[0])
except (OSError, ValueError, IndexError):
    pass
gap = now - last
if 0 <= gap < interval:
    print(int(interval - gap) + 1)
    sys.exit(0)
with open(path, "a", encoding="utf-8") as f:
    f.write("%.3f %s %s\n" % (now, time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(now)), caller.replace(" ", "_")))
print(0)
PYEOF
)" || { echo "BSS_REFUSED runlite: rate_limit_state_unusable (rc 73)" >&2; log "refused_rate_state" 73 ""; exit 73; }
if [ "$WAIT" != 0 ]; then
  echo "BSS_RATE_LIMITED runlite: at most one call per 10 minutes; next allowed in $WAIT s" >&2
  log "refused_rate_limited" 73 "wait_s=$WAIT"; exit 73
fi

# 3. board call: the fixed board-side script goes on stdin; the arguments are already restricted to [A-Za-z0-9._/-]
TO=""; command -v timeout >/dev/null 2>&1 && TO="timeout -k 2 40"
ERRF="$(mktemp -t bss_runlite_err.XXXXXX)"
$TO $SSH_BIN -o BatchMode=yes -o ConnectTimeout=8 -o ClearAllForwardings=yes -T "$HOST" \
  "bash -s -- '$MODE' '$N' '$REL'" < "$HERE/board_ssh_safe_v7r1_runlite_remote.sh" 2> "$ERRF"
RC=$?
META="$(grep -m1 '^BSS_META ' "$ERRF" | sed 's/^BSS_META //')"
grep -v '^BSS_META ' "$ERRF" >&2
case "$RC" in
  0) RES="ok";; 73) RES="refused_rate_limited";; 75) RES="refused_low_memory";; 77) RES="refused_policy";; 78) RES="refused_limits_not_applied";;
  124) RES="timeout";; 255) RES="ssh_failed";; *) RES="remote_nonzero";;
esac
log "$RES" "$RC" "$META"
rm -f "$ERRF"
exit "$RC"
