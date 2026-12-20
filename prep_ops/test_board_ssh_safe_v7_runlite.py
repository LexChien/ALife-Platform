#!/usr/bin/env python3
"""Tests for board_ssh_safe_v7_runlite.sh (run-time minimal read-only mode).
簽署 GrokBot ALife (Andreeva)；寫成 2026-12-12 09:32 Asia/Taipei（實際寫檔時間）；依據 GrokBot 李雅英 2026-12-12 09:31 裁定。
The board is never contacted: a fake ssh runs the board-side script locally against a private temporary project root.
"""
import json, os, subprocess, tempfile, threading, time, unittest
from pathlib import Path


def _alife_board_root():
    """Board project root from ALIFE_BOARD_ROOT (environment or repo-root .env); fallback: this repo root."""
    root = Path(__file__).resolve().parent.parent
    val = os.environ.get("ALIFE_BOARD_ROOT")
    if not val:
        try:
            for line in (root / ".env").read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("ALIFE_BOARD_ROOT="):
                    val = line.split("=", 1)[1].strip().strip(chr(39) + chr(34))
        except OSError:
            pass
    return (val or str(root)).rstrip("/")


BOARD_ROOT = _alife_board_root()

HERE = Path(__file__).resolve().parent
SH = HERE / "board_ssh_safe_v7_runlite.sh"
REMOTE = HERE / "board_ssh_safe_v7_runlite_remote.sh"
WL = ["status/RUN8A_WAITER_STATUS_v6r3.jsonl", "status/RUN8B_WAITER_STATUS_r6.jsonl", "prep_run8B/status/RUN8B_WAITER_STATUS_backfill.jsonl",
      "runs/wcm_run8A/a.log", "runs/wcm_run8A/sub/b.log"]


