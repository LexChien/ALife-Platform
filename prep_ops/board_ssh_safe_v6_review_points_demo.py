#!/usr/bin/env python3
"""Review-point demonstration for board_ssh_safe_v6: runs the commands from the 2026-12-12 03:59 review (defects A, B, C and the wc / sha256sum suggestion)
directly (what v1 does), through v5 and through v6, in the idle state and with a run active, and prints stdout / rc side by side.
簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 06:10 Asia/Taipei。依據：GrokBot 李雅英 2026-12-12 03:59 對 v5 的複審。新檔；不連板子（假 ssh、假 meminfo）。
Usage: python3 -B board_ssh_safe_v6_review_points_demo.py"""
import os, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
tmp = Path(tempfile.mkdtemp(prefix="bss6demo_", dir=os.environ.get("TMPDIR")))
fake = tmp / "fake_ssh.sh"; fake.write_text('#!/bin/bash\nfor last; do :; done\nexec bash -c "$last"\n'); fake.chmod(0o755)
mem = tmp / "meminfo"; mem.write_text("MemTotal: 8000000 kB\nMemAvailable: %d kB\nSwapFree: 1048576 kB\n" % (5000 * 1024))
fb = tmp / "bin"; fb.mkdir()
(fb / "free").write_text('#!/bin/bash\necho "              total"\necho "Mem: 1 2 3"\n'); (fb / "free").chmod(0o755)
F = tmp / "files"; F.mkdir()
(F / "a.log").write_text("a\nb\nneedle\n"); (F / "pat.txt").write_text("a\nneedle\nzz\n"); (F / "c.log").write_text("nothing\n")
(F / "dd").mkdir(); (F / "dd" / "f.txt").write_text("needle in dd\n")
(tmp / "other").mkdir(); (tmp / "other" / "o.txt").write_text("needle in cwd (wrong place)\n")
os.mkfifo(str(F / "fifo"))
CASES = [  # {P} is replaced by "" (idle: the wrapper runs `cd FILES && cmd`) or by "FILES/" (run active: `cd` is not whitelisted, so absolute operands)
    ("A head -n 1 a.log pat.txt", "head -n 1 {P}a.log {P}pat.txt", ("both",)),
    ("A tail -n 1 a.log pat.txt", "tail -n 1 {P}a.log {P}pat.txt", ("both",)),
    ("A ps | grep -c needle a.log pat.txt", "ps | grep -c needle {P}a.log {P}pat.txt", ("both",)),
    ("A ps | grep -l needle a.log pat.txt", "ps | grep -l needle {P}a.log {P}pat.txt", ("both",)),
    ("A ps | grep -H needle a.log pat.txt", "ps | grep -H needle {P}a.log {P}pat.txt", ("both",)),
    ("B grep -r needle dd (idle; cwd has other files)", "grep -r needle {P}dd", ("idle",)),
    ("C cat a.log MISSING pat.txt", "cat {P}a.log {P}MISSING {P}pat.txt", ("both",)),
    ("C head -n 1 a.log MISSING pat.txt", "head -n 1 {P}a.log {P}MISSING {P}pat.txt", ("both",)),
    ("C ps | grep needle a.log MISSING pat.txt", "ps | grep needle {P}a.log {P}MISSING {P}pat.txt", ("both",)),
    ("wc a.log pat.txt", "wc {P}a.log {P}pat.txt", ("both",)),
    ("sha256sum a.log pat.txt", "sha256sum {P}a.log {P}pat.txt", ("both",)),
    ("wc -c fifo", "wc -c {P}fifo", ("both",)),
    ("wc --files0-from=fifo", "wc --files0-from={P}fifo", ("both",)),
    ("sha256sum fifo", "sha256sum {P}fifo", ("both",)),
    ("sha256sum -c fifo", "sha256sum -c {P}fifo", ("both",)),
]


def direct(cmd, cwd):
    r = subprocess.run(["bash", "-c", cmd], cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def wrapped(ver, cmd, active, cwd):
    e = dict(os.environ, BOARD_SSH_BIN=str(fake), BOARD_SSH_LOG=str(tmp / "calls.jsonl"), BSS_MEMINFO=str(mem), BSS_ROOT=str(tmp / "root"),
             BSS_SKIP_ULIMIT="1", BSS_NO_PGREP="1", BSS_TIMEOUT_NORMAL_ACTIVE="6", BSS_TIMEOUT_NORMAL_IDLE="6", PATH=str(fb) + os.pathsep + os.environ["PATH"])
    if active:
        e["BSS_FAKE_RUN"] = "1"
    try:
        r = subprocess.run([str(HERE / ("board_ssh_safe_%s.sh" % ver)), "--caller", "v6-demo", "--", cmd if cwd is None else "cd %s && %s" % (cwd, cmd)], env=e,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        return r.returncode, r.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return 124, "(outer timeout)"


def show(s):
    return repr(s) if len(s) < 300 else repr(s[:300]) + "..."


bad = 0
for label, cmd, states in CASES:
    for state in ("run-active", "idle"):
        if state == "idle" and "both" not in states and "idle" not in states:
            continue
        if state == "run-active" and "both" not in states:
            continue
        active = state == "run-active"
        cwd = None if active else F
        cmd_s = cmd.format(P=(str(F) + "/") if active else "")
        special = "fifo" in cmd
        out = {v: wrapped(v, cmd_s, active, cwd) for v in ("v5", "v6")}
        if special:  # the direct run would hang on a FIFO; only the wrappers matter
            same6 = out["v6"][0] == 77
            print("[%s] %s\n   v5 rc=%s out=%s\n   v6 rc=%s out=%s  => %s" % (state, label, out["v5"][0], show(out["v5"][1]), out["v6"][0], show(out["v6"][1]), "OK (rc 77, no hang)" if same6 else "NOT OK"))
            bad += 0 if same6 else 1
            continue
        d_rc, d_out = direct(cmd_s, F)
        same6 = out["v6"] == (d_rc, d_out)
        same5 = out["v5"] == (d_rc, d_out)
        print("[%s] %s\n   direct(v1-like) rc=%s out=%s\n   v5 rc=%s %s\n   v6 rc=%s %s  => v6 %s direct" % (
            state, label, d_rc, show(d_out), out["v5"][0], "same as direct" if same5 else "DIFFERS: " + show(out["v5"][1]),
            out["v6"][0], "same as direct" if same6 else "DIFFERS: " + show(out["v6"][1]), "==" if same6 else "!="))
        bad += 0 if same6 else 1
# defect B: the directory operand must be searched, never the cwd
os.makedirs(str(tmp / "other"), exist_ok=True)
r = wrapped("v6", "grep -r needle %s" % (F / "dd"), False, tmp / "other")
ok = "needle in dd" in r[1] and "wrong place" not in r[1]
print("[idle] B grep -r needle <abs dir> with cwd=other: rc=%s out=%s => %s" % (r[0], show(r[1]), "OK (searched the directory)" if ok else "NOT OK"))
bad += 0 if ok else 1
print("SUMMARY: %d cases not OK" % bad)
sys.exit(1 if bad else 0)
