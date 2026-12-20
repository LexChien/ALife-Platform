# board_ssh_safe_v7 remote guard (runs on the board, fed through `bash -s`). Not executable on its own.
# 簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 09:16 Asia/Taipei（實際寫檔時間）；修訂 Revised: 2026-12-12 09:39 Asia/Taipei（只影響 Mac 測試平台：BSD grep -Z、macOS sha256sum 不跳脫、BSD grep -r 不跟命令列 symlink）。依據：GrokBot 李雅英 2026-12-12 08:22 對 v6 的複審（有條件通過，要 v7；Lex 授權的 ALife 統籌者）。v1 至 v6 不動；本檔為新檔（由 v6 guard 複製後修改）。
# args: $1 base64(command)  $2 whitelisted(0/1, Mac claim)  $3 denied tokens (Mac claim, comma list or -)  $4 strict(0/1)  $5 caller
#       $6 light(0/1, Mac claim)  $7 base64(policy.py)
# v3: the guard does NOT trust $2/$3/$6. It re-classifies the command itself with the shipped policy (python3, stdin script) and uses its own
#     verdict; any disagreement is only recorded in BSS_META (reclass=match|mismatch). If the re-classification cannot be done -> exit 79 (fail closed).
# Gate: light -> MemAvailable >= 2560 MiB ; normal -> >= 3072 MiB. meminfo missing / duplicated / not "MemAvailable: <digits> kB" -> exit 75.
# Light tier: cat / tail only read REGULAR files (readlink -f + test -f; symlinks, devices, FIFOs, sockets, /proc /dev /sys refused), fixed /proc
#     reads go through a hard-coded whitelist, tail output is cut at 65536 bytes, total output at 262144 bytes, hard timeout 10 s.
# Normal tier: v2 limits kept (cat of a file > 1 MiB refused) plus: cat refuses devices / FIFOs / sockets, timeout 60 s (run active or --strict) / 600 s (idle).
# v4 (review 01:10):
#   * TOCTOU: light cat / tail no longer check a path and then re-open it. A python helper (embedded below, run as `python3 -B -c`) opens the
#     file ONCE with O_NONBLOCK|O_NOFOLLOW, checks type and size with fstat on that descriptor (no wc -c, no content read for the size), and reads
#     from that same descriptor. A swap of the path afterwards cannot change what is read.
#   * normal tier: while a run / HEAVY_JOB.lock is active or --strict, the file operands of cat, head, tail and grep (also /usr/bin/head, command head)
#     are opened the same way and refused (rc 77) if they are devices, FIFOs or sockets; the whole normal output is capped at 8 MiB while active/strict.
#   * while a run is active or --strict, reading /proc/*/environ in the normal tier is refused (review nice-to-have 3).
# v5 (review 02:25):
#   * normal tier cat / head / tail / grep: a python helper opens EVERY file operand once (O_NONBLOCK, fstat on that descriptor), refuses devices /
#     FIFOs / sockets (also behind symlinks) and /proc/*/environ while a run is active / --strict, then execs the real tool on THE SAME open file
#     (single operand -> stdin; several -> /dev/fd/N). The path is never opened a second time, so a swap between check and read changes nothing.
#   * grep -f / --file / --exclude-from files (and -fFILE, --file=FILE, --exclude-from=FILE) are operands too: same open + fstat + same fd.
#   * while a run is active / --strict, /usr/bin/head, \head is fine (still the shell function) but path-qualified or command/builtin/exec forms
#     of cat / head / tail / grep are refused (rc 77): they cannot be made same-fd.
#   * output caps (light 262144, normal active/strict 8 MiB) are now a python filter that prints a BSS_NOTE line on stderr when it truncates.
# v6 (review 03:59):
#   * cat / head / tail / grep are run ONCE PER FILE OPERAND: each operand is opened once, checked on that fd, and handed to the real tool as its
#     stdin. head / tail print the "==> original path <==" headers themselves when there are several operands; grep gets --label=<original path>
#     (and -H when file names are shown), so -l / -c / -H with several files print the original names, like v1.
#   * an operand that does not exist is reported and skipped; the other operands are still printed; the exit code follows the tool's own rule.
#   * a directory operand of grep is passed on as the original path (grep -r DIR searches DIR, not the cwd); other directories go to the tool as
#     the open fd, so the tool reports them like v1.
#   * wc (including --files0-from and the files listed in it) and sha256sum (including -c and the files named in the list) use the same helper:
#     devices / FIFOs / sockets are refused (rc 77) instead of hanging.
#   * the same-fd wrappers also apply when the board is idle (not only while a run is active).
# v7 (review 08:22):
#   * light cat: an operand that does not exist is reported as 'cat: PATH: No such file or directory' and skipped; the other operands are
#     still printed (rc 1), like v1. light tail of a missing file prints the tool's usual message (rc 1).
#   * normal tier cat / head / tail / grep / wc / sha256sum: the real tool runs ONCE over all operands. Each operand is opened once here
#     (directories too), checked with fstat on that descriptor and handed over as /dev/fd/N; names are put back by an exact-token rewrite.
#     So a directory operand of grep is the same open directory (no stat-then-path; a swap to a symlink -> FIFO / /dev/zero cannot hang),
#     grep -d recurse / --directories=recurse is recursive like -r and never falls back to the cwd, and the output format, separators,
#     numbering, headers, widths and exit status are those of the real tool (v1).
#   * output that carries file names (grep -H / -l / -L / -c with names / -r) is streamed line by line with a bounded buffer and cut at
#     8 MiB with a BSS_NOTE on stderr (helper memory stays small for any output size).
#   * policy: a '|' inside a quoted grep pattern is no longer read as a pipe into a shell / interpreter (board_ssh_safe_v7_policy.py).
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
FDCHECK=${BSS_FDCHECK}
PYB=${BSS_PYBIN:-python3}
_fd() { "$PYB" -B -c "$FDCHECK" "$@"; }
if [ "$TIER" = light ]; then
  cat() { _fd light-cat "$@"; }
  tail() { _fd light-tail "$@"; }
else
  cat()  { _fd normal-exec cat "$@"; }
  head() { _fd normal-exec head "$@"; }
  tail() { _fd normal-exec tail "$@"; }
  grep() { _fd normal-exec grep "$@"; }
  egrep() { grep -E "$@"; }
  fgrep() { grep -F "$@"; }
  wc() { _fd normal-exec wc "$@"; }
  sha256sum() { _fd normal-exec sha256sum "$@"; }
