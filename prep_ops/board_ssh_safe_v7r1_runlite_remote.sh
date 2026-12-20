#!/usr/bin/env bash
# board_ssh_safe_v7r1_runlite_remote.sh — board side of the run-time minimal read-only mode (sent over ssh on stdin to "bash -s"; nothing is written on the board).
# 板端 v7r1：run 進行中專用最輕唯讀模式（v7 runlite 的修正版）。簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 10:19 Asia/Taipei（實際寫檔時間）。
# 依據：GrokBot 李雅英 2026-12-12 10:15 複審（replies/20261212_李雅英_board_ssh_safe_v7_runlite_review_1015.md）的 v7r1 要求 1–4。全新檔案；v7 與 v1–v6 不動。
# Args: MODE N REL   MODE = meminfo | ps | tail ; N = tail line count (1..50) ; REL = whitelisted path relative to the project root
# Every read is a pipeline under set -o pipefail; its status is kept through the command substitution (s=$?; ... exit $s).
# Exit codes: 0 ok, 75 MemAvailable < 2560 MiB or meminfo unreadable, 77 refused (no HEAVY_JOB.lock, not whitelisted, symlink, not a regular file,
#   larger than 64 KiB, file changed while reading), 78 timeout command missing.
set -u
export LC_ALL=C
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

is_regular() {
  # stat -L: type of what the path points to now; fails unless a regular file (the size is NOT checked: the read is bounded instead)
  local st
  if [ "$(uname -s)" = Linux ]; then st="$(stat -L -c '%F' -- "$1" 2>/dev/null)" || return 2
  else st="$(stat -L -f '%HT' -- "$1" 2>/dev/null)" || return 2; fi
  case "$(printf %s "$st" | tr 'A-Z' 'a-z')" in regular*) return 0;; *) return 3;; esac
}

READER='set -o pipefail
exec 3< "$1" || exit 2
if [ "$(uname -s)" = Linux ]; then st="$(stat -L -c "%F" /dev/fd/3)" || exit 2; else st="$(stat -L -f "%HT" /dev/fd/3)" || exit 2; fi
case "$(printf %s "$st" | tr A-Z a-z)" in regular*) ;; *) exit 3;; esac
if [ "$(uname -s)" = Linux ]; then [ "$(readlink /proc/$$/fd/3)" = "$4" ] || exit 3; else [ "$(stat -L -f %i /dev/fd/3)" = "$(stat -f %i -- "$1")" ] || exit 3; fi  # FDCHECK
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
    # v7r1: real paths relative to ROOT (review 10:15 point 1); the character classes are regex classes, not shell globs; no sub-directories
    RX='^(third_party/wcm/full/prep_run8/status/RUN8A_WAITER_STATUS_v6r3\.jsonl|third_party/wcm/full/prep_run8B/status/RUN8B_WAITER_STATUS[A-Za-z0-9._-]*\.jsonl|third_party/wcm/full/prep_run8/status/run8A_v6_stdout_[A-Za-z0-9._-]+\.log|runs/wcm_run8A/[A-Za-z0-9._-]+\.log)$'
    [[ "$REL" =~ $RX ]] || refuse 77 "path_not_whitelisted"
    case "/$REL/" in */./*|*/../*) refuse 77 "path_not_whitelisted";; esac
    P="$ROOT"; REST="$REL"
    while [ -n "$REST" ]; do
      C="${REST%%/*}"; if [ "$C" = "$REST" ]; then REST=""; else REST="${REST#*/}"; fi
      P="$P/$C"
      [ -L "$P" ] && refuse 77 "symlink_in_path"
    done
    EXP="$(readlink -f "$ROOT" 2>/dev/null)/$REL"
    is_regular "$P"; S=$?
    case "$S" in 0) ;; 2) refuse 77 "not_found";; *) refuse 77 "not_a_regular_file";; esac
    # open once; on that descriptor check (1) a regular file and (2) that it is the expected real path: on Linux readlink /proc/PID/fd/3 must equal
    # the canonical ROOT/REL (a path swapped to a symlink that points to another file is therefore refused, review point 2); on the non-Linux test
    # platform the descriptor's inode must equal the inode of lstat of the path (macOS reports a different device number for /dev/fd). The size is not gated: only the last 64 KiB are read from that
    # descriptor (tail -c 65536) and then at most N lines, so the output is at most 64 KiB (review point 3). All of it runs under a 5 s timeout
    # (a path swapped for a FIFO makes the open block; the timeout ends it, refused).
    OUT="$(timeout -k 1 5 bash -c "$READER" runlite_reader "$P" "$N" "$MAXB" "$EXP"; s=$?; printf x; exit $s)"
    case $? in 0) ;; 3) refuse 77 "file_changed_while_reading (descriptor is not the expected regular file)";; *) refuse 77 "read_failed_or_timed_out";; esac
    ;;
  *) refuse 77 "mode_not_allowed";;
esac
MA="$(memavail 2>/dev/null)"; [ -n "$MA" ] || MA=-1
printf %s "${OUT%x}"
echo "BSS_RUNLITE mem_after_mib=$MA" >&2
meta "$MA" ok
exit 0
