#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""board_ssh_safe_v7 policy helper (Mac side; also shipped to the board and re-run there by the v7 guard).
簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 08:38 Asia/Taipei（實際寫檔時間）。
依據：GrokBot 李雅英 2026-12-12 08:22 對 v6 的複審第 6 點：policy 把引號內 grep pattern 裡的 |python 誤判成 pipe into shell。v1 至 v6 不動；本檔為 v6 policy 的複本，唯一的規則修改：「pipe into shell or interpreter」改成依 shell 斷詞判斷（引號內的 | 不是管線），只在無法斷詞（例如引號不成對）時才退回舊的正規表示式。其餘分類規則與 v6 相同。
（以下為 v6 檔頭原文）簽署 GrokBot ALife (Andreeva)；v6 寫成 2026-12-12 04:30 Asia/Taipei。
依據：GrokBot 李雅英 2026-12-12 03:59 對 v5 的複審（有條件通過，要 v6）。v1 至 v5 不動；本檔為 v5 policy 的複本，分類規則完全相同，v6 的修正都在 guard 端，本檔只改檔頭說明。
依據：GrokBot 李雅英 2026-12-12 02:25 對 v4 的複審（不通過，要 v5）。v1 至 v4 不動；本檔為 v4 policy 的複本，分類規則完全相同，v5 的修正都在 guard 端，本檔只改檔頭說明。
依據：GrokBot 李雅英 2026-12-12 01:10 對 v3 的複核（條件通過）。v1、v2、v3 不動，本檔為新檔（v3 policy 的複本，分類規則與 v3 完全相同：
v4 的修正都在 guard 端，本檔只改檔頭說明。ls 依李雅英裁定不放進 light）。
依據：GrokBot 李雅英 2026-12-12 00:28 對 v2 的複核（不通過，要求新增 v3）。v1、v2 檔案一律不動，本檔為新檔（由 v2 policy 複製後修改）。

New in v3 (relative to v2):
  * light cat / tail: paths under /proc, /dev, /sys are never accepted as file operands (except the fixed /proc whitelist, which the
    guard reads through hard-coded code, not through the generic file path); the guard accepts only regular files (readlink -f + test -f),
    refuses symlinks / devices / FIFOs, 10 s timeout, tail output capped in bytes.
  * whitelisted (matters while a run / HEAVY_JOB.lock is active or --strict): sort -o / --output / --compress-program and grep -r / -R /
    --recursive / --dereference-recursive / -d recurse (incl. combined flags such as -rn, and unique long-option abbreviations) are refused.
  * classify-env: prints KEY=VALUE lines so the board-side guard can re-classify the command itself and not trust the Mac side.

Sub-commands:
  classify <command>   print JSON verdict
      hard_refuse      sudo (rc 76, any state)
      encoding_block   list of encoding / wrapper bypass findings (rc 77, any state)
      whitelisted      v1 read-only whitelist (same rule set as v1; only matters while a run / HEAVY lock is active or --strict)
      light            True when the command is inside the LIGHT whitelist (gate 2560 MiB instead of 3072 MiB)
      light_problem    why it is not light (None when light)
      denied_tokens    csv / _csv_chunks / xlsx / counts_ / SA_ / Flux_ / git / pandas / python / numpy / jupyter
      tier             "light" or "normal"
  classify-env <command>   print HARD= / ENC= / WL= / LIGHT= / DEN= / OK=1 lines (used by the board-side guard)
  log --file F --caller C --cmd CMD --result R --rc N [--meta M]   append one JSON line (Asia/Taipei time)