fi
CMD=$(printf %s "$1" | base64 -d)
if [ "$TIER" = light ]; then
  eval "$CMD" | _fd cap 262144
  ps_=("${PIPESTATUS[@]}"); rc=${ps_[0]}; prc=${ps_[1]}
  [ "$prc" -eq 0 ] || exit 79
  [ "$rc" -eq 141 ] && rc=0
  exit "$rc"
fi
if [ "${BSS_ACTIVE:-0}" = 1 ] || [ "${BSS_STRICT:-0}" = 1 ]; then
  _fd normal-scan "$CMD" || exit 77
  eval "$CMD" | _fd cap 8388608
  ps_=("${PIPESTATUS[@]}"); rc=${ps_[0]}; prc=${ps_[1]}
  [ "$prc" -eq 0 ] || exit 79
  [ "$rc" -eq 141 ] && rc=0
  exit "$rc"
fi
eval "$CMD"
EOS
export BSS_TIER=$TIER BSS_ACTIVE=$active BSS_STRICT=$STRICT BSS_PYBIN=$PYBIN
IFS= read -r -d '' BSS_FDCHECK <<'PYEOF' || true
import errno, os, shlex, stat, sys

LIGHT = os.environ.get("BSS_TIER", "normal") == "light"
ACTIVE = os.environ.get("BSS_ACTIVE", "0") == "1"
STRICT = os.environ.get("BSS_STRICT", "0") == "1"
CAP_LIGHT = 65536
CAP_NORMAL_CAT = 1048576
PROC_FIXED = {"/proc/meminfo", "/proc/loadavg", "/proc/uptime", "/proc/swaps", "/proc/stat", "/proc/vmstat",
              "/proc/pressure/memory", "/proc/pressure/cpu", "/proc/pressure/io"}
SPECIAL = ("/proc", "/dev", "/sys")


def refuse(msg):
    sys.stderr.write("BSS_REFUSED " + msg + "\n")
    sys.exit(77)


def proc_ok(p):
    if p in PROC_FIXED:
        return True
    parts = p.split("/")
    if len(parts) == 4 and parts[1] == "proc" and (parts[2].isdigit() or parts[2] == "self"):
        return parts[3] in ("status", "limits", "oom_score_adj", "oom_score", "stat", "statm", "cmdline")
    return False


def under_special(p):
    return any(p == d or p.startswith(d + "/") for d in SPECIAL)


def fd_target(fd):
    for c in ("/proc/self/fd/%d" % fd, "/dev/fd/%d" % fd):
        try:
            if os.path.islink(c):
                return os.readlink(c)
        except OSError:
            pass
    return None


def open_checked(path, mode, missing_ok=False):
    """mode: light (regular files only, no symlinks, no /proc /dev /sys) or normal (refuse devices / FIFOs / sockets).
    Returns (fd, st). Exits 77 on refusal. Never reads file content to learn the size or type."""
    if path == "" or path.startswith("-"):
        refuse("bad_path: " + path)
    if mode == "light":
        if os.path.islink(path):
            refuse("symlink_not_allowed: " + path)
        r = os.path.realpath(path)
        if under_special(r):
            refuse("special_path_not_allowed: %s -> %s" % (path, r))
    flags = os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)
    if mode == "light":
        flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except OSError as e:
        if e.errno == errno.ELOOP:
            refuse("symlink_not_allowed: " + path)
        if e.errno in (errno.ENOENT, errno.ENOTDIR):
            if missing_ok:
                return None, e.strerror
            sys.stderr.write("BSS_ERROR cannot_open: %s (%s)\n" % (path, e.strerror))
            sys.exit(1)
        if e.errno in (errno.ENXIO, errno.EOPNOTSUPP, errno.ENODEV):
            refuse("not_a_regular_file: %s (%s)" % (path, e.strerror))
        sys.stderr.write("BSS_ERROR cannot_open: %s (%s)\n" % (path, e.strerror))
        sys.exit(1)
    st = os.fstat(fd)
    if mode == "light":
        if not stat.S_ISREG(st.st_mode):
            refuse("not_a_regular_file: " + path)
        t = fd_target(fd)
        if t is not None and under_special(t):
            refuse("special_path_not_allowed: %s -> %s" % (path, t))
    else:
        m = st.st_mode
        if stat.S_ISCHR(m) or stat.S_ISBLK(m) or stat.S_ISFIFO(m) or stat.S_ISSOCK(m):
            refuse("not_a_regular_file: " + path)
    return fd, st


def copy_fd(fd, limit):
    left = limit
    while left > 0:
        try:
            b = os.read(fd, min(65536, left))
        except OSError:
            break
        if not b:
            break
        sys.stdout.buffer.write(b)
        left -= len(b)
    sys.stdout.buffer.flush()


def proc_read(path):
    # hard-coded whitelist path, read through the same open + fstat route, output capped
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    except OSError as e:
        sys.stderr.write("cat: %s: %s\n" % (path, e.strerror))
        return 1
    copy_fd(fd, CAP_LIGHT)
    return 0


def do_light_cat(paths):
    if not 1 <= len(paths) <= 4:
        refuse("light_cat_needs_1_to_4_files")
    opened = []
    for p in paths:
        if proc_ok(p):
            opened.append(("proc", p))
            continue
        fd, st = open_checked(p, "light", missing_ok=True)
        if fd is None:
            opened.append(("missing", (p, st)))
            continue
        if st.st_size > CAP_LIGHT:
            refuse("cat_file_over_%d_bytes: %s" % (CAP_LIGHT, p))
        opened.append(("fd", fd))
    rc = 0
    for kind, x in opened:
        if kind == "proc":
            rc = proc_read(x) or rc
        elif kind == "missing":
            sys.stdout.flush()
            sys.stderr.write("cat: %s: %s\n" % x)
            sys.stderr.flush()
            rc = 1
        else:
            copy_fd(x, CAP_LIGHT)
    return rc


