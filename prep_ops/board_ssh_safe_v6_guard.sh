# board_ssh_safe_v6 remote guard (runs on the board, fed through `bash -s`). Not executable on its own.
# 簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 04:30 Asia/Taipei。依據：GrokBot 李雅英 2026-12-12 03:59 對 v5 的複審（有條件通過，要 v6；Lex 授權的 ALife 統籌者）。v1 至 v5 不動；本檔為新檔（由 v5 guard 複製後修改）。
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


def open_checked(path, mode):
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
        fd, st = open_checked(p, "light")
        if st.st_size > CAP_LIGHT:
            refuse("cat_file_over_%d_bytes: %s" % (CAP_LIGHT, p))
        opened.append(("fd", fd))
    rc = 0
    for kind, x in opened:
        if kind == "proc":
            rc = proc_read(x) or rc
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
    fd, st = open_checked(files[0], "light")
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


# ---------------- v6: per-file execution, original names, directories kept as paths, wc / sha256sum in the same helper ----------------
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


def grep_recursive(args):
    return has_opt(args, "rR", ("recursive", "dereference-recursive"))


def do_readers(tool, args):
    els = parse_args(tool, args)
    err_rc = 2 if tool == "grep" else 1
    base = []
    for e in els:
        if e[0] == "arg":
            base.append(e[1])
        elif e[0] == "pat":
            _, pre, value, form = e
            if value == "-":
                if form == "long_eq":
                    base.append(pre + "=-")
                else:
                    base.extend([pre, "-"])
                continue
            fd, st = open_normal(value)
            if fd is None:
                sys.stderr.write("%s: %s: %s\n" % (tool, value, st.strerror))
                return err_rc
            os.set_inheritable(fd, True)
            PASS_FDS.append(fd)
            p = "/dev/fd/%d" % fd
            if form == "long_eq":
                base.append(pre + "=" + p)
            else:
                base.extend([pre, p])
    ops = [e[1] for e in els if e[0] == "pos"]
    recursive = tool == "grep" and grep_recursive(args)
    items = []
    for p in ops:
        if p == "-":
            items.append(("dash", p, None))
            continue
        fd, st = open_normal(p, allow_dir=(tool != "grep" or recursive), dir_by_path=(tool == "grep"))
        if fd is None and st is None:
            items.append(("dir" if recursive else "path", p, None))
        elif fd is None:
            items.append(("missing", p, st))
        elif stat.S_ISDIR(st.st_mode):
            os.set_inheritable(fd, True)
            PASS_FDS.append(fd)
            items.append(("diropen", p, fd))
        else:
            if tool == "cat" and stat.S_ISREG(st.st_mode) and st.st_size > CAP_NORMAL_CAT:
                refuse("cat_file_over_%d_bytes: %s" % (CAP_NORMAL_CAT, p))
            items.append(("file", p, fd))
    implicit = False
    if not items:
        items = [("dash", "-", None)]
        implicit = True
    multi = len(items) > 1
    follow = tool == "tail" and has_opt(args, "fF", ("follow", "retry"))
    if tool == "cat":
        return do_cat(base, items, args)
    if tool in ("head", "tail"):
        return do_head_tail(tool, base, items, args, multi, follow)
    return do_grep(base, items, args, multi, implicit, recursive)


def do_cat(base, items, args):
    sf = short_flags(args)
    numbering = ("n" in sf) or has_opt(args, "", ("number",))
    nonblank = ("b" in sf) or has_opt(args, "", ("number-nonblank",))
    rc_all = 0
    counter = 1
    for kind, p, fd in items:
        if kind == "missing":
            sys.stderr.write("cat: %s: %s\n" % (p, fd.strerror))
            rc_all = 1
            continue
        if kind == "dash":
            rc, _ = run_tool("cat", base)
        elif kind in ("dir", "path"):
            rc, _ = run_tool("cat", base + [p])
        elif kind == "diropen":
            rc = run_dir("cat", base, p, fd)
        elif numbering or nonblank:
            rc, out = run_tool("cat", base, stdin=fd, capture=True)
            lines = out.split(b"\n")
            res = []
            for k, ln in enumerate(lines):
                if k == len(lines) - 1 and ln == b"":
                    break
                if b"\t" in ln:
                    num, rest = ln.split(b"\t", 1)
                    if num.strip().isdigit():
                        if LINUX:
                            ln = b"%6d\t" % counter + rest
                            counter += 1
                res.append(ln)
            data = b"\n".join(res) + (b"\n" if out.endswith(b"\n") else b"")
            try:
                sys.stdout.buffer.write(data)
                sys.stdout.buffer.flush()
            except BrokenPipeError:
                return 141
        else:
            rc, _ = run_tool("cat", base, stdin=fd)
        if rc != 0 and rc_all == 0:
            rc_all = rc
    return rc_all


