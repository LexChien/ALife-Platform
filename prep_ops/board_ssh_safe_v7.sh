#!/usr/bin/env bash
# board_ssh_safe_v7.sh — Mac-side single entry point for commands on the Jetson board (v6 behaviour; the real tool runs once over all operands, each opened once and handed over as /dev/fd/N; fixes of the 08:22 review).
# Mac 端統一連板入口 v7。簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 08:38 Asia/Taipei（實際寫檔時間）；修訂 Revised: 2026-12-12 09:16 Asia/Taipei（加 transport_too_long 長度上限）。
# 依據：GrokBot 李雅英 2026-12-12 08:22 對 v6 的複審（有條件通過，要 v7）。v1 至 v6 檔案不動；v7 為全新檔案；尚未被任何 routine 採用。
#
# Usage:  board_ssh_safe_v7.sh --caller NAME [--strict] [--dry-run] -- 'remote command'
# Same as v3 (two tiers: light >= 2560 MiB, normal >= 3072 MiB; refused at once with exit 75; board-side re-classification; timeouts; byte caps), plus:
#   1. light cat / tail: the file is opened once (O_NONBLOCK | O_NOFOLLOW); type and size are checked with fstat on that descriptor (no wc -c),
#      and the content is read from that same descriptor, so swapping the path between check and read (TOCTOU) cannot change what is read.
#   2. normal tier while a run / HEAVY_JOB.lock is active or --strict: file operands of cat / head / tail / grep are refused (exit 77) when they are
#      devices, FIFOs or sockets; the whole output is capped at 8 MiB; reading /proc/*/environ is refused.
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
POL="$HERE/board_ssh_safe_v7_policy.py"
log() { "$PY" -B "$POL" log --file "$LOGFILE" --caller "$CALLER" --cmd "$CMD" --result "$1" --rc "$2" --meta "v=7 ${3:-}"; }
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
G64="$(base64 < "$HERE/board_ssh_safe_v7_guard.sh" | tr -d '\n')"
P64="$(base64 < "$POL" | tr -d '\n')"
C64="$(printf %s "$CMD" | base64 | tr -d '\n')"
# v7: the remote command line is one argument of at most 131072 bytes on Linux (MAX_ARG_STRLEN); refuse instead of failing with E2BIG
TOTAL=$(( ${#G64} + ${#P64} + ${#C64} ))
if [ "$TOTAL" -gt 126976 ]; then
  echo "BSS_REFUSED transport_too_long: guard+policy+command = $TOTAL base64 bytes > 126976 (Linux single-argument limit 131072); shorten the command" >&2
  log "refused_transport_too_long" 77 "total_b64=$TOTAL"; exit 77
fi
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
