#!/usr/bin/env bash
# board_ssh_safe_v3.sh — Mac-side single entry point for commands on the Jetson board, two-tier memory gate + hardened light tier.
# Mac 端統一連板入口 v3。簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 00:58 Asia/Taipei。
# 依據：GrokBot 李雅英 2026-12-12 00:28 對 v2 的複核（不通過；Lex 授權的 ALife 統籌者）。v1、v2 檔案不動；v3 為全新檔案；尚未被任何 routine 採用。
#
# Usage:  board_ssh_safe_v3.sh --caller NAME [--strict] [--dry-run] -- 'remote command'
# Same two tiers as v2 (light >= 2560 MiB, normal >= 3072 MiB, refused at once with exit 75, never queued). What is new in v3:
#   1. light cat / tail read REGULAR files only (readlink -f, then test -f); symlinks, devices, FIFOs, sockets and anything under /proc /dev /sys
#      are refused (exit 77). Fixed /proc reads (meminfo, loadavg, ...) go through a hard-coded whitelist in the guard, not through the file path.
#   2. the guard runs the command under coreutils `timeout` (light 10 s; normal 60 s while a run is active or --strict, 600 s when idle; exit 124).
#   3. light tail output is cut at 65536 bytes (head -c) besides the line limit; whole light output is cut at 262144 bytes.
#   4. while a run / HEAVY_JOB.lock is active (or --strict) the normal tier refuses sort -o / --output / --compress-program and
#      grep -r / -R / --recursive / --dereference-recursive / -d recurse (also combined flags such as -rn).
#   5. meminfo missing / duplicated / malformed -> exit 75. The guard re-classifies the command on the board with the shipped policy and does not
#      trust the WL / LIGHT / DEN values sent from the Mac (exit 79 when it cannot re-classify: fail closed).
# Unchanged from v2: sudo refused (76); encoding / wrapper bypasses refused (77); denied tokens while a run is active (77); nice -n 19,
#   ulimit -v 1572864, oom_score_adj 1000; every call appended to log/board_ssh_safe_calls.jsonl (meta starts with v=3).
# The transport still base64-wraps the guard / policy / command so quoting is safe; that is plumbing inherited from v1/v2, it is not a way
#   for callers to pass encoded commands (encoded commands are refused).
# The board's own abort threshold is not touched. Not for launching engines (ulimit/oom limits are inherited).
# Exit codes: 75 low memory / bad meminfo, 76 sudo, 77 policy / encoding / file-type refusal, 78 limits or timeout command missing,
#   79 board-side re-classification failed, 124 timeout, 64 usage, else remote rc.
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
POL="$HERE/board_ssh_safe_v3_policy.py"
log() { "$PY" -B "$POL" log --file "$LOGFILE" --caller "$CALLER" --cmd "$CMD" --result "$1" --rc "$2" --meta "v=3 ${3:-}"; }
VERDICT="$("$PY" -B "$POL" classify "$CMD")"
field() { printf %s "$VERDICT" | "$PY" -c 'import json,sys; v=json.load(sys.stdin); x=v.get(sys.argv[1]); print("" if x is None else (",".join(x) if isinstance(x,list) else x))' "$1"; }
flag() { [ "$(printf %s "$VERDICT" | "$PY" -c 'import json,sys; print(1 if json.load(sys.stdin)[sys.argv[1]] else 0)' "$1")" = 1 ] && echo 1 || echo 0; }
HARD="$(field hard_refuse)"
if [ -n "$HARD" ]; then echo "BSS_REFUSED hard: $HARD" >&2; log "refused_hard" 76 "$HARD"; exit 76; fi
ENC="$(field encoding_block)"
if [ -n "$ENC" ]; then
  echo "BSS_REFUSED encoding_or_wrapper: $ENC (base64 / xxd / openssl enc / printf escapes / eval / python -c / sh -c / pipe into a shell are not allowed)" >&2
  log "refused_encoding" 77 "encoding=$ENC"; exit 77
fi
WL="$(flag whitelisted)"; LIGHT="$(flag light)"
DEN="$(field denied_tokens)"; [ -n "$DEN" ] || DEN="-"
TIER="$(field tier)"
if [ "$DRY" = 1 ]; then printf '%s\n' "$VERDICT"; log "dry_run_classified" 0 "tier=$TIER wl=$WL light=$LIGHT denied=$DEN"; exit 0; fi
G64="$(base64 < "$HERE/board_ssh_safe_v3_guard.sh" | tr -d '\n')"
P64="$(base64 < "$POL" | tr -d '\n')"
C64="$(printf %s "$CMD" | base64 | tr -d '\n')"
ERRF="$(mktemp -t bss_err.XXXXXX)"
$SSH_BIN -o BatchMode=yes -o ConnectTimeout=8 -o ClearAllForwardings=yes -T "$HOST" \
  "printf %s '$G64' | base64 -d | bash -s -- '$C64' $WL '$DEN' $STRICT '$CALLER_SAFE' $LIGHT '$P64'" 2> "$ERRF"
RC=$?
META="$(grep -m1 '^BSS_META ' "$ERRF" | sed 's/^BSS_META //')"
grep -v '^BSS_META ' "$ERRF" >&2
case "$RC" in
  75) RES="refused_low_memory";;
  77) RES="refused_policy";;
  78) RES="refused_limits_not_applied";;
  79) RES="refused_reclassify_failed";;
  124) RES="timeout";;
  255) RES="ssh_failed";;
  0) RES="ok";;
  *) RES="remote_nonzero";;
esac
log "$RES" "$RC" "$META"
rm -f "$ERRF"
exit "$RC"