def do_head_tail(tool, base, items, args, multi, follow):
    q = has_opt(args, "q", ("quiet", "silent"))
    v = has_opt(args, "v", ("verbose",))
    show = (multi and not q) or (v and not q)
    rc_all = 0
    first = True
    for kind, p, fd in items:
        if kind == "missing":
            if LINUX:
                sys.stderr.write("%s: cannot open '%s' for reading: %s\n" % (tool, p, fd.strerror))
            else:
                sys.stderr.write("%s: %s: %s\n" % (tool, p, fd.strerror))
            rc_all = 1
            continue
        if show:
            name = "standard input" if kind == "dash" else p
            try:
                sys.stdout.buffer.write(((b"" if first else b"\n") + b"==> " + name.encode("utf-8", "surrogateescape") + b" <==\n"))
                sys.stdout.buffer.flush()
            except BrokenPipeError:
                return 141
        first = False
        if kind == "dash":
            rc, _ = run_tool(tool, base)
        elif kind in ("dir", "path"):
            rc, _ = run_tool(tool, base + [p])
        elif kind == "diropen":
            rc = run_dir(tool, base, p, fd)
        elif follow:
            os.set_inheritable(fd, True)
            PASS_FDS.append(fd)
            rc, _ = run_tool(tool, base + ["/dev/fd/%d" % fd])
        else:
            rc, _ = run_tool(tool, base, stdin=fd)
        if rc != 0 and rc_all == 0:
            rc_all = rc
    return rc_all


def grep_name_mode(args, multi):
    sf = short_flags(args)
    ln = long_names(args)

    def anylong(names):
        return any(full.startswith(x) for x in ln for full in names)
    h = "h" in sf or anylong(("no-filename",))
    H = "H" in sf or anylong(("with-filename",))
    lst = ("l" in sf) or ("L" in sf) or anylong(("files-with-matches", "files-without-match"))
    if lst:
        return False, True
    if H:
        return True, False
    if h:
        return False, False
    return multi, False


def do_grep(base, items, args, multi, implicit, recursive=False):
    want_prefix, list_mode = grep_name_mode(args, multi and not implicit)
    any_match, any_err, worst = False, False, 0
    for kind, p, fd in items:
        if kind == "missing":
            sys.stderr.write("grep: %s: %s\n" % (p, fd.strerror))
            any_err = True
            continue
        argv = list(base)
        capture = list_mode or want_prefix
        if kind == "dash":
            rc, out = run_tool("grep", argv, capture=capture)
        elif kind in ("dir", "path"):
            rc, out = run_tool("grep", argv + [p], capture=False)
            if rc == 0:
                any_match = True
            elif rc != 1:
                any_err = True
                worst = rc
            continue
        elif recursive and LINUX:
            # GNU: recursive grep on the same opened file via stdin ("-"); names follow the usual multi / -H / -l rules via --label
            if want_prefix or list_mode:
                argv = ["--label=" + p] + argv
            if want_prefix:
                argv = ["-H"] + argv
            rc, out = run_tool("grep", argv + ["-"], stdin=fd, capture=capture)
        elif recursive:
            # BSD: recursive grep reads stdin as "search the cwd", so hand it the same opened file by /dev/fd/N and restore the name
            # recursive grep never reads stdin as a file: hand it the same opened file by /dev/fd/N and restore the name
            os.set_inheritable(fd, True)
            PASS_FDS.append(fd)
            dev = "/dev/fd/%d" % fd
            rc, out, err = run_tool("grep", argv + [dev], capture=True, caperr=True)
            if out:
                out = out.replace(dev.encode(), p.encode("utf-8", "surrogateescape"))
                sys.stdout.buffer.write(out)
                sys.stdout.buffer.flush()
            if err:
                sys.stderr.buffer.write(err.replace(dev.encode(), p.encode("utf-8", "surrogateescape")))
                sys.stderr.buffer.flush()
            out = None  # already written above
        else:
            if want_prefix or list_mode:
                argv = ["--label=" + p] + argv
            if want_prefix:
                argv = ["-H"] + argv
            rc, out = run_tool("grep", argv, stdin=fd, capture=capture)
        if capture and out:
            try:
                sys.stdout.buffer.write(out)
                sys.stdout.buffer.flush()
            except BrokenPipeError:
                return 141
        if rc == 0:
            any_match = True
        elif rc != 1:
            any_err = True
            worst = rc
    if any_err:
        return worst if worst not in (0, 1, 2) else 2
    return 0 if any_match else 1