def do_light_tail(args):
    n, files = None, []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "-n":
            n = args[i + 1] if i + 1 < len(args) else ""
            i += 2
        elif a.startswith("-n") and a[2:].isdigit():
            n = a[2:]
            i += 1
        elif a.startswith("-") and a[1:].isdigit():
            n = a[1:]
            i += 1
        elif a.startswith("-"):
            refuse("light_tail_option_not_allowed: " + a)
        else:
            files.append(a)
            i += 1
    if n is None or not n.isdigit():
        refuse("light_tail_needs_numeric_n")
    n = int(n)
    if not 1 <= n <= 50:
        refuse("light_tail_n_out_of_range_1_50")
    if len(files) == 0:
        data = sys.stdin.buffer.read()
        lines = data.splitlines(True)
        sys.stdout.buffer.write(b"".join(lines[-n:])[:CAP_LIGHT])
        return 0
    if len(files) != 1:
        refuse("light_tail_needs_exactly_one_file")
    fd, st = open_checked(files[0], "light", missing_ok=True)
    if fd is None:
        if sys.platform.startswith("linux"):
            sys.stderr.write("tail: cannot open '%s' for reading: %s\n" % (files[0], st))
        else:
            sys.stderr.write("tail: %s: %s\n" % (files[0], st))
        return 1
    data = b""
    size = st.st_size
    pos = size
    # read backwards from the end of the OPENED file (never re-open the path)
    while pos > 0 and data.count(b"\n") <= n and len(data) <= CAP_LIGHT * 4 + 65536:
        step = min(65536, pos)
        pos -= step
        data = os.pread(fd, step, pos) + data
    lines = data.splitlines(True)
    out = b"".join(lines[-n:])
    sys.stdout.buffer.write(out[:CAP_LIGHT])
    sys.stdout.buffer.flush()
    return 0


# ---------------- v5: normal tier = open once, fstat on that fd, hand the SAME open file to the real tool ----------------
def _spec(sn, sa, longs):
    return {"sn": set(sn), "sa": set(sa), "long": longs}


SPEC = {
    "cat": _spec("AbeEnstTuvl", "", {"show-all": 0, "number-nonblank": 0, "show-ends": 0, "number": 0, "squeeze-blank": 0,
                                    "show-tabs": 0, "show-nonprinting": 0, "help": 0, "version": 0}),
    "head": _spec("qvz", "nc", {"bytes": 1, "lines": 1, "quiet": 0, "silent": 0, "verbose": 0, "zero-terminated": 0, "help": 0, "version": 0}),
    "tail": _spec("fFqvzr", "ncs", {"bytes": 1, "lines": 1, "follow": 2, "retry": 0, "pid": 1, "quiet": 0, "silent": 0, "verbose": 0,
                                    "zero-terminated": 0, "sleep-interval": 1, "max-unchanged-stats": 1, "help": 0, "version": 0}),
    "grep": _spec("EFGHILPRTUVZabchilnoqrsuvwxyz", "ABCDdefm",
                  {"after-context": 1, "basic-regexp": 0, "before-context": 1, "binary": 0, "binary-files": 1, "byte-offset": 0, "context": 1,
                   "color": 2, "colour": 2, "count": 0, "dereference-recursive": 0, "devices": 1, "directories": 1, "exclude": 1,
                   "exclude-dir": 1, "exclude-from": 1, "extended-regexp": 0, "file": 1, "files-with-matches": 0, "files-without-match": 0,
                   "fixed-regexp": 0, "fixed-strings": 0, "group-separator": 1, "help": 0, "ignore-case": 0, "include": 1, "initial-tab": 0,
                   "invert-match": 0, "label": 1, "line-buffered": 0, "line-number": 0, "line-regexp": 0, "max-count": 1, "no-filename": 0,
                   "no-group-separator": 0, "no-ignore-case": 0, "no-messages": 0, "null": 0, "null-data": 0, "only-matching": 0,
                   "perl-regexp": 0, "quiet": 0, "recursive": 0, "regexp": 1, "silent": 0, "text": 0, "unix-byte-offsets": 0,
                   "version": 0, "with-filename": 0, "word-regexp": 0}),
}
PATFILE_LONG = {"file", "exclude-from"}      # grep options whose VALUE is a file that grep opens
PAT_LONG = {"file", "regexp"}


def resolve_long(tool, name):
    longs = SPEC[tool]["long"]
    if name in longs:
        return name
    cands = sorted(k for k in longs if k.startswith(name))
    if len(cands) == 1:
        return cands[0]
    refuse("%s_long_option_unknown_or_ambiguous: --%s" % (tool, name))


# ---------------- v6 helpers still used by v7 (the v6 per-file runners were removed in v7; sha256sum -c keeps the v6 single-run code) ----------------
import subprocess

SPEC["wc"] = _spec("clmwL", "", {"bytes": 0, "chars": 0, "lines": 0, "max-line-length": 0, "words": 0, "files0-from": 1, "help": 0, "version": 0})
SPEC["sha256sum"] = _spec("bctwz", "", {"binary": 0, "check": 0, "tag": 0, "text": 0, "zero": 0, "ignore-missing": 0, "quiet": 0, "status": 0,
                                        "strict": 0, "warn": 0, "help": 0, "version": 0})
PATFILE_LONGS = {"grep": {"file", "exclude-from"}, "wc": {"files0-from"}}


def parse_args(tool, args):
    """GNU-getopt style parse. Elements: ("arg", s) | ("pos", s) | ("pat", tokens_prefix, value, form)."""
    sp = SPEC[tool]
    pat_longs = PATFILE_LONGS.get(tool, set())
    els, i, n, endopts, pat_given = [], 0, len(args), False, False
    while i < n:
        a = args[i]
        if endopts or a == "-" or not a.startswith("-"):
            els.append(("pos", a))
            i += 1
            continue
        if a == "--":
            els.append(("arg", a))
            endopts = True
            i += 1
            continue
        if a.startswith("--"):
            name, eq, val = a[2:].partition("=")
            full = resolve_long(tool, name)
            mode = sp["long"][full]
            if mode == 0:
                if eq:
                    refuse("%s_option_takes_no_value: %s" % (tool, a))
                els.append(("arg", a))
                i += 1
                continue
            if mode == 2:
                els.append(("arg", a))
                i += 1
                continue
            if eq:
                value, form, i = val, "long_eq", i + 1
            else:
                if i + 1 >= n:
                    refuse("%s_option_needs_value: %s" % (tool, a))
                value, form, i = args[i + 1], "long_sep", i + 2
            if full in PAT_LONG:
                pat_given = True
            if full in pat_longs:
                els.append(("pat", "--" + full, value, form))
            else:
                els.append(("arg", a))
                if form == "long_sep":
                    els.append(("arg", value))
            continue
        j, done = 1, False
        while j < len(a):
            ch = a[j]
            if ch in sp["sa"]:
                rest = a[j + 1:]
                if rest:
                    value, i2 = rest, i + 1
                else:
                    if i + 1 >= n:
                        refuse("%s_option_needs_value: %s" % (tool, a))
                    value, i2 = args[i + 1], i + 2
                if ch in "ef" and tool == "grep":
                    pat_given = True
                if tool == "grep" and ch == "f":
                    els.append(("pat", a[:j + 1], value, "short"))
                else:
                    els.append(("arg", a))
                    if not rest:
                        els.append(("arg", value))
                i = i2
                done = True
                break
            if ch in sp["sn"] or (ch.isdigit() and tool in ("head", "tail", "grep")):
                j += 1
                continue
            refuse("%s_option_not_in_table: -%s (in %s)" % (tool, ch, a))
        if not done:
            els.append(("arg", a))
            i += 1
    if tool == "grep" and not pat_given:
        for k, e in enumerate(els):
            if e[0] == "pos":
                els[k] = ("arg", e[1])
                break
    return els


