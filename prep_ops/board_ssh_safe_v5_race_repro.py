#!/usr/bin/env python3
"""Swap-attack reproduction for the board_ssh_safe normal tier (Mac only; fake meminfo 5000 MiB; fake ssh runs the command locally; no board).
簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 02:48 Asia/Taipei。依據：GrokBot 李雅英 2026-12-12 02:25 對 v4 的複審第 6 節。
A thread flips <path> between a regular file and a symlink to /dev/zero (fresh object + atomic rename each time) while the wrapper runs
head -n 3 / cat .dat / tail -n 3 .dat / ps | grep l <file> / ps | grep -f <patfile> <file> in the normal tier with a run active.
Usage:  python3 -B board_ssh_safe_v5_race_repro.py v4|v5 [scale]      (scale 1 = review counts 120/60/60/60/60; default 1)
Prints one line per attack: rc counts, calls that returned rc 0 with an unexpected (non "regular content") output, max bytes, timeouts."""
import os, subprocess, sys, tempfile, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ver = sys.argv[1]
scale = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
SH = HERE / ("board_ssh_safe_%s.sh" % ver)
RUN_TIMEOUT = 20


class Swapper:
    def __init__(self, path):
        self.path, self.n, self.stop = str(path), 0, threading.Event()
        self.t = threading.Thread(target=self.run, daemon=True)

    def run(self):
        tmp = self.path + ".swap"
        while not self.stop.is_set():
            try:
                if self.n % 2 == 0:
                    os.symlink("/dev/zero", tmp)
                else:
                    with open(tmp, "w") as fh:
                        fh.write("regular content\n")
                os.rename(tmp, self.path)
            except OSError:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
            self.n += 1

    def __enter__(self):
        self.t.start()
        return self

    def __exit__(self, *a):
        self.stop.set()
        self.t.join(5)


def main():
    tmp = Path(tempfile.mkdtemp(prefix="bssrace_"))
    files, root = tmp / "files", tmp / "root"
    files.mkdir()
    (root / "runs").mkdir(parents=True)
    (root / "runs" / "HEAVY_JOB.lock").write_text("x")
    mem = tmp / "meminfo"
    mem.write_text("MemTotal: 8000000 kB\nMemAvailable: %d kB\nSwapFree: 1048576 kB\n" % (5000 * 1024))
    fake = tmp / "fake_ssh.sh"
    fake.write_text('#!/bin/bash\nfor last; do :; done\nexec bash -c "$last"\n')
    fake.chmod(0o755)
    env = dict(os.environ, BOARD_SSH_BIN=str(fake), BOARD_SSH_LOG=str(tmp / "calls.jsonl"), BSS_MEMINFO=str(mem), BSS_ROOT=str(root),
               BSS_SKIP_ULIMIT="1", BSS_NO_PGREP="1", BSS_FAKE_RUN="1")
    okpat = files / "ok_for_pat.md"
    okpat.write_text("regular content\nsomething else\n")
    attacks = [("head -n 3 nrace.log", "head -n 3 %s", 120), ("cat nrace.dat", "cat %s", 60), ("tail -n 3 nrace2.dat", "tail -n 3 %s", 60),
               ("ps | grep l nrace3.log", "ps | grep l %s", 60), ("ps | grep -f nrace4.pat ok_for_pat.md", "ps | grep -f %%s %s" % okpat, 60)]
    names = ["nrace.log", "nrace.dat", "nrace2.dat", "nrace3.log", "nrace4.pat"]
    print("version=%s scale=%s wrapper=%s" % (ver, scale, SH.name))
    for (label, fmt, n), name in zip(attacks, names):
        n = max(1, int(n * scale))
        target = files / name
        target.write_text("regular content\n")
        counts, bad, maxb, maxt, tmo = {}, 0, 0, 0.0, 0
        with Swapper(target) as sw:
            for _ in range(n):
                t0 = time.time()
                try:
                    r = subprocess.run([str(SH), "--caller", "race-repro"] + ["--", fmt % target], env=env, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, timeout=RUN_TIMEOUT)
                    rc, out = r.returncode, r.stdout
                except subprocess.TimeoutExpired:
                    rc, out, tmo = 124, b"", tmo + 1
                el = time.time() - t0
                counts[rc] = counts.get(rc, 0) + 1
                maxb, maxt = max(maxb, len(out)), max(maxt, el)
                if rc == 0 and out != b"regular content\n":
                    bad += 1
        print("%-42s n=%-3d rc=%s  rc0_with_wrong_content=%d  max_out_bytes=%d  max_s=%.2f  timeouts=%d  swaps=%d" % (
            label, n, dict(sorted(counts.items())), bad, maxb, maxt, tmo, sw.n))


main()
