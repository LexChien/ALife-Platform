"""Tests for board_ssh_safe_v1 (Mac side, with a fake ssh that runs the remote command locally). 簽署 GrokBot ALife (Andreeva) 2026-12-11 23:30 Asia/Taipei.
Run:  python3 -B -m unittest test_board_ssh_safe_v1 -v      (no real board connection is made)
The real ulimit / nice / oom_score_adj behaviour is checked separately on the board (see the replies/ file).
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import board_ssh_safe_v1_policy as P  # noqa: E402

SH = HERE / "board_ssh_safe_v1.sh"


class TestClassify(unittest.TestCase):
    def wl(self, cmd):
        return P.classify(cmd)["whitelisted"]

    def test_allowed(self):
        for c in ["tail -n 3 /tmp/x.log", "head -n 5 f", "ls -la /home", "stat f", "ps -eo pid,rss --sort=-rss | head -n 5",
                  "sha256sum a b", "cat /proc/meminfo", "cat /proc/self/limits | grep Max", "date; uptime",
                  "ls x 2>/dev/null", "pgrep -af waiter | cut -c1-80", "free -m && date", "journalctl --since '-2min' | tail -n 5",
                  "tail -5 f", "tail -n5 f", "echo hi"]:
            self.assertTrue(self.wl(c), c)

    def test_refused(self):
        for c in ["python3 -c 1", "git status", "tail -f f", "tail f", "head f", "rm -rf x", "cat f > g", "ls &", "ls; touch x",
                  "echo $(id)", "echo `id`", "ls | tee f", "bash -c ls", "awk 1 f", "grep x f", "cat", "journalctl",
                  "for i in 1; do ls; done", "ls\nls", "ssh x", "cp a b", "mv a b", "kill 1", "ls (x)"]:
            self.assertFalse(self.wl(c), c)

    def test_denied_tokens(self):
        for c, tok in [("ls runs/x/_csv_chunks", "_csv_chunks"), ("tail -n 2 counts_1.csv", "csv"), ("cat a.xlsx", "xlsx"),
                       ("ls SA_1.part1", "SA_"), ("ls Flux_1", "Flux_"), ("git log", "git"), ("ls pandas", "pandas"),
                       ("python3 x.py", "python"), ("ls counts_9", "counts_")]:
            self.assertIn(tok, P.classify(c)["denied_tokens"], c)
        self.assertEqual(P.classify("ls /var/digits /usr/bin")["denied_tokens"], [])
        self.assertEqual(P.classify("tail -n 3 /tmp/run8A_waiter_v3_20261211.log")["denied_tokens"], [])

    def test_sudo_always_hard_refused(self):
        for c in ["sudo -n true", "sudo ls", "ls; sudo id", "echo hi && sudo -n whoami"]:
            self.assertIsNotNone(P.classify(c)["hard_refuse"], c)
        self.assertIsNone(P.classify("echo pseudo")["hard_refuse"])


class TestWrapper(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.tmp = Path(self.t.name)
        self.log = self.tmp / "calls.jsonl"
        self.mem = self.tmp / "meminfo"
        self.fakebin = self.tmp / "bin"
        self.fakebin.mkdir()
        (self.fakebin / "stat").write_text('#!/bin/bash\n# test shim: stat -c %s -- FILE\nwc -c < "$4" | tr -d " "\n')
        (self.fakebin / "stat").chmod(0o755)
        fake = self.tmp / "fake_ssh.sh"
        fake.write_text('#!/bin/bash\n# fake ssh: run the last argument locally as the remote command\nfor last; do :; done\nexec bash -c "$last"\n')
        fake.chmod(0o755)
        self.fake = fake
        self.set_mem(5000)

    def tearDown(self):
        self.t.cleanup()

    def set_mem(self, mib):
        self.mem.write_text("MemAvailable:   %d kB\nSwapFree:   1048576 kB\n" % (mib * 1024))

    def run_sh(self, cmd, caller="test-caller", extra=(), env=None, active=False):
        e = dict(os.environ)
        e.update(BOARD_SSH_BIN=str(self.fake), BOARD_SSH_LOG=str(self.log), BSS_MEMINFO=str(self.mem),
                 BSS_ROOT=str(self.tmp / "root"), BSS_SKIP_ULIMIT="1", BSS_NO_PGREP="1",
                 PATH=str(self.fakebin) + os.pathsep + e["PATH"])
        if active:
            e["BSS_FAKE_RUN"] = "1"
        e.update(env or {})
        return subprocess.run([str(SH), "--caller", caller] + list(extra) + ["--", cmd], env=e, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)

    def lines(self):
        return [json.loads(x) for x in self.log.read_text().splitlines()] if self.log.exists() else []

    def test_low_memory_refused_and_not_executed(self):
        self.set_mem(3071)
        marker = self.tmp / "ran"
        r = self.run_sh("touch %s" % marker)
        self.assertEqual(r.returncode, 75, r.stderr)
        self.assertFalse(marker.exists())
        self.assertIn("refused, not queued", r.stderr)
        self.assertEqual(self.lines()[-1]["result"], "refused_low_memory")

    def test_enough_memory_runs_idle(self):
        self.set_mem(3072)
        marker = self.tmp / "ran"
        r = self.run_sh("touch %s" % marker)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(marker.exists())
        self.assertEqual(self.lines()[-1]["result"], "ok")

    def test_run_active_whitelist_only(self):
        (self.tmp / "f.log").write_text("a\nb\nc\n")
        ok = self.run_sh("tail -n 2 %s" % (self.tmp / "f.log"), active=True)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(ok.stdout, "b\nc\n")
        marker = self.tmp / "ran"
        bad = self.run_sh("touch %s" % marker, active=True)
        self.assertEqual(bad.returncode, 77)
        self.assertFalse(marker.exists())
        self.assertIn("not_whitelisted", bad.stderr)

    def test_run_active_denies_csv_git_python_xlsx_chunks(self):
        for c in ["tail -n 2 counts_1.csv", "ls runs/x/_csv_chunks", "git status", "python3 -c 1", "cat a.xlsx",
                  "ls SA_1.part00001.csv"]:
            r = self.run_sh(c, active=True)
            self.assertEqual(r.returncode, 77, c + r.stderr)
            self.assertEqual(self.lines()[-1]["result"], "refused_policy", c)

    def test_lock_file_counts_as_active(self):
        root = self.tmp / "root" / "runs"
        root.mkdir(parents=True)
        (root / "HEAVY_JOB.lock").write_text("x")
        r = self.run_sh("touch %s" % (self.tmp / "ran2"))
        self.assertEqual(r.returncode, 77, r.stderr)
        self.assertIn("HEAVY_JOB.lock", r.stderr)

    def test_strict_forces_whitelist_when_idle(self):
        r = self.run_sh("touch %s" % (self.tmp / "ran3"), extra=["--strict"])
        self.assertEqual(r.returncode, 77)

    def test_sudo_refused_even_dry_run_and_never_connects(self):
        for extra in ([], ["--dry-run"]):
            r = self.run_sh("sudo -n true", extra=extra, env={"BOARD_SSH_BIN": "/nonexistent/ssh"})
            self.assertEqual(r.returncode, 76, r.stderr)
        self.assertEqual(self.lines()[-1]["result"], "refused_hard")

    def test_dry_run_does_not_connect(self):
        r = self.run_sh("ls /tmp", extra=["--dry-run"], env={"BOARD_SSH_BIN": "/nonexistent/ssh"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(json.loads(r.stdout)["whitelisted"])

    def test_cat_over_1mib_refused(self):
        big = self.tmp / "big.txt"
        big.write_bytes(b"x" * (1048576 + 1))
        small = self.tmp / "small.txt"
        small.write_text("hello\n")
        self.assertEqual(self.run_sh("cat %s" % small, active=True).stdout, "hello\n")
        r = self.run_sh("cat %s" % big, active=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cat_file_over_1MiB", r.stderr)

    def test_every_call_appends_one_log_line_with_caller(self):
        self.run_sh("echo one", caller="alice")
        self.run_sh("echo two", caller="bob", active=True)
        self.run_sh("git status", caller="carol", active=True)
        self.set_mem(100)
        self.run_sh("echo three", caller="dave")
        ls = self.lines()
        self.assertEqual([l["caller"] for l in ls], ["alice", "bob", "carol", "dave"])
        self.assertEqual([l["result"] for l in ls], ["ok", "ok", "refused_policy", "refused_low_memory"])
        for l in ls:
            for k in ("at", "caller", "command", "result", "rc", "meta"):
                self.assertIn(k, l)
            self.assertTrue(l["at"].endswith("+08:00"))
        self.assertIn("avail_mib=", ls[0]["meta"])

    def test_missing_caller_is_recorded_as_unspecified(self):
        e = dict(os.environ, BOARD_SSH_BIN=str(self.fake), BOARD_SSH_LOG=str(self.log), BSS_MEMINFO=str(self.mem),
                 BSS_ROOT=str(self.tmp / "root"), BSS_NO_PGREP="1", BSS_SKIP_ULIMIT="1")
        e.pop("BOARD_SSH_CALLER", None)
        subprocess.run([str(SH), "--", "echo x"], env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertTrue(self.lines()[-1]["caller"].startswith("unspecified"))

    def test_guard_script_contains_the_required_limits(self):
        g = (HERE / "board_ssh_safe_v1_guard.sh").read_text()
        for needle in ("GATE_MIB=3072", "nice -n 19", "ulimit -v 1572864", "oom_score_adj", "exit 75", "</dev/null"):
            self.assertIn(needle, g)


if __name__ == "__main__":
    unittest.main()