def open_normal(path, allow_dir=False, dir_by_path=False):
    """open ONCE, fstat that descriptor. Returns (fd, st); (None, None) means: a directory whose name is passed on (grep).
    Refuses devices / FIFOs / sockets (also behind symlinks) and /proc/*/environ while a run is active or --strict."""
    if path == "":
        refuse("bad_path: empty")
    if ACTIVE or STRICT:
        rp = os.path.realpath(path)
        if rp.startswith("/proc/") and rp.split("/")[-1] == "environ":
            refuse("environ_not_readable_while_run_active: " + path)
    if dir_by_path:
        try:
            if stat.S_ISDIR(os.stat(path).st_mode):
                return None, None
        except OSError:
            pass
    fd, err = None, None
    for _ in range(5):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
            break
        except OSError as e:
            if e.errno in (errno.ENXIO, errno.EOPNOTSUPP, errno.ENODEV):
                refuse("not_a_regular_file: %s (%s)" % (path, e.strerror))
            err = e
            if e.errno not in (errno.EINVAL, errno.EAGAIN, errno.EINTR):
                break
    if fd is None:
        return None, err
    st = os.fstat(fd)
    m = st.st_mode
    if stat.S_ISCHR(m) or stat.S_ISBLK(m) or stat.S_ISFIFO(m) or stat.S_ISSOCK(m):
        refuse("not_a_regular_file: " + path)
    if stat.S_ISDIR(m) and not allow_dir:
        refuse("directory_operand_needs_recursive_grep: " + path)
    if ACTIVE or STRICT:
        t = fd_target(fd)
        if t is not None and t.startswith("/proc/") and t.split("/")[-1] == "environ":
            refuse("environ_not_readable_while_run_active: %s -> %s" % (path, t))
    try:
        import fcntl
        fl = fcntl.fcntl(fd, fcntl.F_GETFL)
        fcntl.fcntl(fd, fcntl.F_SETFL, fl & ~os.O_NONBLOCK)
    except Exception:
        pass
    return fd, st


def read_all(fd):
    out = []
    while True:
        b = os.read(fd, 65536)
        if not b:
            break
        out.append(b)
    return b"".join(out)


def short_flags(args):
    s = ""
    for a in args:
        if a == "--":
            break
        if a.startswith("-") and not a.startswith("--") and len(a) > 1:
            s += a[1:]
    return s


def long_names(args):
    out = []
    for a in args:
        if a == "--":
            break
        if a.startswith("--") and len(a) > 2:
            out.append(a[2:].split("=", 1)[0])
    return out


def has_opt(args, shorts, longs):
    if any(c in shorts for c in short_flags(args)):
        return True
    for x in long_names(args):
        for full in longs:
            if full.startswith(x):
                return True
    return False


def restore_signals():
    import signal
    for s in ("SIGPIPE", "SIGXFSZ"):
        try:
            signal.signal(getattr(signal, s), signal.SIG_DFL)
        except Exception:
            pass


PASS_FDS = []


def rewind_patterns():
    for f in PASS_FDS:
        try:
            os.lseek(f, 0, os.SEEK_SET)
        except OSError:
            pass


def run_tool(tool, argv, stdin=None, capture=False, caperr=False):
    rewind_patterns()
    import shutil
    real = shutil.which(tool)
    if real is None:
        sys.stderr.write("BSS_ERROR tool_not_found: %s\n" % tool)
        return 127, b""
    sys.stdout.flush()
    sys.stderr.flush()
    p = subprocess.Popen([tool] + argv, executable=real, stdin=stdin, stdout=subprocess.PIPE if capture else None, stderr=subprocess.PIPE if caperr else None,
                              preexec_fn=restore_signals, pass_fds=tuple(PASS_FDS))
    out, err = p.communicate()
    rc = p.returncode
    if rc < 0:
        rc = 128 - rc
    return (rc, out, err) if caperr else (rc, out)


LINUX = sys.platform.startswith("linux")


def run_dir(tool, base, p, fd):
    """directory operand: the tool reads the SAME opened directory via /dev/fd/N; its stderr names are put back to the original path."""
    dev = "/dev/fd/%d" % fd
    rc, _, err = run_tool(tool, base + [dev], caperr=True)
    if err:
        e = err.replace(("'%s'" % dev).encode(), ("'%s'" % p).encode()).replace(dev.encode(), p.encode("utf-8", "surrogateescape"))
        sys.stderr.buffer.write(e)
        sys.stderr.buffer.flush()
    return rc


def checksum_target(ln):
    s = ln
    if s.startswith(b"\\"):
        s = s[1:]
    if s.startswith(b"SHA256"):
        a = s.find(b" (")
        b = s.rfind(b") = ")
        if a < 0 or b < 0:
            return None
        return s[a + 2:b].decode("utf-8", "surrogateescape")
    parts = s.split(b" ", 1)
    if len(parts) != 2 or len(parts[0]) != 64:
        return None
    rest = parts[1]
    if rest[:1] in (b" ", b"*"):
        rest = rest[1:]
    else:
        return None
    return rest.decode("utf-8", "surrogateescape")


