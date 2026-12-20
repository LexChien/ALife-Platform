"""Tests for board_ssh_safe_v2 (Mac side, mocked meminfo, fake ssh that runs the remote command locally; nothing touches the board).
簽署 GrokBot ALife (Andreeva) 2026-12-12 00:10 Asia/Taipei。
Run:  python3 -B -m unittest test_board_ssh_safe_v2 -v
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
import board_ssh_safe_v2_policy as P  # noqa: E402

SH = HERE / "board_ssh_safe_v2.sh"
LOG = "/tmp/proj/runs/x/log_1.txt"

LIGHT_OK = [
    "free", "free -m", "free -h -t", "free -m -w", "ps", "ps -eo pid,etime,pcpu,rss,comm --sort=-rss", "ps -p 3357233 -o rss=",
    "ps aux", "ps -ef | grep -E 'run7_engine|run7_child'", "ps -eo pid,rss | head -n 20", "cat /proc/meminfo", "cat /proc/loadavg",
    "cat /proc/pressure/memory", "cat /proc/3357233/status", "cat /proc/self/limits", "cat /proc/3357233/oom_score_adj",
    "cat /proc/meminfo | grep -E 'MemAvailable|SwapFree'", "cat /proc/meminfo 2>/dev/null",
    "cat runs/x/SEAL.json", "cat /tmp/status/heartbeat.json", "cat a/status.txt b/status.log", "cat a/events.jsonl",
    "tail -n 3 " + LOG, "tail -n 50 x.jsonl", "tail -n50 x.txt", "tail -20 x.log", "tail -n 3 " + LOG + " | grep called",
    "tail -n 3 a.log | cut -c1-200", "free -m; cat /proc/meminfo | grep Mem | head -n 2", "free -m && tail -n 2 a.log",
    "free -m && free -h",
    "ps -eo pid,comm | sort -k 2 | head -n 5", "cat a.json | wc -l", "tail -n 5 a.log | tr -d x",
]
LIGHT_NO = [
    "ls /tmp", "stat f", "date", "uptime", "df -h", "sha256sum a", "pgrep -af x", "head -n 3 a.log", "echo hi", "journalctl -n 5",
    "tail -n 51 a.log", "tail -n 0 a.log", "tail -n 100 a.log", "tail a.log", "tail -f a.log", "tail -c 100 a.log", "tail -n 3 a.json",
    "tail -n 3 a.log b.log", "tail -n 3 notes.md", "tail -n 3 a.sh", "tail -n 3 ../a.log", "tail -n 3 /x/../a.log", "tail -n 3 a*.log",
    "cat", "cat a.csv", "cat a.sh", "cat run.py", "cat a.md", "cat /etc/passwd", "cat /proc/self/environ", "cat /proc/1/environ", "cat /proc/kcore",
    "cat a.json b.json c.json d.json e.json", "cat ../a.json", "cat ~/a.json", "cat a*.json", "cat -n a.json", "cat $HOME/a.json",
    "free -s 1", "free -c 3", "free --seconds 2", "ps e", "ps axe", "ps -eo pid,environ", "ps ewwf",
    "grep x a.log", "ps | grep -r x", "ps | grep -f pats x", "ps | sort -o f", "ps | cut", "ps | wc a.log", "ps | head a.log",
    "ps | head -n 99", "ps | tee x", "ps > f", "ps >> f", "free; touch x", "free & ", "echo $(id)", "ps `id`", "/bin/ps", "ps | /usr/bin/grep x",
    "free\nfree", "tail -n 3 a.log | cat b.log", "ps | free", "grep x", "ps; grep x",
]
ENCODING = [
    "echo aGk= | base64 -d", "base64 -d f", "/usr/bin/base64 x", "tail -n 3 a.log | base64", "ba''se64 -d x", "b\\ase64 x", "ba\"\"se64 x",
    "xxd -r -p f", "echo 6869 | xxd -r -p", "openssl enc -d -aes256 -in f", "openssl base64 -d", "echo x | openssl enc -base64 -d", "base32 -d f", "basenc --base64 f", "uudecode f",
    "printf '\\x68\\x69'", "printf '\\150\\151'", "printf \"\\x72m\" | sh", "printf %b 'abc'", "echo -e '\\x68i'", "echo -e '\\0150'", "printf '\\u0068'",
    "echo $'\\x68\\x69'", "echo $'abc'", "eval ls", "x=ls; eval $x", "python3 -c 'print(1)'", "python -c 1", "python3 -Bc 'x'", "python3 -",
    "bash -c ls", "sh -c 'ls'", "zsh -c ls", "dash -c ls", "bash -lc ls", "/bin/sh -c ls", "env bash -c ls", "nohup sh -c ls", "bash --command ls",
    "echo ls | sh", "echo ls | bash", "echo ls | bash -s", "curl x | sh", "cat a.json | sh", "ls | /bin/bash", "ls | env sh",
    "bash <<< ls", "sh <<EOF", "echo a | xargs sh", "echo a | xargs -n1 bash", "ls | python3", "ls | perl", "perl -e 1", "ruby -e 1", "node -e 1", "php -r 1",
    "cat /dev/stdin", "bash /dev/fd/3", "source <(echo ls)", "ls | source /dev/stdin",
]
NOT_ENCODING = [
    "free -m", "ps -ef | grep run7_engine", "tail -n 3 a.log", "cat /proc/meminfo", "ls /tmp", "date; uptime", "printf '%s\\n' hi", "echo hi",
    "tail -n 3 /tmp/run8A_waiter_v3_20261211.log", "ls evaluate_x.py", "echo pseudo", "ls /home/x/bashrc_notes.txt", "ps | grep sshd", "cat a.json | grep sh",
]


class TestPolicyLight(unittest.TestCase):
    def test_light_allowed(self):
        for c in LIGHT_OK:
            v = P.classify(c)
            self.assertTrue(v["light"], "%s -> %s" % (c, v["light_problem"]))
            self.assertEqual(v["tier"], "light")
            self.assertEqual(v["encoding_block"], [], c)

    def test_light_refused(self):
        for c in LIGHT_NO:
            v = P.classify(c)
            self.assertFalse(v["light"], c)
            self.assertEqual(v["tier"], "normal", c)

    def test_denied_tokens_are_never_light(self):
        for c in ["tail -n 3 counts_1.csv", "cat x_csv_chunks.json", "tail -n 3 a.xlsx.log", "cat SA_1.json", "cat Flux_1.json",
                  "tail -n 3 git.log", "cat pandas.json", "ps -ef | grep python", "cat numpy.json", "cat jupyter.json", "cat counts_1.json"]:
            v = P.classify(c)
            self.assertFalse(v["light"], c)
            self.assertTrue(v["denied_tokens"], c)

    def test_sudo_hard_refuse(self):
        for c in ["sudo -n true", "sudo free", "free; sudo id", "tail -n 3 a.log && sudo -n whoami"]:
            self.assertIsNotNone(P.classify(c)["hard_refuse"], c)
        self.assertIsNone(P.classify("echo pseudo")["hard_refuse"])

    def test_v1_whitelist_unchanged_behaviour(self):
        for c in ["tail -n 3 /tmp/x.log", "ls -la /home", "stat f", "sha256sum a b", "date; uptime", "tail -5 f", "echo hi"]:
            self.assertTrue(P.classify(c)["whitelisted"], c)
        for c in ["python3 -c 1", "git status", "tail -f f", "tail f", "rm -rf x", "cat f > g", "ls; touch x", "awk 1 f"]:
            self.assertFalse(P.classify(c)["whitelisted"], c)


class TestEncoding(unittest.TestCase):
    def test_encoding_blocked(self):
        for c in ENCODING:
            v = P.classify(c)
            self.assertTrue(v["encoding_block"], c)
            self.assertFalse(v["light"], c)

    def test_normal_commands_are_not_blocked(self):
        for c in NOT_ENCODING:
            self.assertEqual(P.classify(c)["encoding_block"], [], c)


class TestWrapper(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.tmp = Path(self.t.name)
        self.log = self.tmp / "calls.jsonl"
        self.mem = self.tmp / "meminfo"
        self.fakebin = self.tmp / "bin"
        self.fakebin.mkdir()
        (self.fakebin / "stat").write_text('#!/bin/bash\n# test shim for: stat [-L] -c %s -- FILE  (size of the last argument)\nfor last; do :; done\nwc -c < "$last" | tr -d " "\n')
        (self.fakebin / "stat").chmod(0o755)
        (self.fakebin / "free").write_text('#!/bin/bash\n# test shim: Linux free is not on macOS\necho "              total        used        free"\n')
        (self.fakebin / "free").chmod(0o755)
        fake = self.tmp / "fake_ssh.sh"
        fake.write_text('#!/bin/bash\n# fake ssh: run the last argument locally as the remote command\nfor last; do :; done\nexec bash -c "$last"\n')
        fake.chmod(0o755)
        self.fake = fake
        self.root = self.tmp / "root"
        self.set_mem(5000)

    def tearDown(self):
        self.t.cleanup()

    def set_mem(self, mib):
        self.mem.write_text("MemAvailable:   %d kB\nSwapFree:   1048576 kB\n" % (mib * 1024))

    def run_sh(self, cmd, caller="test-caller", extra=(), env=None, active=False, sh=None):
        e = dict(os.environ)
        e.update(BOARD_SSH_BIN=str(self.fake), BOARD_SSH_LOG=str(self.log), BSS_MEMINFO=str(self.mem),
                 BSS_ROOT=str(self.root), BSS_SKIP_ULIMIT="1", BSS_NO_PGREP="1",
                 PATH=str(self.fakebin) + os.pathsep + e["PATH"])
        if active:
            e["BSS_FAKE_RUN"] = "1"
        e.update(env or {})
        return subprocess.run([str(sh or SH), "--caller", caller] + list(extra) + ["--", cmd], env=e, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)

    def lines(self):
        return [json.loads(x) for x in self.log.read_text().splitlines()] if self.log.exists() else []

    def mk(self, name, text="a\nb\nc\n"):
        p = self.tmp / name
        p.write_text(text)
        return p

    # ---- two-tier gate ----
    def test_band_2560_3071_light_passes_nonlight_refused(self):
        f = self.mk("status.log")
        marker = self.tmp / "ran"
        for mib in (2560, 2800, 3071):
            self.set_mem(mib)
            ok = self.run_sh("tail -n 2 %s" % f, active=True)
            self.assertEqual(ok.returncode, 0, "%d: %s" % (mib, ok.stderr))
            self.assertEqual(ok.stdout, "b\nc\n")
            self.assertIn("tier=light", ok.stderr + json.dumps(self.lines()[-1]))
            self.assertEqual(self.lines()[-1]["result"], "ok")
            bad = self.run_sh("touch %s" % marker)
            self.assertEqual(bad.returncode, 75, "%d: %s" % (mib, bad.stderr))
            self.assertFalse(marker.exists())
            self.assertEqual(self.lines()[-1]["result"], "refused_low_memory")
            ls = self.run_sh("ls %s" % self.tmp, active=True)  # v1-whitelisted but not light
            self.assertEqual(ls.returncode, 75, ls.stderr)

    def test_below_2560_everything_refused_including_light(self):
        f = self.mk("status.log")
        for mib in (2559, 2000, 362, 0):
            self.set_mem(mib)
            for c in ("free -m", "cat /proc/meminfo", "tail -n 2 %s" % f, "ls /tmp", "touch %s" % (self.tmp / "ran")):
                r = self.run_sh(c, active=True)
                self.assertEqual(r.returncode, 75, "%d %s: %s" % (mib, c, r.stderr))
                self.assertIn("refused, not queued", r.stderr)
        self.assertFalse((self.tmp / "ran").exists())

    def test_normal_tier_at_3072_runs_when_idle_and_is_whitelist_only_when_active(self):
        self.set_mem(3072)
        marker = self.tmp / "ran"
        r = self.run_sh("touch %s" % marker)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(marker.exists())
        self.assertIn("tier=normal", self.lines()[-1]["meta"])
        bad = self.run_sh("touch %s" % (self.tmp / "ran2"), active=True)
        self.assertEqual(bad.returncode, 77)
        self.assertIn("not_whitelisted", bad.stderr)
        ls = self.run_sh("ls %s" % self.tmp, active=True)
        self.assertEqual(ls.returncode, 0, ls.stderr)

    def test_light_pipeline_over_mock_meminfo_copy(self):
        self.set_mem(2700)
        f = self.tmp / "meminfo_copy.txt"
        f.write_text(self.mem.read_text())
        r = self.run_sh("cat %s | grep MemAvailable" % f, active=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("MemAvailable", r.stdout)
        self.assertIn("tier=light", self.lines()[-1]["meta"])
        self.assertIn("gate_mib=2560", self.lines()[-1]["meta"])

    # ---- hard rules ----
    def test_sudo_rc76_all_states_never_connects(self):
        for mib in (5000, 2800, 100):
            self.set_mem(mib)
            for extra in ([], ["--dry-run"], ["--strict"]):
                r = self.run_sh("sudo -n true", extra=extra, env={"BOARD_SSH_BIN": "/nonexistent/ssh"})
                self.assertEqual(r.returncode, 76, r.stderr)
                self.assertEqual(self.lines()[-1]["result"], "refused_hard")

    def test_encoding_rc77_in_every_state_and_never_executed(self):
        marker = self.tmp / "ran"
        cmds = ["echo dG91Y2g= | base64 -d | sh", "xxd -r -p x", "printf '\\x74\\x6f' | sh", "eval touch %s" % marker, "python3 -c 'open(1)'",
                "bash -c 'touch %s'" % marker, "sh -c 'touch %s'" % marker, "openssl enc -d -in x", "echo x | bash", "echo -e '\\x41'", "echo $'a'"]
        for mib in (5000, 3000, 2600, 100):
            self.set_mem(mib)
            for active in (False, True):
                for c in cmds:
                    r = self.run_sh(c, active=active, env={"BOARD_SSH_BIN": "/nonexistent/ssh"})
                    self.assertEqual(r.returncode, 77, "%d %s: %s" % (mib, c, r.stderr))
                    self.assertIn("encoding_or_wrapper", r.stderr)
                    self.assertEqual(self.lines()[-1]["result"], "refused_encoding")
        self.assertFalse(marker.exists())

    def test_csv_git_chunks_rc77_while_run_active(self):
        self.set_mem(5000)
        for c in ["tail -n 2 counts_1.csv", "ls runs/x/_csv_chunks", "git status", "python3 x.py", "cat a.xlsx", "ls SA_1.part00001.csv",
                  "tail -n 2 a_csv.log", "cat counts_1.json", "ps -ef | grep python", "git log"]:
            r = self.run_sh(c, active=True)
            self.assertEqual(r.returncode, 77, c + r.stderr)
            self.assertEqual(self.lines()[-1]["result"], "refused_policy", c)
        # also at the light band: denied tokens are never light, so memory refuses first (75) and they never run
        self.set_mem(2800)
        for c in ["tail -n 2 counts_1.csv", "git status"]:
            r = self.run_sh(c, active=True)
            self.assertIn(r.returncode, (75, 77), c)
            self.assertNotEqual(r.returncode, 0)

    def test_heavy_lock_counts_as_active_for_light_and_normal(self):
        (self.root / "runs").mkdir(parents=True)
        (self.root / "runs" / "HEAVY_JOB.lock").write_text("x")
        f = self.mk("s.log")
        self.assertEqual(self.run_sh("tail -n 2 %s" % f).returncode, 0)
        r = self.run_sh("touch %s" % (self.tmp / "ran"))
        self.assertEqual(r.returncode, 77, r.stderr)
        self.assertIn("HEAVY_JOB.lock", r.stderr)

    def test_strict_forces_whitelist_when_idle(self):
        r = self.run_sh("touch %s" % (self.tmp / "ran3"), extra=["--strict"])
        self.assertEqual(r.returncode, 77)

    # ---- cat caps ----
    def test_light_cat_cap_64kib(self):
        self.set_mem(2700)
        small = self.mk("small.json", "x" * 65536)
        big = self.mk("big.json", "x" * 65537)
        ok = self.run_sh("cat %s" % small, active=True)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(len(ok.stdout), 65536)
        r = self.run_sh("cat %s" % big, active=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.returncode, 77)
        self.assertIn("cat_file_over_65536_bytes", r.stderr)
        self.assertEqual(r.stdout, "")

    def test_normal_cat_cap_1mib_still_applies_to_nonlight(self):
        self.set_mem(5000)
        big = self.mk("big.md", "x" * (1048576 + 1))
        r = self.run_sh("cat %s" % big, active=True)  # .md -> not light, v1 whitelist, 1 MiB cap
        self.assertEqual(r.returncode, 77)
        self.assertIn("cat_file_over_1048576_bytes", r.stderr)
        sm = self.mk("small.md", "hello\n")
        self.assertEqual(self.run_sh("cat %s" % sm, active=True).stdout, "hello\n")

    def test_cat_symlink_cap_follows_the_link(self):
        self.set_mem(5000)
        big = self.mk("target.dat", "x" * 70000)
        link = self.tmp / "link.json"
        link.symlink_to(big)
        r = self.run_sh("cat %s" % link, active=True)
        self.assertEqual(r.returncode, 77, r.stderr)

    # ---- logging / dry-run ----
    def test_dry_run_reports_tier_and_never_connects(self):
        r = self.run_sh("free -m", extra=["--dry-run"], env={"BOARD_SSH_BIN": "/nonexistent/ssh"})
        self.assertEqual(r.returncode, 0, r.stderr)
        v = json.loads(r.stdout)
        self.assertTrue(v["light"])
        self.assertEqual(v["tier"], "light")
        r = self.run_sh("ls /tmp", extra=["--dry-run"], env={"BOARD_SSH_BIN": "/nonexistent/ssh"})
        self.assertEqual(json.loads(r.stdout)["tier"], "normal")

    def test_every_call_appends_one_log_line_with_caller_and_tier(self):
        self.run_sh("free -m", caller="alice")
        self.run_sh("echo two", caller="bob", active=True)
        self.run_sh("git status", caller="carol", active=True)
        self.run_sh("echo YQ== | base64 -d", caller="erin")
        self.set_mem(100)
        self.run_sh("free -m", caller="dave")
        ls = self.lines()
        self.assertEqual([l["caller"] for l in ls], ["alice", "bob", "carol", "erin", "dave"])
        self.assertEqual([l["result"] for l in ls], ["ok", "ok", "refused_policy", "refused_encoding", "refused_low_memory"])
        for l in ls:
            for k in ("at", "caller", "command", "result", "rc", "meta"):
                self.assertIn(k, l)
            self.assertTrue(l["at"].endswith("+08:00"))
            self.assertTrue(l["meta"].startswith("v=2"))
        self.assertIn("tier=light", ls[0]["meta"])
        self.assertIn("gate_mib=2560", ls[0]["meta"])
        self.assertIn("tier=normal", ls[1]["meta"])
        self.assertIn("gate_mib=3072", ls[1]["meta"])

    def test_missing_caller_is_recorded_as_unspecified(self):
        e = dict(os.environ, BOARD_SSH_BIN=str(self.fake), BOARD_SSH_LOG=str(self.log), BSS_MEMINFO=str(self.mem),
                 BSS_ROOT=str(self.root), BSS_NO_PGREP="1", BSS_SKIP_ULIMIT="1")
        e.pop("BOARD_SSH_CALLER", None)
        subprocess.run([str(SH), "--", "echo x"], env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertTrue(self.lines()[-1]["caller"].startswith("unspecified"))

    def test_guard_script_keeps_the_limits_and_gates(self):
        g = (HERE / "board_ssh_safe_v2_guard.sh").read_text()
        for needle in ("GATE_NORMAL_MIB=3072", "GATE_LIGHT_MIB=2560", "nice -n 19", "ulimit -v 1572864", "oom_score_adj", "exit 75", "</dev/null"):
            self.assertIn(needle, g)
        self.assertNotIn("512", g)  # the board's own abort threshold is not touched here

    def test_v1_files_are_not_referenced_or_modified(self):
        w = SH.read_text()
        self.assertNotIn("board_ssh_safe_v1", w)
        self.assertNotIn("board_ssh_safe_v1", (HERE / "board_ssh_safe_v2_guard.sh").read_text())


if __name__ == "__main__":
    unittest.main()