LIGHT whitelist (read-only, tiny; allowed at MemAvailable >= 2560 MiB; everything else keeps >= 3072 MiB):
  ps (options only; no BSD env display), free (no -s/-c loops), cat of 1..4 files that are /proc/{meminfo,loadavg,uptime,
  swaps,stat,vmstat,pressure/*} or /proc/<pid|self>/{status,limits,oom_score_adj,oom_score,stat,statm,cmdline} or a *.json / *.txt /
  *.log / *.jsonl file (<= 64 KiB, enforced on the board), tail -n N (N <= 50) of ONE *.txt / *.log / *.jsonl file,
  and, only as pipe filters: grep, cut, tr, sort, wc, head -n N, tail -n N (N <= 50) with no file operands.
  Operators allowed: ; && || |   No globs, no $, no ~ in file operands, no '..', no redirects except 2>/dev/null and 2>&1.
  A command carrying a denied token (csv, git, ...) or any encoding finding is never light.
Encoding / wrapper blocks (rc 77 in every state): base64 base32 basenc xxd uudecode, openssl enc|base64, eval, python -c / python -,
  perl|ruby|node|php inline code, bash|sh|zsh|dash|ksh -c, sh/bash here-doc or here-string, ANSI-C quoting $'..',
  printf / echo -e with hex, octal or unicode escapes (and printf %b), pipes into sh / bash / python etc., xargs sh, /dev/stdin, /dev/fd/.
"""
import fcntl
import json
import os
import posixpath
import re
import shlex
import sys
from datetime import datetime, timedelta, timezone

TAIPEI = timezone(timedelta(hours=8))
GATE_NORMAL_MIB = 3072
GATE_LIGHT_MIB = 2560
LIGHT_MAX_LINES = 50
LIGHT_CAT_CAP = 65536

# ---- v1 whitelist (copied unchanged in behaviour) -------------------------------------------------------------------
ALLOWED = {"tail", "head", "cat", "ls", "stat", "ps", "pgrep", "sha256sum", "date", "uptime", "free", "df", "nproc",
           "uname", "hostname", "id", "echo", "wc", "journalctl"}
PIPE_ONLY = {"grep", "cut", "tr", "sort"}
DENY_PATTERNS = [
    ("csv", re.compile(r"csv", re.I)),
    ("_csv_chunks", re.compile(r"_csv_chunks", re.I)),
    ("xlsx", re.compile(r"xlsx", re.I)),
    ("counts_", re.compile(r"counts_", re.I)),
    ("SA_", re.compile(r"(^|[^A-Za-z0-9])SA_")),
    ("Flux_", re.compile(r"flux_", re.I)),
    ("git", re.compile(r"(^|[^A-Za-z0-9])git([^A-Za-z0-9]|$)", re.I)),
    ("pandas", re.compile(r"pandas", re.I)),
    ("python", re.compile(r"python", re.I)),
    ("numpy", re.compile(r"numpy", re.I)),
    ("jupyter", re.compile(r"jupyter", re.I)),
]
OPS = {";", "&&", "||", "|"}
SAFE_REDIRECTS = re.compile(r"2>\s*/dev/null|2>&1")


def denied_tokens(cmd):
    return [name for name, rx in DENY_PATTERNS if rx.search(cmd)]


def _split(cmd):
    cleaned = SAFE_REDIRECTS.sub(" ", cmd)
    lex = shlex.shlex(cleaned, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    return list(lex)


def _segments(cmd):
    """Return (segments, piped_in_flags, problem). Shared by the v1 whitelist and the light whitelist."""
    if not cmd.strip():
        return None, None, "empty command"
    if "\n" in cmd or "\r" in cmd:
        return None, None, "newline in command"
    for bad in ("$(", "`", "<(", ">(", "${", "<<"):
        if bad in cmd:
            return None, None, "forbidden construct %r" % bad
    try:
        toks = _split(cmd)
    except ValueError as exc:
        return None, None, "unparseable: %s" % exc
    segs, cur, piped = [], [], []
    for t in toks:
        if set(t) <= set("<>|&;()") and t not in OPS:
            return None, None, "forbidden operator or redirect %r" % t
        if t in OPS:
            if not cur:
                return None, None, "empty segment before %r" % t
            segs.append(cur)
            piped.append(t == "|")
            cur = []
        else:
            cur.append(t)
    if not cur:
        return None, None, "empty trailing segment"
    segs.append(cur)
    return segs, [False] + piped, None


def v1_whitelist(cmd):
    segs, is_piped, problem = _segments(cmd)
    if problem:
        return False, problem
    for seg, pipe_in in zip(segs, is_piped):
        name = os.path.basename(seg[0])
        args = seg[1:]
        if name in PIPE_ONLY:
            if not pipe_in:
                return False, "%s is allowed only as a pipe filter" % name
            continue
        if name not in ALLOWED:
            return False, "%s is not in the read-only whitelist" % name
        if name in ("tail", "head"):
            joined = " ".join(args)
            bounded = re.search(r"(^|\s)(-n\s*\d+|-n\d+|-c\s*\d+|-c\d+|-\d+)(\s|$)", joined) is not None
            if name == "tail" and re.search(r"(^|\s)(-f|-F|--follow\S*)(\s|$)", joined):
                return False, "tail -f is not allowed"
            if not bounded and not pipe_in:
                return False, "%s needs an explicit -n N" % name
        if name == "journalctl":
            if not any(a.startswith("--since") or a == "-n" or re.match(r"^-n\d+$", a) or a.startswith("--lines") for a in args):
                return False, "journalctl needs --since or -n"
        if name == "cat" and not args and not pipe_in:
            return False, "cat without a file"
    return True, None


def _long_prefix(arg, full, minlen):
    """True when arg (a --long option, optionally with =value) is an abbreviation GNU getopt would resolve to `full`."""
    base = arg.split("=", 1)[0]
    return len(base) >= minlen and full.startswith(base)


def sort_writes_or_execs(args):
    for a in args:
        if a.startswith("--"):
            if _long_prefix(a, "--output", 3):
                return "sort --output writes a file"
            if _long_prefix(a, "--compress-program", 4):
                return "sort --compress-program runs a program"
        elif a.startswith("-") and len(a) > 1 and "o" in a[1:]:
            return "sort -o writes a file"
    return None


def grep_recurses(args):
    for i, a in enumerate(args):
        if a.startswith("--"):
            if _long_prefix(a, "--recursive", 5) or _long_prefix(a, "--dereference-recursive", 5):
                return "grep --recursive reads whole directory trees"
            if a.split("=", 1)[0].startswith("--dir"):
                return "grep --directories can recurse"
        elif a.startswith("-") and len(a) > 1:
            if re.search(r"[rR]", a[1:]):
                return "grep -r / -R reads whole directory trees"
            if a == "-d" and i + 1 < len(args) and args[i + 1].startswith("rec"):
                return "grep -d recurse"
            if a.startswith("-d") and len(a) > 2 and "recurse".startswith(a[2:]):
                return "grep -d recurse"
    return None


def v3_active_extra(cmd):
    """Extra checks that v1/v2 do not have (v1 skips argument checks for the pipe-only filters). Returns a problem or None."""
    segs, _, problem = _segments(cmd)
    if problem:
        return problem
    for seg in segs:
        name = os.path.basename(seg[0])
        if name == "sort":
            problem = sort_writes_or_execs(seg[1:])
        elif name == "grep":
            problem = grep_recurses(seg[1:])
        else:
            problem = None
        if problem:
            return problem
    return None


def v3_whitelist(cmd):
    ok, problem = v1_whitelist(cmd)
    if not ok:
        return ok, problem
    problem = v3_active_extra(cmd)
    if problem:
        return False, problem
    return True, None


# ---- new in v2: encoding / wrapper bypass blocks ---------------------------------------------------------------------
_W0 = r"(?<![A-Za-z0-9_])"
_W1 = r"(?![A-Za-z0-9_])"
_SH = r"(?:ba|z|da|k|a|c|tc)?sh"
_INTERP = r"(?:python[0-9.]*|perl|ruby|node|nodejs|php)"
ENC_RULES = [
    ("base64", re.compile(_W0 + r"base64" + _W1)),
    ("base32", re.compile(_W0 + r"base32" + _W1)),
    ("basenc", re.compile(_W0 + r"basenc" + _W1)),
    ("xxd", re.compile(_W0 + r"xxd" + _W1)),
    ("uudecode", re.compile(_W0 + r"uudecode" + _W1)),
    ("openssl enc", re.compile(_W0 + r"openssl" + _W1 + r"[^;&|]*?(?<![A-Za-z0-9_-])(?:enc|base64)" + _W1)),
    ("eval", re.compile(_W0 + r"eval" + _W1)),
    ("python -c", re.compile(_W0 + r"python[0-9.]*" + _W1 + r"\s+(?:-[A-Za-z]*c(?![A-Za-z])|-(?:\s|$))")),
    ("inline interpreter code", re.compile(_W0 + r"(?:perl|ruby|node|nodejs)" + _W1 + r"\s+-[A-Za-z]*[epE](?![A-Za-z])|" + _W0 + r"php" + _W1 + r"\s+-[A-Za-z]*r(?![A-Za-z])")),
    ("shell -c wrapper", re.compile(_W0 + _SH + _W1 + r"(?:\s+-[-A-Za-z]*)*?\s+(?:-[A-Za-z]*c(?![A-Za-z])|--command)")),
    ("shell reads stdin or here-doc", re.compile(_W0 + _SH + _W1 + r"\s*(?:<<|-s(?![A-Za-z])|-(?:\s|$))")),
    ("ANSI-C quoting", re.compile(r"\$'")),
    ("pipe into shell or interpreter", re.compile(r"\|\s*(?:(?:sudo|env|nohup|exec|command|setsid|nice|timeout)\s+(?:-\S+\s+|[0-9]+\s+)*)*(?:\S*/)?(?:" + _SH + r"|" + _INTERP + r"|xargs|source|\.)" + _W1)),
    ("xargs shell", re.compile(_W0 + r"xargs" + _W1 + r"(?:\s+-\S+(?:\s+\S+)?)*\s+(?:\S*/)?" + _SH + _W1)),
    ("stdin as script", re.compile(r"/dev/stdin|/dev/fd/|/proc/self/fd/")),
    ("source or dot of dynamic input", re.compile(_W0 + r"source" + _W1 + r"\s+<?\(|(?:^|[;&|]\s*)\.\s+<\(")),
]
ESC = re.compile(r"\\(?:x[0-9A-Fa-f]|[0-7]{1,3}|u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8})")
PRINTF = re.compile(_W0 + r"printf" + _W1)
ECHO_E = re.compile(_W0 + r"echo" + _W1 + r"\s+(?:-[A-Za-z]*\s+)*-[A-Za-z]*e")
PRINTF_B = re.compile(_W0 + r"printf" + _W1 + r"[^;&|]*%b")


def _normalize(cmd):
    out = re.sub(r"\$[@*]|\$\{[@*]\}", "", cmd)
    return re.sub(r"[\\'\"]", "", out)


PIPE_RULE = "pipe into shell or interpreter"
_WRAPPERS = {"sudo", "env", "nohup", "exec", "command", "setsid", "nice", "timeout"}
_PIPE_TARGET = re.compile(r"^(?:" + _SH + r"|" + _INTERP + r"|xargs|source|\.)$")


def _mask_quoted(cmd):
    """v7: replace every character inside '...' or "..." by '_' (quotes kept), so a | inside a quoted pattern is not a pipe."""
    out, q, i = [], None, 0
    while i < len(cmd):
        c = cmd[i]
        if q is None:
            if c == "\\" and i + 1 < len(cmd):
                out.append(c + cmd[i + 1])
                i += 2
                continue
            if c in ("'", '"'):
                q = c
            out.append(c)
        elif c == q:
            q = None
            out.append(c)
        elif q == '"' and c == "\\" and i + 1 < len(cmd):
            out.append("__")
            i += 2
            continue
        else:
            out.append("_")
        i += 1
    return "".join(out), q is None


def pipe_into_shell(cmd):
    """v7: True when a real pipe operator (shell word splitting, quotes removed) feeds a shell / interpreter / xargs / source / '.'.
    Falls back to the v2-v6 regular expression only when the command cannot be split (unbalanced quotes)."""
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        toks = list(lex)
    except ValueError:
        rx = dict(ENC_RULES)[PIPE_RULE]
        return bool(rx.search(cmd) or rx.search(_normalize(cmd)))
    for k, t in enumerate(toks):
        if not (t and set(t) <= set("<>|&;()") and "|" in t and t != "||"):
            continue
        j = k + 1
        while j < len(toks):
            w = toks[j]
            if w in _WRAPPERS or re.match(r"^-", w) or re.match(r"^[0-9]+[smhd]?$", w) or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w):
                j += 1
                continue
            break
        if j < len(toks) and _PIPE_TARGET.match(posixpath.basename(toks[j])):
            return True
    masked, ok = _mask_quoted(cmd)
    rx = dict(ENC_RULES)[PIPE_RULE]
    return bool(rx.search(masked))


def encoding_block(cmd):
    found = []
    for variant in (cmd, _normalize(cmd)):
        for name, rx in ENC_RULES:
            if name == PIPE_RULE:
                continue
            if name not in found and rx.search(variant):
                found.append(name)
    if pipe_into_shell(cmd):
        found.append(PIPE_RULE)
    if (PRINTF.search(cmd) or ECHO_E.search(cmd)) and ESC.search(cmd):
        found.append("printf/echo -e hex-octal-unicode escape")
    if PRINTF_B.search(cmd):
        found.append("printf %b")
    return found


# ---- new in v2: light whitelist ---------------------------------------------------------------------------------------
PROC_FIXED = {"/proc/meminfo", "/proc/loadavg", "/proc/uptime", "/proc/swaps", "/proc/stat", "/proc/vmstat",
              "/proc/pressure/memory", "/proc/pressure/cpu", "/proc/pressure/io"}
PROC_PID = re.compile(r"^/proc/(?:[0-9]+|self)/(?:status|limits|oom_score_adj|oom_score|stat|statm|cmdline)$")
CAT_EXT = (".json", ".txt", ".log", ".jsonl")
TAIL_EXT = (".txt", ".log", ".jsonl")
FREE_OPT = re.compile(r"^(?:-[bkmgBhtwlv]+|--(?:si|bytes|kilo|mega|giga|kibi|mebi|gibi|human|total|wide|lohi|committed|tera|tebi|peta|pebi))$")
GREP_FLAGS = re.compile(r"^-[ivEFcoawxnh]+$")


def _special_path(p):
    n = re.sub(r"^/+", "/", posixpath.normpath(p))
    return any(n == d or n.startswith(d + "/") for d in ("/proc", "/dev", "/sys"))


def _bad_path(p):
    if not p or p.startswith("-"):
        return "option-like or empty path"
    if _special_path(p):
        return "/proc, /dev and /sys are only readable through the fixed /proc whitelist"
    if re.search(r"[*?\[\]{}$~\\]", p):
        return "glob, $, ~ or backslash in path"
    if ".." in p.split("/"):
        return "'..' in path"
    return None


def _tail_head_args(args, allow_file):
    """Return (n, files, problem) for -n N / -nN / -N forms; N must be 1..LIGHT_MAX_LINES."""
    n, files, i = None, [], 0
    while i < len(args):
        a = args[i]
        if a == "-n" and i + 1 < len(args) and args[i + 1].isdigit():
            n, i = int(args[i + 1]), i + 2
        elif re.fullmatch(r"-n[0-9]+", a):
            n, i = int(a[2:]), i + 1
        elif re.fullmatch(r"-[0-9]+", a):
            n, i = int(a[1:]), i + 1
        elif a.startswith("-"):
            return None, None, "option %s is not allowed" % a
        else:
            files.append(a)
            i += 1
    if n is None:
        return None, None, "needs an explicit -n N"
    if not 1 <= n <= LIGHT_MAX_LINES:
        return None, None, "-n must be 1..%d" % LIGHT_MAX_LINES
    if files and not allow_file:
        return None, None, "filter takes no file operand"
    return n, files, None


def _light_main(name, args):
    if name == "ps":
        for a in args:
            if re.fullmatch(r"[A-Za-z]*e[A-Za-z]*", a) and not a.startswith("-"):
                return "ps BSD style with e would print environments"
            if "environ" in a:
                return "ps environ is not allowed"
        return None
    if name == "free":
        for a in args:
            if not FREE_OPT.match(a):
                return "free option %s is not allowed (no -s / -c loops)" % a
        return None
    if name == "cat":
        if not 1 <= len(args) <= 4:
            return "cat needs 1..4 files"
        for f in args:
            if f in PROC_FIXED or PROC_PID.match(f):
                continue
            bad = _bad_path(f)
            if bad:
                return "cat %s: %s" % (f, bad)
            if not f.lower().endswith(CAT_EXT):
                return "cat %s: only /proc small files or %s" % (f, "/".join(CAT_EXT))
        return None
    if name == "tail":
        n, files, problem = _tail_head_args(args, True)
        if problem:
            return "tail " + problem
        if len(files) != 1:
            return "tail needs exactly one file"
        bad = _bad_path(files[0])
        if bad:
            return "tail %s: %s" % (files[0], bad)
        if not files[0].lower().endswith(TAIL_EXT):
            return "tail %s: only %s" % (files[0], "/".join(TAIL_EXT))
        return None
    return "%s is not in the light whitelist" % name


def _light_filter(name, args):
    if name in ("head", "tail"):
        _, _, problem = _tail_head_args(args, False)
        return (name + " " + problem) if problem else None
    if name == "grep":
        pos, i, has_e = [], 0, False
        while i < len(args):
            a = args[i]
            if a in ("-m", "-e") and i + 1 < len(args):
                if a == "-e":
                    has_e = True
                elif not args[i + 1].isdigit():
                    return "grep -m needs a number"
                i += 2
            elif GREP_FLAGS.match(a):
                i += 1
            elif a.startswith("-"):
                return "grep option %s is not allowed" % a
            else:
                pos.append(a)
                i += 1
        if len(pos) != (0 if has_e else 1):
            return "grep takes only a pattern (no file operands, no -r)"
        return None
    if name == "cut":
        i = 0
        if not args:
            return "cut needs -d/-f/-c/-b"
        while i < len(args):
            a = args[i]
            if a in ("-d", "-f", "-c", "-b") and i + 1 < len(args):
                i += 2
            elif re.fullmatch(r"-[dfcb].+", a):
                i += 1
            else:
                return "cut option or operand %s is not allowed" % a
        return None
    if name == "tr":
        pos = [a for a in args if not a.startswith("-")]
        opts = [a for a in args if a.startswith("-")]
        if any(not re.fullmatch(r"-[dsc]+", o) for o in opts) or not 1 <= len(pos) <= 2:
            return "tr takes -d/-s/-c and 1..2 character sets only"
        return None
    if name == "sort":
        i = 0
        while i < len(args):
            a = args[i]
            if re.fullmatch(r"-[nrufhV]+", a):
                i += 1
            elif a == "-k" and i + 1 < len(args) and re.fullmatch(r"[0-9,.nr]+", args[i + 1]):
                i += 2
            else:
                return "sort option or operand %s is not allowed" % a
        return None
    if name == "wc":
        if any(not re.fullmatch(r"-[lcwm]+", a) for a in args):
            return "wc takes -l/-c/-w/-m and no files"
        return None
    return "%s is not a light pipe filter" % name


def light_check(cmd):
    if "$" in cmd:
        return "dollar sign in command"
    segs, is_piped, problem = _segments(cmd)
    if problem:
        return problem
    for seg, pipe_in in zip(segs, is_piped):
        name = os.path.basename(seg[0])
        if seg[0] != name:
            return "command must be a bare name, not a path: %s" % seg[0]
        problem = _light_filter(name, seg[1:]) if pipe_in else _light_main(name, seg[1:])
        if problem:
            return problem
    return None


def classify(cmd):
    out = {"command": cmd, "hard_refuse": None, "encoding_block": [], "whitelisted": False, "whitelist_problem": None,
           "light": False, "light_problem": None, "denied_tokens": denied_tokens(cmd), "tier": "normal"}
    if re.search(r"(^|[^A-Za-z0-9_])sudo([^A-Za-z0-9_]|$)", cmd):
        out["hard_refuse"] = "sudo is never allowed (not even sudo -n)"
        return out
    out["encoding_block"] = encoding_block(cmd)
    ok, problem = v3_whitelist(cmd)
    out["whitelisted"], out["whitelist_problem"] = ok, problem
    if out["encoding_block"]:
        out["light_problem"] = "encoding or wrapper finding"
        return out
    if out["denied_tokens"]:
        out["light_problem"] = "denied tokens: " + ",".join(out["denied_tokens"])
        return out
    problem = light_check(cmd)
    if problem:
        out["light_problem"] = problem
        return out
    out["light"], out["tier"] = True, "light"
    return out


def _env_safe(x):
    return re.sub(r"[^A-Za-z0-9_.,/ :=-]", "_", str(x))


def classify_env(cmd):
    """KEY=VALUE lines for the board-side guard (no JSON parser needed in bash). OK=1 is always the last line."""
    v = classify(cmd)
    lines = [
        "HARD=" + ("sudo" if v["hard_refuse"] else ""),
        "ENC=" + _env_safe(",".join(v["encoding_block"])),
        "WL=" + ("1" if v["whitelisted"] else "0"),
        "LIGHT=" + ("1" if v["light"] else "0"),
        "DEN=" + (_env_safe(",".join(v["denied_tokens"])) or "-"),
        "OK=1",
    ]
    return "\n".join(lines)


def log_line(path, caller, cmd, result, rc, meta):
    rec = {"at": datetime.now(TAIPEI).isoformat(timespec="seconds"), "caller": caller, "command": cmd,
           "result": result, "rc": rc, "mac_ppid": os.getppid(), "meta": meta or ""}
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    line = (json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        os.write(fd, line)
    finally:
        os.close(fd)
    return rec


def main(argv):
    if len(argv) >= 3 and argv[1] == "classify":
        print(json.dumps(classify(argv[2]), ensure_ascii=False, sort_keys=True))
        return 0
    if len(argv) >= 3 and argv[1] == "classify-env":
        print(classify_env(argv[2]))
        return 0
    if len(argv) >= 2 and argv[1] == "log":
        import argparse
        ap = argparse.ArgumentParser()
        ap.add_argument("--file", required=True)
        ap.add_argument("--caller", required=True)
        ap.add_argument("--cmd", required=True)
        ap.add_argument("--result", required=True)
        ap.add_argument("--rc", type=int, required=True)
        ap.add_argument("--meta", default="")
        a = ap.parse_args(argv[2:])
        log_line(a.file, a.caller, a.cmd, a.result, a.rc, a.meta)
        return 0
    sys.stderr.write(__doc__)
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv))
