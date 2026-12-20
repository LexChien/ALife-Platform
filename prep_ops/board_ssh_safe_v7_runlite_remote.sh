#!/usr/bin/env bash
# board_ssh_safe_v7_runlite_remote.sh — board side of the run-time minimal read-only mode (sent over ssh on stdin to "bash -s"; nothing is written on the board).
# 板端：run 進行中專用最輕唯讀模式。簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 09:31 Asia/Taipei（實際寫檔時間）；修訂 Revised: 2026-12-12 09:36 Asia/Taipei（讀檔改為開一次、對同一 fd 再 stat -L、只從該 fd 讀；管線狀態保留）。
# 依據：GrokBot 李雅英 2026-12-12 09:31 裁定（新檔，v1–v6 不動）。
# Args: MODE N REL   MODE = meminfo | ps | tail ; N = tail line count (1..50) ; REL = whitelisted path relative to the project root
# Every read is a pipeline under set -o pipefail; its status is kept through the command substitution (s=$?; ... exit $s).
# Exit codes: 0 ok, 75 MemAvailable < 2560 MiB or meminfo unreadable, 77 refused (no HEAVY_JOB.lock, not whitelisted, symlink, not a regular file,
#   larger than 64 KiB, file changed while reading), 78 timeout command missing.
set -u
set -o pipefail
MODE="${1:-}"; N="${2:-0}"; REL="${3:--}"
ROOT=${BSS_ROOT:-$HOME/Documents/ALife-Platform}
MEMF=${BSS_MEMINFO:-/proc/meminfo}
MIN_MIB=2560
MAXB=65536
MB="-"
memavail() {
  local k v u
  while read -r k v u; do
    if [ "$k" = "MemAvailable:" ]; then
      case "$v" in ''|*[!0-9]*) echo -1;; *) echo $((v / 1024));; esac
      return
    fi
  done < "$MEMF"
  echo -1
}
meta() { echo "BSS_META runlite=1 mode=$MODE n=$N path=$REL mem_before_mib=$MB mem_after_mib=$1 result=$2" >&2; }
refuse() { echo "BSS_REFUSED runlite: $2" >&2; meta "-" "$2"; exit "$1"; }

[ -e "$ROOT/runs/HEAVY_JOB.lock" ] || refuse 77 "runlite_only_while_HEAVY_JOB.lock_exists (use board_ssh_safe_v7.sh when no run is active)"
MB="$(memavail 2>/dev/null)"; [ -n "$MB" ] || MB=-1
if [ "$MB" -lt 0 ]; then MB="-"; refuse 75 "meminfo_unreadable"; fi
[ "$MB" -ge "$MIN_MIB" ] || refuse 75 "low_memory MemAvailable=$MB MiB < $MIN_MIB MiB"
command -v timeout >/dev/null 2>&1 || refuse 78 "timeout_command_missing"
echo "BSS_RUNLITE mem_before_mib=$MB" >&2

is_regular_small() {
  # stat -L: type and size of what the path points to now; fails unless a regular file of at most MAXB bytes
  local st
  if [ "$(uname -s)" = Linux ]; then st="$(stat -L -c '%F|%s' -- "$1" 2>/dev/null)" || return 2
  else st="$(stat -L -f '%HT|%z' -- "$1" 2>/dev/null)" || return 2; fi
  case "$(printf %s "${st%%|*}" | tr 'A-Z' 'a-z')" in regular*) ;; *) return 3;; esac
  [ "${st##*|}" -le "$MAXB" ] || return 4
  return 0
}

READER='set -o pipefail
exec 3< "$1" || exit 2
if [ "$(uname -s)" = Linux ]; then st="$(stat -L -c "%F|%s" /dev/fd/3)" || exit 2; else st="$(stat -L -f "%HT|%z" /dev/fd/3)" || exit 2; fi
case "$(printf %s "${st%%|*}" | tr A-Z a-z)" in regular*) ;; *) exit 3;; esac
[ "${st##*|}" -le "$3" ] || exit 3
tail -c "$3" <&3 | tail -n "$2"'

case "$MODE" in
  meminfo)
    { [ "$N" = 0 ] && [ "$REL" = - ]; } || refuse 77 "bad_arguments"
    OUT="$(timeout -k 1 5 cat -- "$MEMF"; s=$?; printf x; exit $s)" || refuse 77 "read_failed"
    ;;
  ps)
    { [ "$N" = 0 ] && [ "$REL" = - ]; } || refuse 77 "bad_arguments"
    OUT="$(timeout -k 1 10 ps -eo pid,ppid,etime,stat,rss,args | cut -c1-300 | sed -n '1,400p'; s=$?; printf x; exit $s)" || refuse 77 "ps_failed"
    ;;
  tail)
    case "$N" in ''|*[!0-9]*) refuse 77 "bad_line_count";; esac
    { [ "$N" -ge 1 ] && [ "$N" -le 50 ]; } || refuse 77 "line_count_not_1_to_50"
    RX='^(status/RUN8A_WAITER_STATUS_v6r3\.jsonl|status/RUN8B_WAITER_STATUS[A-Za-z0-9._-]*\.jsonl|prep_run8B/status/RUN8B_WAITER_STATUS[A-Za-z0-9._-]*\.jsonl|runs/wcm_run8A/([A-Za-z0-9._-]+/)*[A-Za-z0-9._-]+\.log)$'
    [[ "$REL" =~ $RX ]] || refuse 77 "path_not_whitelisted"
    case "/$REL/" in */./*|*/../*) refuse 77 "path_not_whitelisted";; esac
    P="$ROOT"; REST="$REL"
    while [ -n "$REST" ]; do
      C="${REST%%/*}"; if [ "$C" = "$REST" ]; then REST=""; else REST="${REST#*/}"; fi
      P="$P/$C"
      [ -L "$P" ] && refuse 77 "symlink_in_path"
    done
    is_regular_small "$P"; S=$?
    case "$S" in 0) ;; 2) refuse 77 "not_found";; 3) refuse 77 "not_a_regular_file";; *) refuse 77 "larger_than_64KiB";; esac
    # open once, check type and size again on that same descriptor (stat -L /dev/fd/3), read only from it, at most 64 KiB, under a timeout:
    # if the path is swapped for a FIFO after the check, the open blocks and the timeout ends it (refused); a swap to a device or a
    # directory is seen on the open descriptor (refused); a swap back afterwards cannot change what was read.
    OUT="$(timeout -k 1 5 bash -c "$READER" runlite_reader "$P" "$N" "$MAXB"; s=$?; printf x; exit $s)"
    case $? in 0) ;; 3) refuse 77 "file_changed_while_reading (not a regular file <= 64 KiB on the opened descriptor)";; *) refuse 77 "read_failed_or_timed_out";; esac
    ;;
  *) refuse 77 "mode_not_allowed";;
esac
MA="$(memavail 2>/dev/null)"; [ -n "$MA" ] || MA=-1
printf %s "${OUT%x}"
echo "BSS_RUNLITE mem_after_mib=$MA" >&2
meta "$MA" ok
exit 0
