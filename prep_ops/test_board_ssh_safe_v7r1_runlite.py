#!/usr/bin/env python3
"""Tests for board_ssh_safe_v7r1_runlite.sh (v7r1: fixes of the 2026-12-12 10:15 review of v7 runlite).
簽署 GrokBot ALife (Andreeva)；寫成 2026-12-12 10:21 Asia/Taipei（實際寫檔時間）；依據 GrokBot 李雅英 2026-12-12 10:15 複審 v7r1 要求 1–5。
The board is never contacted: a fake ssh runs the board-side script locally against a private temporary project root.
"""
import hashlib, json, os, random, subprocess, tempfile, threading, time, unittest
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
SH = HERE / "board_ssh_safe_v7r1_runlite.sh"
REMOTE = HERE / "board_ssh_safe_v7r1_runlite_remote.sh"
LINUX = os.uname().sysname == "Linux"
A_STATUS = "third_party/wcm/full/prep_run8/status/RUN8A_WAITER_STATUS_v6r3.jsonl"
B_STATUS = "third_party/wcm/full/prep_run8B/status/RUN8B_WAITER_STATUS_v7.jsonl"
B_STATUS2 = "third_party/wcm/full/prep_run8B/status/RUN8B_WAITER_STATUS.jsonl"
A_STDOUT = "third_party/wcm/full/prep_run8/status/run8A_v6_stdout_20261212_090214.log"
A_LOG = "runs/wcm_run8A/run_8A_c20261207_pi_clamp_20261212_090214_ab12cd34_launch_stdout.log"
WL = [A_STATUS, B_STATUS, B_STATUS2, A_STDOUT, A_LOG]
# v7 files that v7r1 must not change (sha256 as delivered 2026-12-12 09:54 and accepted by 李雅英 10:15)
V7_SHA = {
    "board_ssh_safe_v7.sh": "02a6cc3f7a9e0add89d170832286e07b147dd73b25d783143e4dfabffbce368c",
    "board_ssh_safe_v7_guard.sh": "65a2e173a3fd7847f0348abf8b769979fb838d50a26282d20beaed7d50fccd79",
    "board_ssh_safe_v7_policy.py": "a7e2308cb085c6349cc095facb0022224e65d86bfa4769fc1db43bc2a33f817b",
    "test_board_ssh_safe_v7.py": "aa70543918c3dccac41b6dc6747b63632b6be0f84b1df730674a25e7d4a4bd1d",
    "board_ssh_safe_v7_runlite.sh": "bba9d7cdbb70c20f8632f6898471efb8ec955a5d2e8812332e781934e077aab7",
    "board_ssh_safe_v7_runlite_remote.sh": "df3dfed8e4d74fcd71c6d547b7865390c32c85a05a5edaec2ff5f6dc3f152d31",
    "test_board_ssh_safe_v7_runlite.py": "9bf06aa2092a00fbf7400463307a88f721afebadda25355a6a05439d1a1d9f8f",
}


def content(rel, n=100):
    return "".join("%s line %d\n" % (rel, i) for i in range(n))