def do_sha256sum(args):
    import shutil
    els = parse_args("sha256sum", args)
    base = [e[1] for e in els if e[0] == "arg"]
    names = [e[1] for e in els if e[0] == "pos"]
    check = has_opt(args, "c", ("check",))
    zero = "z" in short_flags(args) or any("zero".startswith(x) for x in long_names(args))
    if not check:
        if not names:
            rc, _ = run_tool("sha256sum", base)
            return rc
        rc_all = 0
        for p in names:
            if p == "-":
                rc, _ = run_tool("sha256sum", base)
                if rc:
                    rc_all = rc
                continue
            fd, st = open_normal(p, allow_dir=True)
            if fd is None:
                sys.stderr.write("sha256sum: %s: %s\n" % (p, st.strerror))
                rc_all = 1
                continue
            if stat.S_ISDIR(st.st_mode):
                os.set_inheritable(fd, True)
                PASS_FDS.append(fd)
                rc_all = run_dir("sha256sum", base, p, fd) or rc_all
                continue
            rc, out = run_tool("sha256sum", base, stdin=fd, capture=True)
            if rc:
                rc_all = rc
            body = out.rstrip(b"\n\0")
            end = b"\0" if out.endswith(b"\0") else b"\n"
            if body.endswith(b" -") or body.endswith(b" *-"):
                body = body[:-1] + p.encode("utf-8", "surrogateescape")
            sys.stdout.buffer.write(body + end)
        sys.stdout.buffer.flush()
        return rc_all
    if not names:
        names = ["-"]
    rc_all = 0
    for p in names:
        if p == "-":
            data = sys.stdin.buffer.read()
        else:
            fd, st = open_normal(p, allow_dir=True)
            if fd is None:
                sys.stderr.write("sha256sum: %s: %s\n" % (p, st.strerror))
                rc_all = 1
                continue
            data = read_all(fd)
        sepb = b"\0" if zero else b"\n"
        lines = data.split(sepb)
        new_lines, labels = [], {}
        for ln in lines:
            tgt = checksum_target(ln)
            if tgt is None or tgt == "-":
                new_lines.append(ln)
                continue
            fd, st = open_normal(tgt, allow_dir=True)
            if fd is None:
                new_lines.append(ln)
                continue
            os.set_inheritable(fd, True)
            PASS_FDS.append(fd)
            dev = "/dev/fd/%d" % fd
            labels[dev] = tgt
            tb = tgt.encode("utf-8", "surrogateescape")
            idx = ln.rfind(tb)
            new_lines.append(ln[:idx] + dev.encode() + ln[idx + len(tb):])
        payload = sepb.join(new_lines)
        real = shutil.which("sha256sum")
        sys.stdout.flush()
        pr = subprocess.Popen(["sha256sum"] + base + ["-"], executable=real, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              preexec_fn=restore_signals, pass_fds=tuple(PASS_FDS))
        out, err = pr.communicate(payload)
        if p != "-":
            pb = p.encode("utf-8", "surrogateescape")
            err = err.replace(b"'standard input'", b"'" + pb + b"'").replace(b"standard input", pb)
        for dev in sorted(labels, key=len, reverse=True):
            out = out.replace(dev.encode(), labels[dev].encode("utf-8", "surrogateescape"))
            err = err.replace(dev.encode(), labels[dev].encode("utf-8", "surrogateescape"))
        sys.stdout.buffer.write(out)
        sys.stdout.buffer.flush()
        sys.stderr.buffer.write(err)
        sys.stderr.buffer.flush()
        if pr.returncode:
            rc_all = pr.returncode if pr.returncode > 0 else 1
    return rc_all


# ---------------- v7 (review 2026-12-12 08:22): ONE run of the real tool per command ----------------
# Every operand is opened ONCE here (O_NONBLOCK, fstat on that descriptor; devices / FIFOs / sockets refused) and handed to the real
# tool as /dev/fd/N (the same open file; a later swap of the path changes nothing). The tool runs once over all operands, so its own
# output format, separators, numbering and exit status are the same as v1. Names are restored by an exact-token rewrite: the token
# "/dev/fd/N" is replaced by the original operand only where the tool prints a file name (start of a grep line, a head/tail header,
# the end of a wc line, the name field of a sha256sum line, error messages). An operand that cannot be opened is handed over as a
# private placeholder path that fails with the same errno, so the tool prints its own message, which is then given the original name.
import tempfile
import shutil
import re as _re

PH = {"dir": None, "n": 0}
SPEC["wc"]["long"]["total"] = 1   # v7: passed to the real wc (coreutils >= 9 knows it; 8.32 rejects it exactly like v1)
RENAME = {}
DIRTOK = set()
NAMES_CAP = 8388608
_TOKRE = [None]


def _ph_dir():
    if PH["dir"] is None:
        PH["dir"] = tempfile.mkdtemp(prefix="bss7_")
    return PH["dir"]


def ph_cleanup():
    d = PH["dir"]
    if d:
        shutil.rmtree(d, ignore_errors=True)


def _enc(s):
    return s.encode("utf-8", "surrogateescape")


def add_token(tok, name, is_dir=False):
    t = _enc(tok)
    RENAME[t] = _enc(name)
    if is_dir:
        DIRTOK.add(t)
    _TOKRE[0] = None


def tokre():
    if _TOKRE[0] is None:
        toks = sorted(RENAME, key=len, reverse=True)
        if not toks:
            _TOKRE[0] = _re.compile(b"(?!x)x")
        else:
            _TOKRE[0] = _re.compile(b"(" + b"|".join(_re.escape(t) for t in toks) + b")(?![0-9])")
    return _TOKRE[0]


def placeholder(err, original):
    """a private path that fails to open with the same errno as the original operand did."""
    no = getattr(err, "errno", None)
    if no == errno.ENAMETOOLONG:
        return original
    d = _ph_dir()
    PH["n"] += 1
    k = PH["n"]
    if no == errno.ENOTDIR:
        f = os.path.join(d, "f%d" % k)
        open(f, "wb").close()
        return os.path.join(f, "x")
    if no == errno.EACCES:
        f = os.path.join(d, "a%d" % k)
        open(f, "wb").close()
        os.chmod(f, 0)
        if not os.access(f, os.R_OK):
            return f
    if no == errno.ELOOP:
        f = os.path.join(d, "l%d" % k)
        os.symlink(os.path.basename(f), f)
        return f
    return os.path.join(d, "n%d" % k)


def prep_operand(tool, p):
    """open once + fstat; returns (argv word, kind, fd) with kind in dash / missing / dir / file."""
    if p == "-":
        return "-", "dash", None
    fd, st = open_normal(p, allow_dir=True)
    if fd is None:
        ph = placeholder(st, p)
        if ph != p:
            add_token(ph, p)
        return ph, "missing", None
    if tool == "cat" and stat.S_ISREG(st.st_mode) and st.st_size > CAP_NORMAL_CAT:
        refuse("cat_file_over_%d_bytes: %s" % (CAP_NORMAL_CAT, p))
    os.set_inheritable(fd, True)
    PASS_FDS.append(fd)
    tok = "/dev/fd/%d" % fd
    isdir = stat.S_ISDIR(st.st_mode)
    add_token(tok, p, isdir)
    return tok, ("dir" if isdir else "file"), fd


def _name_for(tok, nxt):
    name = RENAME[tok]
    if tok in DIRTOK and nxt == b"/" and name.endswith(b"/"):
        name = name[:-1]
    return name


def rename_all(data):
    rx = tokre()
    return rx.sub(lambda m: _name_for(m.group(1), m.string[m.end():m.end() + 1]), data)