class RunliteCase(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.tmp = Path(self.t.name)
        self.log = self.tmp / "calls.jsonl"
        self.mem = self.tmp / "meminfo"
        self.root = self.tmp / "root"
        (self.root / "runs").mkdir(parents=True)
        (self.root / "runs" / "HEAVY_JOB.lock").write_text("x")
        for rel in WL:
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("".join("%s line %d\n" % (rel, i) for i in range(100)))
        fake = self.tmp / "fake_ssh.sh"
        fake.write_text('#!/bin/bash\n# fake ssh: run the last argument locally as the remote command (stdin is passed through)\nfor last; do :; done\nexec bash -c "$last"\n')
        fake.chmod(0o755)
        self.fake = fake
        self.n = 0
        self.set_mem(3000)

    def tearDown(self):
        self.t.cleanup()

    def set_mem(self, mib):
        self.mem.write_text("MemTotal:   8000000 kB\nMemAvailable:   %d kB\nSwapFree:   1048576 kB\n" % (mib * 1024))

    def run_sh(self, cmd, state=None, timeout=60):
        """state=None: a fresh rate-limit file per call, so tests other than the rate-limit test are not throttled."""
        if state is None:
            self.n += 1
            state = self.tmp / ("state_%d.txt" % self.n)
        e = dict(os.environ, BOARD_SSH_BIN=str(self.fake), BOARD_SSH_LOG=str(self.log), BSS_MEMINFO=str(self.mem),
                 BSS_ROOT=str(self.root), BSS_RUNLITE_STATE=str(state))
        t0 = time.time()
        r = subprocess.run([str(SH), "--caller", "runlite-test", "--", cmd], env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        r.elapsed = time.time() - t0
        r.out = r.stdout.decode("utf-8", "replace")
        r.err = r.stderr.decode("utf-8", "replace")
        r.state = Path(state)
        return r

    def last_log(self):
        return json.loads(self.log.read_text().splitlines()[-1])


class TestRunliteAllowed(RunliteCase):
    def test_meminfo_ps_tail_and_memory_logged(self):
        r = self.run_sh("cat /proc/meminfo")
        self.assertEqual(r.returncode, 0, r.err)
        self.assertEqual(r.out, self.mem.read_text())
        meta = self.last_log()["meta"]
        self.assertIn("v=7runlite", meta)
        self.assertIn("mem_before_mib=3000", meta)
        self.assertIn("mem_after_mib=3000", meta)
        r = self.run_sh("ps")
        self.assertEqual(r.returncode, 0, r.err)
        self.assertIn("PID", r.out.splitlines()[0].upper())
        self.assertLessEqual(max(len(x) for x in r.out.splitlines()), 300)
        for rel in WL:
            for n in (1, 5, 50):
                r = self.run_sh("tail -n %d %s" % (n, rel))
                self.assertEqual(r.returncode, 0, rel + r.err)
                self.assertEqual(r.out, "".join("%s line %d\n" % (rel, i) for i in range(100 - n, 100)))
                meta = self.last_log()["meta"]
                self.assertIn("mem_before_mib=3000", meta)
                self.assertIn("mem_after_mib=3000", meta)
        r = self.run_sh("tail -n 3 " + BOARD_ROOT + "/status/RUN8A_WAITER_STATUS_v6r3.jsonl")
        self.assertEqual(r.returncode, 0, r.err)

    def test_memory_threshold_2559_refused_2560_passes(self):
        self.set_mem(2559)
        for c in ("cat /proc/meminfo", "ps", "tail -n 5 " + WL[0]):
            r = self.run_sh(c)
            self.assertEqual(r.returncode, 75, c + r.err)
            self.assertEqual(r.out, "")
            self.assertIn("low_memory", r.err)
            self.assertIn("mem_before_mib=2559", self.last_log()["meta"])
        self.set_mem(2560)
        for c in ("cat /proc/meminfo", "ps", "tail -n 5 " + WL[0]):
            r = self.run_sh(c)
            self.assertEqual(r.returncode, 0, c + r.err)
            self.assertIn("mem_before_mib=2560", self.last_log()["meta"])
        self.mem.write_text("MemTotal: 1 kB\n")
        self.assertEqual(self.run_sh("ps").returncode, 75)

    def test_only_while_heavy_lock_exists(self):
        (self.root / "runs" / "HEAVY_JOB.lock").rename(self.root / "runs" / "HEAVY_JOB.lock.parked")
        r = self.run_sh("cat /proc/meminfo")
        self.assertEqual(r.returncode, 77)
        self.assertIn("HEAVY_JOB.lock", r.err)
        self.assertEqual(r.out, "")


class TestRunliteRefusals(RunliteCase):
    def test_commands_outside_the_three_forms_are_77(self):
        cmds = ["free -m", "cat /etc/passwd", "cat /proc/meminfo; ls", "cat /proc/meminfo | sh", "cat /proc/meminfo /proc/meminfo",
                "ps aux", "ps -ef", "ps -eo pid,args", "tail -f " + WL[0], "tail -n 5 " + WL[0] + " " + WL[1], "tail -5 " + WL[0],
                "tail -n 51 " + WL[0], "tail -n 0 " + WL[0], "tail -n -1 " + WL[0], "grep x " + WL[0], "head -n 5 " + WL[0],
                "cat " + WL[0], "ls status", "uptime", "echo $(id)", "python3 -c 1", "bash -c ps", "tail -n 5 '" + WL[0] + "'"]
        for c in cmds:
            r = self.run_sh(c)
            self.assertEqual(r.returncode, 77, c + " | " + r.err)
            self.assertEqual(r.out, "", c)
            self.assertFalse(r.state.exists(), "a refused command must not use the 10-minute slot: " + c)

    def test_paths_outside_the_whitelist_are_77(self):
        (self.root / "status" / "OTHER.jsonl").write_text("x\n")
        (self.root / "runs" / "wcm_run8B").mkdir()
        (self.root / "runs" / "wcm_run8B" / "x.log").write_text("x\n")
        (self.root / "runs" / "wcm_run8A" / "a.txt").write_text("x\n")
        bad = ["status/OTHER.jsonl", "status/RUN8A_WAITER_STATUS_v6.jsonl", "status/RUN8A_WAITER_STATUS_v6r3.jsonl.bak",
               "runs/wcm_run8B/x.log", "runs/wcm_run8A/a.txt", "runs/wcm_run8A/../wcm_run8B/x.log", "runs/wcm_run8A/./a.log",
               "/etc/passwd", "/proc/self/environ", "../status/RUN8B_WAITER_STATUS_r6.jsonl", "prep_run8B/RUN8B_WAITER_STATUS_x.jsonl",
               "runs/wcm_run8A", "runs/wcm_run8A/.log", "/home/other/Documents/ALife-Platform/status/RUN8A_WAITER_STATUS_v6r3.jsonl"]
        for p in bad:
            r = self.run_sh("tail -n 5 " + p)
            self.assertEqual(r.returncode, 77, p + " | " + r.err)
            self.assertEqual(r.out, "", p)

    def test_board_side_rechecks_arguments(self):
        """The board script is called directly (as a buggy or hostile sender would) with arguments the Mac side would refuse."""
        e = dict(os.environ, BSS_MEMINFO=str(self.mem), BSS_ROOT=str(self.root))
        for args in (["tail", "5", "runs/wcm_run8B/x.log"], ["tail", "99", WL[0]], ["tail", "5", "runs/wcm_run8A/../../etc/x.log"],
                     ["ps", "1", "-"], ["sh", "0", "-"], ["meminfo", "0", "/etc/passwd"]):
            with REMOTE.open("rb") as f:
                r = subprocess.run(["bash", "-s", "--"] + args, stdin=f, env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
            self.assertEqual(r.returncode, 77, (args, r.stderr))
            self.assertEqual(r.stdout, b"")

    def test_symlinks_are_77(self):
        a8 = self.root / "runs" / "wcm_run8A"
        os.symlink(self.root / WL[0], a8 / "link.log")
        os.symlink("/dev/zero", a8 / "zero.log")
        other = self.tmp / "elsewhere"
        other.mkdir()
        (other / "x.log").write_text("secret\n")
        os.symlink(other, a8 / "sd")
        os.symlink(other / "x.log", self.root / "status" / "RUN8B_WAITER_STATUS_link.jsonl")
        for p in ("runs/wcm_run8A/link.log", "runs/wcm_run8A/zero.log", "runs/wcm_run8A/sd/x.log", "status/RUN8B_WAITER_STATUS_link.jsonl"):
            r = self.run_sh("tail -n 5 " + p)
            self.assertEqual(r.returncode, 77, p + r.err)
            self.assertIn("symlink", r.err)
            self.assertEqual(r.out, "")

    def test_fifo_and_directory_are_77_without_hanging(self):
        a8 = self.root / "runs" / "wcm_run8A"
        os.mkfifo(a8 / "f.log")
        (a8 / "d.log").mkdir()
        for p in ("runs/wcm_run8A/f.log", "runs/wcm_run8A/d.log", "runs/wcm_run8A/missing.log"):
            r = self.run_sh("tail -n 5 " + p, timeout=30)
            self.assertEqual(r.returncode, 77, p + r.err)
            self.assertLess(r.elapsed, 10)
            self.assertEqual(r.out, "")

    def test_size_limit_64kib(self):
        p = self.root / "runs" / "wcm_run8A" / "a.log"
        p.write_bytes(b"x" * 65535 + b"\n")
        r = self.run_sh("tail -n 1 runs/wcm_run8A/a.log")
        self.assertEqual(r.returncode, 0, r.err)
        self.assertEqual(len(r.stdout), 65536)
        p.write_bytes(b"x" * 65536 + b"\n")
        r = self.run_sh("tail -n 1 runs/wcm_run8A/a.log")
        self.assertEqual(r.returncode, 77, r.err)
        self.assertIn("larger_than_64KiB", r.err)
        self.assertEqual(r.out, "")

    def test_swap_to_fifo_or_device_during_reads_never_hangs(self):
        """The whitelisted file is swapped with a FIFO and with a symlink to /dev/zero in a loop while it is read 60 times:
        every call ends (no hang), rc is 0 with the real content or 77 / not found, never other output."""
        a8 = self.root / "runs" / "wcm_run8A"
        target = a8 / "r.log"
        good = "".join("r line %d\n" % i for i in range(30))
        reg, fifo, zero = a8 / "reg.tmp", a8 / "fifo.tmp", a8 / "zero.tmp"
        reg.write_text(good)
        os.mkfifo(fifo)
        os.symlink("/dev/zero", zero)
        stop = threading.Event()
        swaps = [0]

        def swapper():
            while not stop.is_set():
                for alt in (fifo, zero):
                    os.rename(reg, target)
                    time.sleep(0.0005)
                    os.rename(target, reg)
                    os.rename(alt, target)
                    time.sleep(0.0005)
                    os.rename(target, alt)
                    swaps[0] += 1
        th = threading.Thread(target=swapper, daemon=True)
        th.start()
        rcs = {}
        try:
            for i in range(60):
                r = self.run_sh("tail -n 5 runs/wcm_run8A/r.log", timeout=30)
                rcs[r.returncode] = rcs.get(r.returncode, 0) + 1
                self.assertLess(r.elapsed, 15)
                self.assertIn(r.returncode, (0, 77), r.err)
                if r.returncode == 0:
                    self.assertEqual(r.out, "".join("r line %d\n" % i for i in range(25, 30)))
                else:
                    self.assertEqual(r.out, "")
        finally:
            stop.set()
            th.join(5)
        print("\n[runlite swap] 60 calls rc=%s swaps=%d" % (rcs, swaps[0]))


class TestRunliteRateLimit(RunliteCase):
    def test_one_call_per_10_minutes(self):
        st = self.tmp / "shared_state.txt"
        r = self.run_sh("cat /proc/meminfo", state=st)
        self.assertEqual(r.returncode, 0, r.err)
        for c in ("cat /proc/meminfo", "ps", "tail -n 5 " + WL[0]):
            r = self.run_sh(c, state=st)
            self.assertEqual(r.returncode, 75, r.err)
            self.assertIn("BSS_RATE_LIMITED", r.err)
            self.assertEqual(r.out, "")
            self.assertEqual(self.last_log()["result"], "refused_rate_limited")
        self.assertEqual(len(st.read_text().splitlines()), 1)
        st2 = self.tmp / "s599.txt"
        st2.write_text("%.3f old test\n" % (time.time() - 599))
        r = self.run_sh("ps", state=st2)
        self.assertEqual(r.returncode, 75, r.err)
        st3 = self.tmp / "s601.txt"
        st3.write_text("%.3f old test\n" % (time.time() - 601))
        r = self.run_sh("ps", state=st3)
        self.assertEqual(r.returncode, 0, r.err)
        self.assertEqual(len(st3.read_text().splitlines()), 2, "the state file is appended to, never rewritten")

    def test_parallel_callers_get_one_slot(self):
        st = self.tmp / "par_state.txt"
        out = []

        def one():
            out.append(self.run_sh("cat /proc/meminfo", state=st).returncode)
        ths = [threading.Thread(target=one) for _ in range(6)]
        for t in ths:
            t.start()
        for t in ths:
            t.join(60)
        self.assertEqual(sorted(out), [0, 75, 75, 75, 75, 75])


class TestRunliteFilesAreNew(unittest.TestCase):
    def test_v1_untouched_and_runlite_uses_no_older_files(self):
        v1 = HERE / "board_ssh_safe_v1.sh"
        if v1.exists():
            self.assertNotIn("runlite", v1.read_text(errors="replace"))
        for f in (SH, REMOTE):
            s = f.read_text()
            for old in ("_v1.", "_v2.", "_v3.", "_v4.", "_v5.", "_v6."):
                self.assertNotIn("board_ssh_safe" + old, s)


if __name__ == "__main__":
    unittest.main()