def wc_width(rows, totals, sel, n_opened):
    allnums = [v for nums, _ in rows for v in nums] + list(totals)
    w = max([len(str(v)) for v in allnums] + [1])
    if LINUX and (n_opened > 1 or len(sel) > 1):
        w = max(w, 2)  # GNU wc pads to at least 2 when more than one operand or more than one count column is printed
    if not LINUX:
        w = max(w, 7)  # BSD wc: later columns padded to 7, first to 8 (see fmt)
    return w


def do_wc(args):
    els = parse_args("wc", args)
    files0 = [e for e in els if e[0] == "pat"]
    base = [e[1] for e in els if e[0] == "arg"]
    if files0:
        _, pre, value, form = files0[0]
        if value == "-":
            data = sys.stdin.buffer.read()
        else:
            fd, st = open_normal(value, allow_dir=True)
            if fd is None:
                sys.stderr.write("wc: cannot open '%s' for reading: %s\n" % (value, st.strerror))
                return 1
            data = read_all(fd)
        names = [x.decode("utf-8", "surrogateescape") for x in data.split(b"\0")]
        if names and names[-1] == "":
            names.pop()
    else:
        names = [e[1] for e in els if e[0] == "pos"]
    if not names:
        rc, _ = run_tool("wc", base)
        return rc
    opened = []
    for p in names:
        if p == "-":
            opened.append(("dash", p, None))
            continue
        fd, st = open_normal(p, allow_dir=True)
        if fd is None:
            opened.append(("missing", p, st))
        elif stat.S_ISDIR(st.st_mode):
            os.set_inheritable(fd, True)
            PASS_FDS.append(fd)
            opened.append(("diropen", p, fd))
        else:
            opened.append(("file", p, fd))
    sf = short_flags(args)
    ln = long_names(args)
    sel = []
    for ch, longs in (("l", "lines"), ("w", "words"), ("m", "chars"), ("c", "bytes"), ("L", "max-line-length")):
        if ch in sf or any(longs.startswith(x) for x in ln):
            sel.append(ch)
    if not sel:
        sel = ["l", "w", "c"]
    totals = [0] * len(sel)
    rc_all = 0
    rows = []
    for kind, p, fd in opened:
        if kind == "missing":
            sys.stderr.write("wc: %s: %s\n" % (p, fd.strerror))
            rc_all = 1
            continue
        if kind == "dash":
            rc, out = run_tool("wc", base, capture=True)
            label = None
        elif kind == "diropen":
            dev = "/dev/fd/%d" % fd
            rc, out, err = run_tool("wc", base + [dev], capture=True, caperr=True)
            if err:
                sys.stderr.buffer.write(err.replace(dev.encode(), p.encode("utf-8", "surrogateescape")))
                sys.stderr.buffer.flush()
            label = p
        else:
            rc, out = run_tool("wc", base, stdin=fd, capture=True)
            label = p
        if rc != 0:
            rc_all = rc
        nums = []
        for f in out.split():
            try:
                nums.append(int(f))
            except ValueError:
                break
        if len(nums) == len(sel) + 1 and kind == "diropen":
            nums = nums[:len(sel)]
        if len(nums) != len(sel):
            sys.stdout.buffer.write(out)
            continue
        for k, (c, v) in enumerate(zip(sel, nums)):
            totals[k] = max(totals[k], v) if c == "L" else totals[k] + v
        rows.append((nums, label))
    width = wc_width(rows, totals, sel, len(opened))

    def fmt(nums, label):
        if not LINUX:
            # BSD wc: first printed column padded to 8, each later column padded to 7 (one separating space)
            s = " ".join("%*d" % (width + (1 if k == 0 else 0), v) for k, v in enumerate(nums))
        else:
            s = " ".join("%*d" % (width, v) for v in nums)
        if label is not None:
            s += " " + label
        return s + "\n"
    text = "".join(fmt(nums, label) for nums, label in rows)
    if len(opened) > 1:
        text += fmt(totals, "total")
    sys.stdout.buffer.write(text.encode("utf-8", "surrogateescape"))
    sys.stdout.buffer.flush()
    return rc_all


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


def do_normal_exec(tool, args):
    if tool == "wc":
        return do_wc(args)
    if tool == "sha256sum":
        return do_sha256sum(args)
    return do_readers(tool, args)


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