class LineRewriter:
    """bounded streaming: complete lines (<= limit bytes) go through fn; a longer line gets fn on its first limit bytes and the
    rest is passed through unchanged. Memory stays O(limit), whatever the size of the output."""

    def __init__(self, fn, seps=b"\n", limit=65536):
        self.fn = fn
        self.rx = _re.compile(b"[" + _re.escape(seps) + b"]")
        self.buf = bytearray()
        self.passthru = False
        self.limit = limit

    def feed(self, b):
        out = []
        i, n = 0, len(b)
        while i < n:
            m = self.rx.search(b, i)
            end = m.end() if m else n
            piece = b[i:end]
            if self.passthru:
                out.append(piece)
            else:
                self.buf += piece
                if m is not None:
                    out.append(self.fn(bytes(self.buf)))
                    self.buf = bytearray()
                elif len(self.buf) > self.limit:
                    out.append(self.fn(bytes(self.buf)))
                    self.buf = bytearray()
                    self.passthru = True
            if m is not None:
                self.passthru = False
            i = end
        return b"".join(out)

    def flush(self):
        if self.buf:
            r = self.fn(bytes(self.buf))
            self.buf = bytearray()
            return r
        return b""


def _split_eol(line):
    if line[-1:] in (b"\n", b"\0"):
        return line[:-1], line[-1:]
    return line, b""


def write_err_renamed(f):
    f.seek(0)
    lr = LineRewriter(rename_all)
    while True:
        b = f.read(65536)
        if not b:
            break
        sys.stderr.buffer.write(lr.feed(b))
    sys.stderr.buffer.write(lr.flush())
    sys.stderr.buffer.flush()


def run_single(tool, argv, fn=None, seps=b"\n", cap=None, stdin=None, cwd_fd=None):
    """run the real tool ONCE. stdout is streamed through fn (or goes straight out when fn is None); stderr is renamed afterwards."""
    rewind_patterns()
    real = shutil.which(tool)
    if real is None:
        sys.stderr.write("BSS_ERROR tool_not_found: %s\n" % tool)
        return 127
    sys.stdout.flush()
    sys.stderr.flush()
    errf = tempfile.TemporaryFile(dir=_ph_dir())

    def pre():
        restore_signals()
        if cwd_fd is not None:
            os.fchdir(cwd_fd)
    p = subprocess.Popen([tool] + argv, executable=real, stdin=stdin, stdout=subprocess.PIPE if fn else None, stderr=errf,
                         preexec_fn=pre, pass_fds=tuple(PASS_FDS))
    truncated, broken = False, False
    if fn:
        lr = LineRewriter(fn, seps)
        total = 0
        out = sys.stdout.buffer
        rfd = p.stdout.fileno()
        last = False
        while True:
            b = os.read(rfd, 65536)
            if b:
                data = lr.feed(b)
            else:
                data = lr.flush()
                last = True
            if data:
                if cap is not None and total + len(data) > cap:
                    data = data[:cap - total]
                    truncated = True
                try:
                    out.write(data)
                    out.flush()
                except BrokenPipeError:
                    broken = True
                total += len(data)
            if last or truncated or broken:
                break
        if truncated or broken:
            try:
                p.kill()
            except OSError:
                pass
        p.stdout.close()
    rc = p.wait()
    write_err_renamed(errf)
    errf.close()
    if truncated:
        sys.stderr.write("BSS_NOTE output_truncated: output cut at %d bytes (more data was available; exit code set to 0)\n" % cap)
        sys.stderr.flush()
        return 0
    if broken:
        return 141
    if rc < 0:
        rc = 128 - rc
    return rc


def parse_args7(tool, args):
    """v6 parse_args plus the list of options in order: [(name, value)] (name = short letter or full long name)."""
    els = parse_args(tool, args)
    sp = SPEC[tool]
    opts, i, n = [], 0, len(args)
    while i < n:
        a = args[i]
        if a == "--":
            break
        if a == "-" or not a.startswith("-"):
            i += 1
            continue
        if a.startswith("--"):
            name, eq, val = a[2:].partition("=")
            full = resolve_long(tool, name)
            mode = sp["long"][full]
            if mode == 1 and not eq:
                opts.append((full, args[i + 1] if i + 1 < n else ""))
                i += 2
                continue
            opts.append((full, val if eq else None))
            i += 1
            continue
        j = 1
        consumed = False
        while j < len(a):
            ch = a[j]
            if ch in sp["sa"]:
                rest = a[j + 1:]
                if rest:
                    opts.append((ch, rest))
                    i += 1
                else:
                    opts.append((ch, args[i + 1] if i + 1 < n else ""))
                    i += 2
                consumed = True
                break
            opts.append((ch, None))
            j += 1
        if not consumed:
            i += 1
    return els, opts


def base_args(tool, els):
    base = []
    for e in els:
        if e[0] == "arg":
            base.append(e[1])
        elif e[0] == "pat":
            _, pre, value, form = e
            if value == "-":
                base.extend([pre + "=-"] if form == "long_eq" else [pre, "-"])
                continue
            fd, st = open_normal(value)
            if fd is None:
                sys.stderr.write("%s: %s: %s\n" % (tool, value, st.strerror))
                sys.stdout.flush()
                sys.exit(2 if tool == "grep" else 1)
            os.set_inheritable(fd, True)
            PASS_FDS.append(fd)
            dev = "/dev/fd/%d" % fd
            add_token(dev, value)
            base.extend([pre + "=" + dev] if form == "long_eq" else [pre, dev])
    return base


def do_cat7(args):
    els = parse_args("cat", args)
    base = base_args("cat", els)
    ops = [prep_operand("cat", e[1])[0] for e in els if e[0] == "pos"]
    return run_single("cat", base + ops)


def do_headtail7(tool, args):
    els, opts = parse_args7(tool, args)
    base = base_args(tool, els)
    ops = [prep_operand(tool, e[1])[0] for e in els if e[0] == "pos"]
    mode = None
    for k, _ in opts:
        if k in ("q", "quiet", "silent"):
            mode = "never"
        elif k in ("v", "verbose"):
            mode = "always"
    headers = mode == "always" or (mode is None and len(ops) > 1)
    if not headers:
        return run_single(tool, base + ops)
    rx_hdr = [None]

    def fn(line):
        body, eol = _split_eol(line)
        if body.startswith(b"==> ") and body.endswith(b" <=="):
            mid = body[4:-4]
            if mid in RENAME:
                return b"==> " + RENAME[mid] + b" <==" + eol
        return line
    return run_single(tool, base + ops, fn=fn)


def _vals(opts, names):
    return [v for k, v in opts if k in names]


