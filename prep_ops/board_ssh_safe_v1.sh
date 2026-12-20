#!/usr/bin/env bash
# board_ssh_safe_v1.sh — Mac-side single entry point for commands on the Jetson board.
# Mac 端統一連板入口 v1。簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-11 23:30 Asia/Taipei。
# 依據：李雅英 2026-12-11 23:22 裁定第 1 點（Lex 授權的統籌）。
#
# Usage:  board_ssh_safe_v1.sh --caller NAME [--strict] [--dry-run] -- 'remote command'
#   --caller   who is calling (also from $BOARD_SSH_CALLER); recorded in log/board_ssh_safe_calls.jsonl
#   --strict   always require the read-only whitelist (default: only while a run / HEAVY_JOB.lock is active)
#   --dry-run  classify only; never connect
# Behaviour (one ssh call):
#   1. on the board: read MemAvailable; < 3072 MiB -> refuse at once (exit 75), nothing is queued
#   2. run active (runs/HEAVY_JOB.lock or run processes) or --strict: only the read-only whitelist is allowed (exit 77
#      otherwise) and any csv / _csv_chunks / xlsx / counts_ / SA_ / Flux_ / git / pandas / python token is refused
#   3. the command runs under `nice -n 19`, `ulimit -v 1572864` (KB), and its oom_score_adj is raised to 1000
#   4. every call appends one line to log/board_ssh_safe_calls.jsonl (time, caller, command, result, rc, meta)
#   sudo is always refused (exit 76), also `sudo -n`.
# Rules of use: while a run is going, nothing on the board reads CSV, chunks or xlsx and nothing runs git;
#   analysis is always copied to the Mac first and computed there.
# Exit codes: 75 low memory, 76 hard refusal (sudo), 77 policy refusal, 78 limits not applied, 64 usage, else the remote rc.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
LOGFILE="${BOARD_SSH_LOG:-$ROOT/log/board_ssh_safe_calls.jsonl}"
SSH_BIN="${BOARD_SSH_BIN:-ssh}"
HOST="${BOARD_HOST:-alife-ubuntu}"
PY="${BOARD_PY:-python3}"
CALLER="${BOARD_SSH_CALLER:-}"
STRICT=0; DRY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --caller) CALLER="${2:-}"; shift 2;;
    --strict) STRICT=1; shift;;
    --dry-run) DRY=1; shift;;
    --) shift; break;;
    *) echo "usage: $0 --caller NAME [--strict] [--dry-run] -- 'remote command'" >&2; exit 64;;
  esac
done
CMD="${*:-}"
if [ -z "$CMD" ]; then echo "usage: $0 --caller NAME [--strict] [--dry-run] -- 'remote command'" >&2; exit 64; fi
[ -n "$CALLER" ] || CALLER="unspecified(mac_ppid=$PPID)"
CALLER_SAFE="$(printf %s "$CALLER" | tr -c 'A-Za-z0-9_.@:=()-' '_')"
log() { "$PY" -B "$HERE/board_ssh_safe_v1_policy.py" log --file "$LOGFILE" --caller "$CALLER" --cmd "$CMD" --result "$1" --rc "$2" --meta "${3:-}"; }
VERDICT="$("$PY" -B "$HERE/board_ssh_safe_v1_policy.py" classify "$CMD")"
field() { printf %s "$VERDICT" | "$PY" -c 'import json,sys; v=json.load(sys.stdin); x=v.get(sys.argv[1]); print("" if x is None else (",".join(x) if isinstance(x,list) else x))' "$1"; }
HARD="$(field hard_refuse)"
if [ -n "$HARD" ]; then echo "BSS_REFUSED hard: $HARD" >&2; log "refused_hard" 76 "$HARD"; exit 76; fi
WL=0; [ "$(printf %s "$VERDICT" | "$PY" -c 'import json,sys; print(1 if json.load(sys.stdin)["whitelisted"] else 0)')" = 1 ] && WL=1
DEN="$(field denied_tokens)"; [ -n "$DEN" ] || DEN="-"
if [ "$DRY" = 1 ]; then printf '%s\n' "$VERDICT"; log "dry_run_classified" 0 "wl=$WL denied=$DEN"; exit 0; fi
G64="$(base64 < "$HERE/board_ssh_safe_v1_guard.sh" | tr -d '\n')"
C64="$(printf %s "$CMD" | base64 | tr -d '\n')"
ERRF="$(mktemp -t bss_err.XXXXXX)"
$SSH_BIN -o BatchMode=yes -o ConnectTimeout=8 -o ClearAllForwardings=yes -T "$HOST" \
  "printf %s '$G64' | base64 -d | bash -s -- '$C64' $WL '$DEN' $STRICT '$CALLER_SAFE'" 2> "$ERRF"
RC=$?
META="$(grep -m1 '^BSS_META ' "$ERRF" | sed 's/^BSS_META //')"
grep -v '^BSS_META ' "$ERRF" >&2
case "$RC" in
  75) RES="refused_low_memory";;
  77) RES="refused_policy";;
  78) RES="refused_limits_not_applied";;
  255) RES="ssh_failed";;
  0) RES="ok";;
  *) RES="remote_nonzero";;
esac
log "$RES" "$RC" "$META"
rm -f "$ERRF"
exit "$RC"
