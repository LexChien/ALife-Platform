#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""board_ssh_safe_v1 policy helper (Mac side). 簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-11 23:30 Asia/Taipei。
依據：李雅英 2026-12-11 23:22 裁定第 1 點（Mac 端統一連板入口）。

Two sub-commands:
  classify <command>   print JSON verdict: hard_refuse, whitelisted (read-only whitelist), denied_tokens.
  log --file F --caller C --cmd CMD --result R --rc N [--meta M]   append one JSON line (Asia/Taipei time).

Whitelist (applies whenever the board has a formal run or runs/HEAVY_JOB.lock, or with --strict):
  tail/head (bounded by -n/-c, no -f), cat (files <= 1 MiB, enforced on the board), ls, stat, ps, pgrep, sha256sum,
  date, uptime, free, df, nproc, uname, hostname, id, echo, wc, journalctl (needs --since or -n), and, ONLY as pipe
  filters, grep, cut, tr, sort. Operators allowed: ; && || |  Redirects other than 2>/dev/null and 2>&1 are refused.
  Command substitution, backticks, background (&), subshells, here-docs and newlines are refused.
Denied tokens while a run is active: csv, _csv_chunks, xlsx, counts_, SA_, Flux_, git, pandas, python (numpy, jupyter).
Always refused (any state): sudo (even `sudo -n`).
"""
import fcntl
import json
import os
import re
import shlex
import sys
import time
from datetime import datetime, timedelta, timezone

TAIPEI = timezone(timedelta(hours=8))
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


def classify(cmd):
    out = {"command": cmd, "hard_refuse": None, "whitelisted": False, "whitelist_problem": None,
           "denied_tokens": denied_tokens(cmd)}
    if re.search(r"(^|[^A-Za-z0-9_])sudo([^A-Za-z0-9_]|$)", cmd):
        out["hard_refuse"] = "sudo is never allowed (not even sudo -n)"
        return out
    if not cmd.strip():
        out["whitelist_problem"] = "empty command"
        return out
    if "\n" in cmd or "\r" in cmd:
        out["whitelist_problem"] = "newline in command"
        return out
    for bad in ("$(", "`", "<(", ">(", "${", "<<"):
        if bad in cmd:
            out["whitelist_problem"] = "forbidden construct %r" % bad
            return out
    try:
        toks = _split(cmd)
    except ValueError as exc:
        out["whitelist_problem"] = "unparseable: %s" % exc
        return out
    segs, cur, piped = [], [], []
    for t in toks:
        if set(t) <= set("<>|&;()") and t not in OPS:
            out["whitelist_problem"] = "forbidden operator or redirect %r" % t
            return out
        if t in OPS:
            if not cur:
                out["whitelist_problem"] = "empty segment before %r" % t
                return out
            segs.append(cur)
            piped.append(None)
            cur = []
            piped[-1] = (t == "|")
        else:
            cur.append(t)
    if not cur:
        out["whitelist_problem"] = "empty trailing segment"
        return out
    segs.append(cur)
    is_piped = [False] + [bool(p) for p in piped]
    for seg, pipe_in in zip(segs, is_piped):
        name = os.path.basename(seg[0])
        args = seg[1:]
        if name in PIPE_ONLY:
            if not pipe_in:
                out["whitelist_problem"] = "%s is allowed only as a pipe filter" % name
                return out
            continue
        if name not in ALLOWED:
            out["whitelist_problem"] = "%s is not in the read-only whitelist" % name
            return out
        if name in ("tail", "head"):
            joined = " ".join(args)
            bounded = re.search(r"(^|\s)(-n\s*\d+|-n\d+|-c\s*\d+|-c\d+|-\d+)(\s|$)", joined) is not None
            if name == "tail" and re.search(r"(^|\s)(-f|-F|--follow\S*)(\s|$)", joined):
                out["whitelist_problem"] = "tail -f is not allowed"
                return out
            if not bounded and not pipe_in:
                out["whitelist_problem"] = "%s needs an explicit -n N" % name
                return out
        if name == "journalctl":
            if not any(a.startswith("--since") or a == "-n" or re.match(r"^-n\d+$", a) or a.startswith("--lines") for a in args):
                out["whitelist_problem"] = "journalctl needs --since or -n"
                return out
        if name == "cat" and not args and not pipe_in:
            out["whitelist_problem"] = "cat without a file"
            return out
    out["whitelisted"] = True
    return out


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