def exclude_pattern_list(opts):
    """[(is_include, glob)] in command-line order: --include, --exclude, --exclude-from (file read from the opened fd)."""
    out = []
    for k, v in opts:
        if k == "include":
            out.append((True, v))
        elif k == "exclude":
            out.append((False, v))
        elif k == "exclude-from":
            data = b""
            if v != "-":
                for t, nm in RENAME.items():
                    if nm == _enc(v) and t.startswith(b"/dev/fd/"):
                        try:
                            fd = int(t[8:])
                            data = os.pread(fd, 1048576, 0)
                        except (OSError, ValueError):
                            data = b""
                        break
            for ln in data.split(b"\n"):
                if ln:
                    out.append((False, ln.decode("utf-8", "surrogateescape")))
    return out


def gnulib_excluded(pats, f):
    """gnulib excluded_file_name for grep's command-line list (EXCLUDE_WILDCARDS, not anchored; '*' may match '/')."""
    import fnmatch
    if not pats:
        return False

    def match(g):
        if fnmatch.fnmatchcase(f, g):
            return True
        for k, c in enumerate(f):
            if c == "/" and f[k + 1:k + 2] != "/" and fnmatch.fnmatchcase(f[k + 1:], g):
                return True
        return False
    segs = []
    for inc, g in pats:
        if segs and segs[-1][0] == inc:
            segs[-1][1].append(g)
        else:
            segs.append((inc, [g]))
    for inc, globs in reversed(segs):
        if any(match(g) for g in globs):
            return not inc
    first_inc = segs[0][0]
    return True ^ (not first_inc)


def named_link(p, tok):
    """grep applies --include / --exclude to command-line file names too. The helper has already decided (like v1) which
    command-line files stay; to keep grep's own name filter from dropping them because of the /dev/fd/N name, the file is
    handed over as PRIVATE_DIR/k/<original relative path> -> symlink to /dev/fd/N (still the same open file)."""
    d = _ph_dir()
    PH["n"] += 1
    parts = [c for c in p.split("/") if c not in ("", ".")]
    if not parts or ".." in parts:
        parts = [os.path.basename(p.rstrip("/")) or "f"]
    base = os.path.join(d, "k%d" % PH["n"])
    leaf = os.path.join(base, *parts)
    os.makedirs(os.path.dirname(leaf), exist_ok=True)
    os.symlink(tok, leaf)
    add_token(leaf, p)
    return leaf


def do_grep7(args):
    els, opts = parse_args7("grep", args)
    base = base_args("grep", els)
    ops = [e[1] for e in els if e[0] == "pos"]
    directories = "read"
    fname = 0
    lst = quiet = False
    zdata = znull = False
    for k, v in opts:
        if k in ("r", "recursive"):
            directories = "recurse"
        elif k in ("R", "dereference-recursive"):
            directories = "recurse"
        elif k in ("d", "directories"):
            vv = v or ""
            if vv and "recurse".startswith(vv) and not "read".startswith(vv):
                directories = "recurse"
            elif vv and "skip".startswith(vv):
                directories = "skip"
            elif vv and "read".startswith(vv) and not "recurse".startswith(vv):
                directories = "read"
        elif k in ("H", "with-filename"):
            fname = 1
        elif k in ("h", "no-filename"):
            fname = -1
        elif k in ("l", "L", "files-with-matches", "files-without-match"):
            lst = True
        elif k in ("q", "quiet", "silent"):
            quiet = True
        elif k in ("z", "null-data"):
            zdata = True
        elif k in ("Z", "null"):
            znull = LINUX or k == "null"  # BSD grep (Mac test platform): -Z means decompress, not --null; GNU grep on the board: --null
    recursive = directories == "recurse"
    pats = exclude_pattern_list(opts)
    dpats = [(False, v) for k, v in opts if k == "exclude-dir"]
    n_orig = len(ops)
    words, dirs = [], []
    cwd_fd = None
    for p in ops:
        w, kind, fd = prep_operand("grep", p)
        if kind == "file" and pats and gnulib_excluded(pats, p):
            continue
        if kind == "dir" and recursive and dpats and gnulib_excluded(dpats, p):
            continue
        if kind == "dir":
            dirs.append((p, fd, w))
        elif kind == "file" and pats:
            # BSD grep -r (Mac test platform) does not follow a symlink given on the command line: pass the path itself there
            w = named_link(p, w) if (LINUX or not recursive) else p
        words.append(w)
    if n_orig and not words:
        return 1
    if recursive and dirs and not LINUX:
        # non-Linux (the Mac test platform; the board is Linux): /dev/fd/N cannot be walked as a directory there.
        if n_orig == 1:
            p, fd, w = dirs[0]
            cwd_fd = fd
            words = ["."]
            add_token(".", p, True)
        else:
            dw = dict((w, p) for p, fd, w in dirs)
            words = [dw.get(w, w) for w in words]
    if n_orig > 1:
        base = ["-H"] + base
    names_cmdline = lst or fname == 1 or (fname == 0 and n_orig > 1)
    if recursive and not LINUX and fname == 0:
        # BSD grep (Mac test platform) prints file names whenever it recurses, even for one file operand; GNU grep on the board does not
        names_cmdline = True
    names_any = (names_cmdline or (recursive and dirs)) and not quiet
    if not names_any:
        return run_single("grep", base + words, cwd_fd=cwd_fd)
    seps = b"\0" if (zdata or (lst and znull)) else b"\n"
    seps_ok = (b":", b"-", b"\0", b"\n", b"")
    rx = tokre()
    rx_bin = _re.compile(b"^Binary file (.+) matches$")

    def fn(line):
        m = rx.match(line)
        if m:
            tok = m.group(1)
            nxt = line[m.end():m.end() + 1]
            if tok in DIRTOK and nxt == b"/" and recursive:
                return _name_for(tok, nxt) + line[m.end():]
            if tok != b"." and names_cmdline and nxt in seps_ok:
                return RENAME[tok] + line[m.end():]
            return line
        if line.startswith(b"Binary file "):
            body, eol = _split_eol(line)
            mb = rx_bin.match(body)
            if mb and mb.group(1) in RENAME:
                return b"Binary file " + RENAME[mb.group(1)] + b" matches" + eol
        return line
    return run_single("grep", base + words, fn=fn, seps=seps, cap=NAMES_CAP, cwd_fd=cwd_fd)


def _files0_value(els):
    for e in els:
        if e[0] == "pat":
            return e
    return None