class R1Case(unittest.TestCase):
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
            p.write_text(content(rel))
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

    def env(self, state):
        return dict(os.environ, BOARD_SSH_BIN=str(self.fake), BOARD_SSH_LOG=str(self.log), BSS_MEMINFO=str(self.mem),
                    BSS_ROOT=str(self.root), BSS_RUNLITE_STATE=str(state))

    def run_sh(self, cmd, state=None, timeout=60):
        """state=None: a fresh rate-limit file per call, so tests other than the rate-limit tests are not throttled."""
        if state is None:
            self.n += 1
            state = self.tmp / ("state_%d.txt" % self.n)
        t0 = time.time()
        r = subprocess.run([str(SH), "--caller", "v7r1-test", "--", cmd], env=self.env(state), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        r.elapsed = time.time() - t0
        r.out = r.stdout.decode("utf-8", "replace")
        r.err = r.stderr.decode("utf-8", "replace")
        r.state = Path(state)
        return r

    def remote(self, mode, n, rel, script=None, timeout=30):
        """Call the board-side script directly (as a buggy or hostile sender would, or for fast loops)."""
        e = dict(os.environ, BSS_MEMINFO=str(self.mem), BSS_ROOT=str(self.root))
        with open(str(script or REMOTE), "rb") as f:
            return subprocess.run(["bash", "-s", "--", mode, str(n), rel], stdin=f, env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)

    def last_log(self):
        return json.loads(self.log.read_text().splitlines()[-1])


class TestV7r1Whitelist(R1Case):
    def test_real_paths_are_readable(self):
        for rel in WL:
            for n in (1, 5, 50):
                r = self.run_sh("tail -n %d %s" % (n, rel))
                self.assertEqual(r.returncode, 0, rel + r.err)
                self.assertEqual(r.out, content(rel)[:0] + "".join("%s line %d\n" % (rel, i) for i in range(100 - n, 100)))
                meta = self.last_log()["meta"]
                self.assertIn("v=7r1runlite", meta)
                self.assertIn("mem_before_mib=3000", meta)
                self.assertIn("mem_after_mib=3000", meta)
        r = self.run_sh("tail -n 3 " + BOARD_ROOT + "/" + A_STATUS)
        self.assertEqual(r.returncode, 0, r.err)

    def test_old_shorthand_paths_are_refused(self):
        """review point 1: the old 'status/...' and 'prep_run8B/...' shorthands are gone, even if such files exist under ROOT."""
        old = ["status/RUN8A_WAITER_STATUS_v6r3.jsonl", "status/RUN8B_WAITER_STATUS_v7.jsonl", "prep_run8B/status/RUN8B_WAITER_STATUS_v7.jsonl",
               "status/run8A_v6_stdout_20261212_090214.log"]
        for p in old:
            f = self.root / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("old shorthand file\n")
            r = self.run_sh("tail -n 5 " + p)
            self.assertEqual(r.returncode, 77, p + r.err)
            self.assertIn("path_not_whitelisted", r.err)
            self.assertEqual(r.out, "")
            r = self.remote("tail", 5, p)
            self.assertEqual(r.returncode, 77, p)
            self.assertEqual(r.stdout, b"")

    def test_first_level_log_readable_subdirectory_log_refused(self):
        a8 = self.root / "runs" / "wcm_run8A"
        sub = a8 / "run_8A_c20261207_pi_clamp_20261212_090214_ab12cd34"
        sub.mkdir()
        (sub / "engine.log").write_text("engine\n")
        (a8 / "x.log").write_text("first level\n")
        r = self.run_sh("tail -n 5 runs/wcm_run8A/x.log")
        self.assertEqual((r.returncode, r.out), (0, "first level\n"), r.err)
        for p in ("runs/wcm_run8A/" + sub.name + "/engine.log", "runs/wcm_run8A/sub/b.log"):
            r = self.run_sh("tail -n 5 " + p)
            self.assertEqual(r.returncode, 77, p)
            self.assertIn("path_not_whitelisted", r.err)
            self.assertEqual(r.out, "")
            self.assertEqual(self.remote("tail", 5, p).returncode, 77)

    def test_paths_outside_the_whitelist_are_77(self):
        for rel in ("third_party/wcm/full/prep_run8/status/OTHER.jsonl", "third_party/wcm/full/prep_run8/status/RUN8A_WAITER_STATUS_v6.jsonl",
                    "third_party/wcm/full/prep_run8/status/RUN8A_WAITER_STATUS_v6r3.jsonl.bak", "third_party/wcm/full/prep_run8/status/run8A_v6_smoke_stdout_1.log",
                    "third_party/wcm/full/prep_run8/status/run8A_v6_assess_stdout_1.log", "third_party/wcm/full/prep_run8/status/RUN8B_WAITER_STATUS_v7.jsonl",
                    "third_party/wcm/full/prep_run8B/status/RUN8A_WAITER_STATUS_v6r3.jsonl", "third_party/wcm/full/prep_run8B/status/other.jsonl",
                    "third_party/wcm/full/prep_run8/status/run8A_v6_stdout_.log", "runs/wcm_run8B/x.log", "runs/wcm_run8A/a.txt", "runs/wcm_run8A/.log"):
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("x\n")
        bad = ["third_party/wcm/full/prep_run8/status/OTHER.jsonl", "third_party/wcm/full/prep_run8/status/RUN8A_WAITER_STATUS_v6.jsonl",
               "third_party/wcm/full/prep_run8/status/RUN8A_WAITER_STATUS_v6r3.jsonl.bak", "third_party/wcm/full/prep_run8/status/run8A_v6_smoke_stdout_1.log",
               "third_party/wcm/full/prep_run8/status/run8A_v6_assess_stdout_1.log", "third_party/wcm/full/prep_run8/status/RUN8B_WAITER_STATUS_v7.jsonl",
               "third_party/wcm/full/prep_run8B/status/RUN8A_WAITER_STATUS_v6r3.jsonl", "third_party/wcm/full/prep_run8B/status/other.jsonl",
               "third_party/wcm/full/prep_run8/status/run8A_v6_stdout_.log", "runs/wcm_run8B/x.log", "runs/wcm_run8A/a.txt", "runs/wcm_run8A/.log",
               "runs/wcm_run8A/../wcm_run8B/x.log", "runs/wcm_run8A/./a.log", "/etc/passwd", "/proc/self/environ", "../" + A_STATUS,
               "third_party/wcm/full/prep_run8B/status/RUN8B_WAITER_STATUS*.jsonl", "third_party/wcm/full/prep_run8B/status/RUN8B_WAITER_STATUS?.jsonl",
               "third_party/wcm/full/prep_run8/status/run8A_v6_stdout_*.log", "runs/wcm_run8A/*.log", "runs/wcm_run8A", "third_party/wcm/full/prep_run8/status",
               "/home/other/Documents/ALife-Platform/" + A_STATUS]
        for p in bad:
            r = self.run_sh("tail -n 5 " + p)
            self.assertEqual(r.returncode, 77, p + " | " + r.err)
            self.assertEqual(r.out, "", p)

    def test_stdout_log_charset_match_not_glob(self):
        """the RUN8B and run8A_v6_stdout names are matched by character class, so odd-but-legal names are fine and glob characters are not."""
        for rel in ("third_party/wcm/full/prep_run8B/status/RUN8B_WAITER_STATUS_v7.r1-b.jsonl", "third_party/wcm/full/prep_run8/status/run8A_v6_stdout_x.y-z_1.log"):
            p = self.root / rel
            p.write_text("ok\n")
            r = self.run_sh("tail -n 1 " + rel)
            self.assertEqual((r.returncode, r.out), (0, "ok\n"), rel + r.err)


class TestV7r1Commands(R1Case):
    def test_meminfo_and_ps(self):
        r = self.run_sh("cat /proc/meminfo")
        self.assertEqual((r.returncode, r.out), (0, self.mem.read_text()), r.err)
        r = self.run_sh("ps")
        self.assertEqual(r.returncode, 0, r.err)
        self.assertIn("PID", r.out.splitlines()[0].upper())
        self.assertLessEqual(max(len(x) for x in r.out.splitlines()), 300)

    def test_commands_outside_the_three_forms_are_77(self):
        cmds = ["free -m", "cat /etc/passwd", "cat /proc/meminfo; ls", "cat /proc/meminfo | sh", "ps aux", "ps -ef", "tail -f " + A_LOG, "tail -n 5 " + A_LOG + " " + A_STATUS,
                "tail -5 " + A_LOG, "tail -n 51 " + A_LOG, "tail -n 0 " + A_LOG, "tail -n -1 " + A_LOG, "grep x " + A_LOG, "head -n 5 " + A_LOG, "cat " + A_LOG,
                "ls status", "uptime", "echo $(id)", "python3 -c 1", "bash -c ps", "tail -n 5 '" + A_LOG + "'"]
        for c in cmds:
            r = self.run_sh(c)
            self.assertEqual(r.returncode, 77, c + " | " + r.err)
            self.assertEqual(r.out, "", c)
            self.assertFalse(r.state.exists(), "a refused command must not use the 10-minute slot: " + c)

    def test_board_side_rechecks_arguments(self):
        for args in (("tail", 5, "runs/wcm_run8B/x.log"), ("tail", 99, A_STATUS), ("tail", 5, "runs/wcm_run8A/../../etc/x.log"), ("tail", 5, "status/RUN8A_WAITER_STATUS_v6r3.jsonl"),
                     ("tail", 5, "runs/wcm_run8A/sub/b.log"), ("ps", 1, "-"), ("sh", 0, "-"), ("meminfo", 0, "/etc/passwd")):
            r = self.remote(*args)
            self.assertEqual(r.returncode, 77, (args, r.stderr))
            self.assertEqual(r.stdout, b"")

    def test_memory_threshold_2559_refused_2560_passes(self):
        self.set_mem(2559)
        for c in ("cat /proc/meminfo", "ps", "tail -n 5 " + A_STATUS):
            r = self.run_sh(c)
            self.assertEqual(r.returncode, 75, c + r.err)
            self.assertEqual(r.out, "")
            self.assertIn("low_memory", r.err)
            self.assertIn("mem_before_mib=2559", self.last_log()["meta"])
        self.set_mem(2560)
        for c in ("cat /proc/meminfo", "ps", "tail -n 5 " + A_STATUS):
            r = self.run_sh(c)
            self.assertEqual(r.returncode, 0, c + r.err)
            self.assertIn("mem_before_mib=2560", self.last_log()["meta"])

    def test_only_while_heavy_lock_exists(self):
        (self.root / "runs" / "HEAVY_JOB.lock").rename(self.root / "runs" / "HEAVY_JOB.lock.parked")
        r = self.run_sh("cat /proc/meminfo")
        self.assertEqual(r.returncode, 77)
        self.assertIn("HEAVY_JOB.lock", r.err)


class TestV7r1BoundedRead(R1Case):
    """review point 3: no file-size gate; the last 64 KiB are read from the opened descriptor and at most N lines are printed."""

    def test_file_over_64kib_gives_last_n_lines(self):
        p = self.root / A_STATUS
        p.write_bytes(b"".join(b'{"i":%d}\n' % i for i in range(200000)))
        self.assertGreater(p.stat().st_size, 1000000)
        for n in (1, 3, 50):
            r = self.run_sh("tail -n %d %s" % (n, A_STATUS))
            self.assertEqual(r.returncode, 0, r.err)
            self.assertEqual(r.out, "".join('{"i":%d}\n' % i for i in range(200000 - n, 200000)))
            self.assertLessEqual(len(r.stdout), 65536)
        q = self.root / A_LOG
        q.write_bytes(b"x" * 65535 + b"\n" + b"last line\n")
        r = self.run_sh("tail -n 1 " + A_LOG)
        self.assertEqual((r.returncode, r.out), (0, "last line\n"), r.err)

    def test_output_never_exceeds_64kib(self):
        p = self.root / A_LOG
        p.write_bytes(b"".join(b"L%03d " % i + b"y" * 4000 + b"\n" for i in range(80)))
        r = self.run_sh("tail -n 50 " + A_LOG)
        self.assertEqual(r.returncode, 0, r.err)
        self.assertLessEqual(len(r.stdout), 65536)
        self.assertTrue(r.out.rstrip("\n").splitlines()[-1].startswith("L079 "))
        p.write_bytes(b"z" * 300000)  # one huge line, no newline
        r = self.run_sh("tail -n 50 " + A_LOG)
        self.assertEqual(r.returncode, 0, r.err)
        self.assertEqual(len(r.stdout), 65536)

    def test_fifo_directory_missing_are_77_without_hanging(self):
        a8 = self.root / "runs" / "wcm_run8A"
        os.mkfifo(a8 / "f.log")
        (a8 / "d.log").mkdir()
        for p in ("runs/wcm_run8A/f.log", "runs/wcm_run8A/d.log", "runs/wcm_run8A/missing.log"):
            r = self.run_sh("tail -n 5 " + p, timeout=30)
            self.assertEqual(r.returncode, 77, p + r.err)
            self.assertLess(r.elapsed, 10)
            self.assertEqual(r.out, "")

    def test_symlinks_are_77(self):
        a8 = self.root / "runs" / "wcm_run8A"
        os.symlink(self.root / A_STATUS, a8 / "link.log")
        os.symlink("/dev/zero", a8 / "zero.log")
        other = self.tmp / "elsewhere"
        other.mkdir()
        (other / "RUN8B_WAITER_STATUS_x.jsonl").write_text("secret\n")
        d = self.root / "third_party" / "wcm" / "full" / "prep_run8B"
        os.rename(d / "status", d / "status_real")
        os.symlink(other, d / "status")
        for p in ("runs/wcm_run8A/link.log", "runs/wcm_run8A/zero.log", "third_party/wcm/full/prep_run8B/status/RUN8B_WAITER_STATUS_x.jsonl"):
            r = self.run_sh("tail -n 5 " + p)
            self.assertEqual(r.returncode, 77, p + r.err)
            self.assertIn("symlink", r.err)
            self.assertEqual(r.out, "")


class SwapBase(R1Case):
    """Swapper thread: the whitelisted path is replaced, atomically and at full speed, by a symlink to another file (and back)."""

    def start_swapper(self, target, other, regular_text):
        self.stop = threading.Event()
        self.swaps = [0]
        tmp_l, tmp_r = str(target) + ".l", str(target) + ".r"

        def run():
            while not self.stop.is_set():
                try:
                    os.symlink(str(other), tmp_l)
                    os.replace(tmp_l, str(target))
                    time.sleep(random.random() * 0.003)   # symlink state: 0-3 ms
                    with open(tmp_r, "w") as f:
                        f.write(regular_text)
                    os.replace(tmp_r, str(target))
                except OSError:
                    pass
                self.swaps[0] += 1
                time.sleep(random.random() * 0.012)   # regular-file state: 0-12 ms (a bash call needs a few ms, so some calls succeed and some race)
        self.th = threading.Thread(target=run, daemon=True)
        self.th.start()

    def stop_swapper(self):
        self.stop.set()
        self.th.join(10)

    def hammer(self, rel, marker, calls, script=None, max_s=900):
        rcs, leaks, good = {}, 0, 0
        t0 = time.time()
        i = 0
        while i < calls and time.time() - t0 < max_s:
            r = self.remote("tail", 5, rel, script=script)
            rcs[r.returncode] = rcs.get(r.returncode, 0) + 1
            out = r.stdout.decode("utf-8", "replace")
            if marker in out:
                leaks += 1
            if r.returncode == 0 and "REAL" in out:
                good += 1
            i += 1
        return i, rcs, leaks, good


class TestV7r1SymlinkSwapRace(SwapBase):
    """review point 2: after the open, the descriptor's real path must equal the expected path. Leaks must be 0 over thousands of calls."""
    CALLS = int(os.environ.get("BSS_R1_SWAP_CALLS", "4000"))

    def _scenario(self, rel, other_path, other_text, label):
        target = self.root / rel
        target.write_text("REAL line\n")
        other_path.parent.mkdir(parents=True, exist_ok=True)
        other_path.write_text(other_text)
        self.start_swapper(target, other_path, "REAL line\n")
        try:
            calls, rcs, leaks, good = self.hammer(rel, "OTHER-FILE-CONTENT", self.CALLS)
        finally:
            self.stop_swapper()
        print("\n[v7r1 swap %s] calls=%d rc=%s leaks=%d good_reads=%d swaps=%d" % (label, calls, rcs, leaks, good, self.swaps[0]))
        self.assertGreaterEqual(calls, self.CALLS)
        self.assertEqual(leaks, 0)
        self.assertTrue(set(rcs) <= {0, 77}, rcs)
        self.assertGreater(good, 0, "no successful read at all: the test would prove nothing")
        self.assertGreater(self.swaps[0], 100)

    def test_swap_to_small_file_outside_root(self):
        self._scenario(A_STATUS, self.tmp / "secret.txt", "OTHER-FILE-CONTENT\n", "outside-root")

    def test_swap_to_another_whitelisted_file(self):
        self._scenario(B_STATUS, self.root / A_LOG, "OTHER-FILE-CONTENT\n", "other-whitelisted")

    def test_swap_to_fifo_and_dev_zero_never_hangs(self):
        a8 = self.root / "runs" / "wcm_run8A"
        target = a8 / "r.log"
        reg, fifo, zero = a8 / "reg.tmp", a8 / "fifo.tmp", a8 / "zero.tmp"
        reg.write_text("REAL line\n")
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
                t0 = time.time()
                r = self.remote("tail", 5, "runs/wcm_run8A/r.log", timeout=30)
                rcs[r.returncode] = rcs.get(r.returncode, 0) + 1
                self.assertLess(time.time() - t0, 15)
                self.assertIn(r.returncode, (0, 77))
                self.assertIn(r.stdout, (b"", b"REAL line\n"))
        finally:
            stop.set()
            th.join(5)
        print("\n[v7r1 fifo/zero swap] 60 calls rc=%s swaps=%d" % (rcs, swaps[0]))

    def test_control_without_the_descriptor_check_does_leak(self):
        """Sensitivity check of the test itself: the same race against a copy of the board script whose FDCHECK line is removed."""
        lines = REMOTE.read_text().splitlines(True)
        ctl = self.tmp / "remote_without_fdcheck.sh"
        kept = [l for l in lines if "# FDCHECK" not in l]
        self.assertEqual(len(kept), len(lines) - 1)
        ctl.write_text("".join(kept))
        rel = A_STATUS
        target = self.root / rel
        target.write_text("REAL line\n")
        other = self.tmp / "secret.txt"
        other.write_text("OTHER-FILE-CONTENT\n")
        self.start_swapper(target, other, "REAL line\n")
        try:
            calls, rcs, leaks, good = self.hammer(rel, "OTHER-FILE-CONTENT", 6000, script=ctl, max_s=240)
        finally:
            self.stop_swapper()
        print("\n[v7r1 swap CONTROL (check removed)] calls=%d rc=%s leaks=%d swaps=%d" % (calls, rcs, leaks, self.swaps[0]))
        if LINUX:
            self.assertGreater(leaks, 0, "the race test cannot see a missing check: it is not a valid test")


class TestV7r1RateLimit(R1Case):
    def test_rate_limit_is_73_not_75(self):
        st = self.tmp / "shared_state.txt"
        r = self.run_sh("cat /proc/meminfo", state=st)
        self.assertEqual(r.returncode, 0, r.err)
        for c in ("cat /proc/meminfo", "ps", "tail -n 5 " + A_STATUS):
            r = self.run_sh(c, state=st)
            self.assertEqual(r.returncode, 73, r.err)
            self.assertIn("BSS_RATE_LIMITED", r.err)
            self.assertEqual(r.out, "")
            self.assertEqual(self.last_log()["result"], "refused_rate_limited")
            self.assertEqual(self.last_log()["rc"], 73)
        self.assertEqual(len(st.read_text().splitlines()), 1)

    def test_73_and_75_are_told_apart(self):
        st = self.tmp / "s.txt"
        self.set_mem(2000)
        r_low = self.run_sh("ps", state=st)
        self.assertEqual(r_low.returncode, 75)
        self.assertIn("low_memory", r_low.err)
        self.assertNotIn("BSS_RATE_LIMITED", r_low.err)
        self.assertEqual(self.last_log()["result"], "refused_low_memory")
        r_rate = self.run_sh("ps", state=st)   # the slot was used by the call above (it reached the board)
        self.assertEqual(r_rate.returncode, 73)
        self.assertIn("BSS_RATE_LIMITED", r_rate.err)
        self.assertNotIn("low_memory", r_rate.err)
        self.assertEqual(self.last_log()["result"], "refused_rate_limited")
        self.assertNotIn(r_rate.returncode, (75, 79))

    def test_599_blocked_601_allowed(self):
        st2 = self.tmp / "s599.txt"
        st2.write_text("%.3f old test\n" % (time.time() - 599))
        r = self.run_sh("ps", state=st2)
        self.assertEqual(r.returncode, 73, r.err)
        st3 = self.tmp / "s601.txt"
        st3.write_text("%.3f old test\n" % (time.time() - 601))
        r = self.run_sh("ps", state=st3)
        self.assertEqual(r.returncode, 0, r.err)
        self.assertEqual(len(st3.read_text().splitlines()), 2, "the state file is appended to, never rewritten")

    def test_unusable_state_is_73(self):
        r = self.run_sh("ps", state=self.tmp / "no_such_dir" / "state.txt")
        self.assertEqual(r.returncode, 73, r.err)
        self.assertIn("rate_limit_state_unusable", r.err)
        self.assertEqual(r.out, "")
        self.assertEqual(self.last_log()["result"], "refused_rate_state")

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
        self.assertEqual(sorted(out), [0, 73, 73, 73, 73, 73])


class TestV7r1FilesAreNew(unittest.TestCase):
    def test_v7_files_unchanged_and_v7r1_uses_no_older_runlite(self):
        for name, sha in V7_SHA.items():
            p = HERE / name
            if p.exists():
                self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), sha, name)
        for f in (SH, REMOTE):
            s = f.read_text()
            self.assertNotIn("board_ssh_safe_v7_runlite.sh", s)
            self.assertNotIn("board_ssh_safe_v7_runlite_remote", s)
            for old in ("_v1.", "_v2.", "_v3.", "_v4.", "_v5.", "_v6."):
                self.assertNotIn("board_ssh_safe" + old, s)
        self.assertNotIn("status/RUN8A_WAITER_STATUS_v6r3.jsonl|", SH.read_text().replace("third_party/wcm/full/prep_run8/status/RUN8A_WAITER_STATUS_v6r3.jsonl|", ""))


if __name__ == "__main__":
    unittest.main()
