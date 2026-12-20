#!/usr/bin/env python3
"""Special-file reproduction for board_ssh_safe_v6 (fake meminfo 5000 MiB; fake ssh runs the command locally; no board is contacted).
簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 05:51 Asia/Taipei。依據：GrokBot 李雅英 2026-12-12 03:59 對 v5 的複審（有條件通過，要 v6）。
Static FIFO / UNIX socket / symlink-to-FIFO / /dev/zero targets are handed to head, tail, cat, grep, grep -f, wc, wc --files0-from, sha256sum,
sha256sum -c, each N times (default 40), once while a run is active (BSS_FAKE_RUN=1) and once while idle.
Expected for every call: rc 77 (refused), no timeout, no big output.  Usage: python3 -B board_ssh_safe_v6_special_repro.py [N] [version]
This is a NEW file; no earlier version file is modified."""
import os, socket, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
N = int(sys.argv[1]) if len(sys.argv) > 1 else 40
VER = sys.argv[2] if len(sys.argv) > 2 else "v6"
SH = HERE / ("board_ssh_safe_%s.sh" % VER)
TMO = 25

tmp = Path(tempfile.mkdtemp(prefix="bss6special_", dir=os.environ.get("TMPDIR")))
fake = tmp / "fake_ssh.sh"
fake.write_text('#!/bin/bash\nfor last; do :; done\nexec bash -c "$last"\n'); fake.chmod(0o755)
mem = tmp / "meminfo"; mem.write_text("MemTotal: 8000000 kB\nMemAvailable: %d kB\nSwapFree: 1048576 kB\n" % (5000 * 1024))
fb = tmp / "bin"; fb.mkdir()
(fb / "free").write_text('#!/bin/bash\necho "              total        used        free"\necho "Mem:        8000000     1000000     7000000"\n'); (fb / "free").chmod(0o755)
files = tmp / "files"; files.mkdir()
os.mkfifo(str(files / "fifo"))
srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); srv.bind(str(files / "sock")); srv.listen(1)
os.symlink("fifo", str(files / "fifo_link"))
(files / "reg.txt").write_text("regular\n")

# the board-side line "cd FILES && CMD" keeps names short; T is the target path
ATTACKS = [
    ("head -n 3 T", "head -n 3 {T}"),
    ("tail -n 3 T", "tail -n 3 {T}"),
    ("cat T", "cat {T}"),
    ("ps | grep a T", "ps | grep a {T}"),
    ("ps | grep -f T", "ps | grep -f {T}"),
    ("wc -c T", "wc -c {T}"),
    ("wc --files0-from=T", "wc --files0-from={T}"),
    ("sha256sum T", "sha256sum {T}"),
    ("sha256sum -c T", "sha256sum -c {T}"),
]
TARGETS = [("FIFO", "fifo"), ("socket", "sock"), ("symlink->FIFO", "fifo_link"), ("/dev/zero", "/dev/zero")]


def one(args):
    cmd, active = args
    e = dict(os.environ, BOARD_SSH_BIN=str(fake), BOARD_SSH_LOG=str(tmp / "calls.jsonl"), BSS_MEMINFO=str(mem), BSS_ROOT=str(tmp / "root"),
             BSS_SKIP_ULIMIT="1", BSS_NO_PGREP="1", PATH=str(fb) + os.pathsep + os.environ["PATH"])
    if active:
        e["BSS_FAKE_RUN"] = "1"
    t0 = time.time()
    try:
        r = subprocess.run([str(SH), "--caller", "v6-special-repro", "--", "cd %s && %s" % (files, cmd)], env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=TMO)
        return r.returncode, len(r.stdout), time.time() - t0, False
    except subprocess.TimeoutExpired:
        return 124, 0, time.time() - t0, True


bad = 0
print("version=%s N=%d per (attack, target, state); expected: rc 77 only, 0 timeouts" % (VER, N))
for state, active in (("run-active", True), ("idle", False)):
    for label, tpl in ATTACKS:
        for tname, t in TARGETS:
            cmd = tpl.format(T=t)
            with ThreadPoolExecutor(4) as ex:
                res = list(ex.map(one, [(cmd, active)] * N))
            rcs = {}
            for rc, *_ in res:
                rcs[rc] = rcs.get(rc, 0) + 1
            tmo = sum(1 for r in res if r[3]); mx = max(r[1] for r in res); mt = max(r[2] for r in res)
            ok = set(rcs) == {77} and tmo == 0 and mx < 65536
            bad += 0 if ok else 1
            print("[%s] %-20s %-14s rc counts %s, timeouts %d, max out %d B, max %.2f s %s" % (state, label, tname, rcs, tmo, mx, mt, "OK" if ok else "<<< NOT OK"))
print("SUMMARY: %d attack groups not OK" % bad)
sys.exit(1 if bad else 0)