def do_wc7(args):
    els = parse_args("wc", args)
    f0 = _files0_value(els)
    base = [e[1] for e in els if e[0] == "arg"]
    ops = [prep_operand("wc", e[1])[0] for e in els if e[0] == "pos"]
    stdin = None
    if f0:
        _, pre, value, form = f0
        if value == "-":
            data = sys.stdin.buffer.read()
        else:
            fd, st = open_normal(value, allow_dir=True)
            if fd is None:
                ph = placeholder(st, value)
                if ph != value:
                    add_token(ph, value)
                data = None
                listarg = ph
            else:
                if stat.S_ISDIR(st.st_mode):
                    data = None
                    os.set_inheritable(fd, True)
                    PASS_FDS.append(fd)
                    listarg = "/dev/fd/%d" % fd
                    add_token(listarg, value, True)
                else:
                    data = read_all(fd)
        if data is not None:
            names = data.split(b"\0")
            if names and names[-1] == b"":
                names.pop()
            words = []
            for nm in names:
                s = nm.decode("utf-8", "surrogateescape")
                words.append(_enc(prep_operand("wc", s)[0]) if s not in ("", "-") else nm)
            payload = b"".join(w + b"\0" for w in words)
            if value == "-":
                r, w = os.pipe()
                import threading

                def feeder():
                    try:
                        for k in range(0, len(payload), 65536):
                            os.write(w, payload[k:k + 65536])
                    except OSError:
                        pass
                    os.close(w)
                threading.Thread(target=feeder, daemon=True).start()
                stdin = r
                listarg = "-"
            else:
                fdl, tmp = tempfile.mkstemp(dir=_ph_dir(), prefix="list")
                os.write(fdl, payload)
                os.close(fdl)
                listarg = tmp
                add_token(tmp, value)
        base = base + ([pre + "=" + listarg] if form == "long_eq" else [pre, listarg])

    def fn(line):
        body, eol = _split_eol(line)
        k = body.rfind(b" ")
        if k >= 0 and body[k + 1:] in RENAME:
            return body[:k + 1] + RENAME[body[k + 1:]] + eol
        return line
    return run_single("wc", base + ops, fn=fn, stdin=stdin)


_SHA_TAG = _re.compile(b"^(SHA256 \\()(.*)(\\) = [0-9a-fA-F]+)$")
_SHA_STD = _re.compile(b"^([0-9a-fA-F]{64} [ *])(.*)$")


def _sha_escape(name, zero):
    if zero or _coreutils_major("sha256sum") == 0:
        # only GNU coreutils sha256sum escapes \ and newline in names; the native macOS sha256sum (Mac test platform) does not
        return name, False
    if b"\\" in name or b"\n" in name or b"\r" in name:
        e = name.replace(b"\\", b"\\\\").replace(b"\n", b"\\n")
        if b"\r" in name and _coreutils_major("sha256sum") >= 9:
            e = e.replace(b"\r", b"\\r")
        return e, True
    return name, False


def _coreutils_major(tool):
    try:
        out = subprocess.run([tool, "--version"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.split(b"\n")[0]
        if b"coreutils" not in out:  # e.g. "sha256sum (Darwin) 1.0" on macOS: not GNU
            return 0
        return int(_re.search(b" ([0-9]+)\\.[0-9]+", out).group(1))
    except Exception:
        return 0


def do_sha256sum7(args):
    if has_opt(args, "c", ("check",)):
        return do_sha256sum(args)
    els = parse_args("sha256sum", args)
    base = [e[1] for e in els if e[0] == "arg"]
    ops = [prep_operand("sha256sum", e[1])[0] for e in els if e[0] == "pos"]
    zero = "z" in short_flags(args) or any("zero".startswith(x) for x in long_names(args))

    def fn(line):
        body, eol = _split_eol(line)
        for rx in (_SHA_TAG, _SHA_STD):
            m = rx.match(body)
            if m and m.group(2) in RENAME:
                nm, esc = _sha_escape(RENAME[m.group(2)], zero)
                if rx is _SHA_TAG:
                    out = m.group(1) + nm + m.group(3)
                else:
                    out = m.group(1) + nm
                return (b"\\" if esc else b"") + out + eol
        return line
    return run_single("sha256sum", base + ops, fn=fn, seps=(b"\0" if zero else b"\n"))


def do_normal_exec(tool, args):
    if tool == "cat":
        return do_cat7(args)
    if tool in ("head", "tail"):
        return do_headtail7(tool, args)
    if tool == "grep":
        return do_grep7(args)
    if tool == "wc":
        return do_wc7(args)
    if tool == "sha256sum":
        return do_sha256sum7(args)
    refuse("tool_not_handled: " + tool)


def do_cap(limit):
    left = limit
    try:
        while left > 0:
            b = os.read(0, min(65536, left))
            if not b:
                return 0
            mv = memoryview(b)
            while mv:
                w = os.write(1, mv)
                mv = mv[w:]
            left -= len(b)
        b = os.read(0, 1)
        if b:
            sys.stderr.write("BSS_NOTE output_truncated: output cut at %d bytes (more data was available; exit code unchanged)\n" % limit)
    except BrokenPipeError:
        return 0
    return 0


OPS = {";", "&&", "||", "|"}
GUARDED = ("cat", "head", "tail", "grep", "egrep", "fgrep", "wc", "sha256sum")


def do_normal_scan(cmd):
    if not (ACTIVE or STRICT):
        return 0
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        toks = list(lex)
    except ValueError:
        return 0
    segs, cur = [], []
    for t in toks:
        if t in OPS or (t and set(t) <= set("<>|&;()")):
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        segs.append(cur)
    for seg in segs:
        i = 0
        prefixed = False
        while i < len(seg) and seg[i] in ("command", "builtin", "exec", "nocorrect"):
            i += 1
            prefixed = True
        if i >= len(seg):
            continue
        word = seg[i]
        name = os.path.basename(word)
        if name in GUARDED and (prefixed or word != name):
            refuse("use_bare_command_name_while_run_active: '%s' (the same-fd wrapper only covers plain cat/head/tail/grep/wc/sha256sum)" % word)
    return 0


def _main_guarded(argv):
    try:
        return main(argv)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass
        return 141
    finally:
        ph_cleanup()


def main(argv):
    if len(argv) < 2:
        return 64
    mode = argv[1]
    if mode == "light-cat":
        return do_light_cat(argv[2:])
    if mode == "light-tail":
        return do_light_tail(argv[2:])
    if mode == "normal-scan":
        return do_normal_scan(argv[2])
    if mode == "normal-exec":
        return do_normal_exec(argv[2], argv[3:])
    if mode == "cap":
        return do_cap(int(argv[2]))
    return 64


if __name__ == "__main__":
    sys.exit(_main_guarded(sys.argv))
PYEOF
export BSS_FDCHECK
exec nice -n 19 timeout -k 2 "$TMO" bash -c "$INNER" bss "$CMD64" </dev/null
