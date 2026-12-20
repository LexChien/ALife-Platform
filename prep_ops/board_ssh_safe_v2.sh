#!/usr/bin/env bash
# board_ssh_safe_v2.sh — Mac-side single entry point for commands on the Jetson board, two-tier memory gate.
# Mac 端統一連板入口 v2（兩段門檻）。簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 00:10 Asia/Taipei。
# 依據：GrokBot 李雅英 2026-12-11 23:58 裁定第 3 點（Lex 授權的 ALife 統籌者）。v1 檔案不動；v2 為全新檔案。
#
# Usage:  board_ssh_safe_v2.sh --caller NAME [--strict] [--dry-run] -- 'remote command'
# Tiers:
#   light  : command is inside the LIGHT read-only whitelist (ps, free, small /proc reads, cat of small *.json/*.txt/*.log/*.jsonl
#            <= 64 KiB, tail -n <= 50 of *.txt/*.log/*.jsonl, pipe filters) -> allowed at MemAvailable >= 2560 MiB
#   normal : everything else -> MemAvailable >= 3072 MiB (same as v1)
#   Below the gate of its tier the call is refused at once (exit 75), nothing is queued.
# Unchanged from v1: sudo refused (76); run / HEAVY_JOB.lock active or --strict -> v1 read-only whitelist only and no
#   csv / _csv_chunks / xlsx / counts_ / SA_ / Flux_ / git / pandas / python tokens (77); nice -n 19, ulimit -v 1572864,
#   oom_score_adj 1000; every call appended to log/board_ssh_safe_calls.jsonl.
# New in v2: encoding / wrapper bypasses (base64, xxd, openssl enc, printf escapes, eval, python -c, bash -c / sh -c, pipes
#   into sh / bash ...) are refused in every state with exit 77.
# The board's own abort threshold (512 MiB) is not touched. Not for launching engines (ulimit/oom limits are inherited).
# Exit codes: 75 low memory (tier gate), 76 sudo, 77 policy / encoding refusal, 78 limits not applied, 64 usage, else remote rc.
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
POL="$HERE/board_ssh_safe_v2_policy.py"
log() { "$PY" -B "$POL" log --file "$LOGFILE" --caller "$CALLER" --cmd "$CMD" --result "$1" --rc "$2" --meta "v=2 ${3:-}"; }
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
G64="$(base64 < "$HERE/board_ssh_safe_v2_guard.sh" | tr -d '\n')"
C64="$(printf %s "$CMD" | base64 | tr -d '\n')"
ERRF="$(mktemp -t bss_err.XXXXXX)"
$SSH_BIN -o BatchMode=yes -o ConnectTimeout=8 -o ClearAllForwardings=yes -T "$HOST" \
  "printf %s '$G64' | base64 -d | bash -s -- '$C64' $WL '$DEN' $STRICT '$CALLER_SAFE' $LIGHT" 2> "$ERRF"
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
