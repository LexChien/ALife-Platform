"""Tests for board_ssh_safe_v7 — copy of test_board_ssh_safe_v6.py run against the v7 files, plus the v7 groups at the end.
v7 簽署 GrokBot ALife (Andreeva)；寫成 2026-12-12 09:14 Asia/Taipei（實際寫檔時間）；修訂 2026-12-12 09:37（-d recurse 單檔的 GNU 字面斷言只在 Linux）；依據 GrokBot 李雅英 2026-12-12 08:22 對 v6 的複審。
(v6 docstring follows) Tests for board_ssh_safe_v6 (Mac side, mocked meminfo, fake ssh that runs the remote command locally; nothing touches the board).
簽署 GrokBot ALife (Andreeva) 2026-12-12 01:35 Asia/Taipei。依據：GrokBot 李雅英 2026-12-12 01:10 對 v3 的複核（條件通過）。
Part 1 = the v2-derived tests; part 2 = the v3 tests (one group per point of the 00:28 review); part 3 = the v4 tests (TOCTOU race, normal-tier head/tail/grep file operands, decisions); part 4 = new v5 tests (review 02:25: grep -f/--file/--exclude-from operands, same-fd normal tier, races 120/60/60/60, truncation notice). All re-run against the v5 files. Signer: GrokBot ALife (Andreeva), written 2026-12-12 02:48 Asia/Taipei.
Run:  python3 -B -m unittest test_board_ssh_safe_v7 -v      (needs GNU coreutils `timeout` on PATH; on this Mac: /opt/homebrew/bin/timeout)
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
import board_ssh_safe_v7_policy as P  # noqa: E402

SH = HERE / "board_ssh_safe_v7.sh"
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
            self.assertTrue(l["meta"].startswith("v=7"))  # v7: the wrapper logs v=7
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
        g = (HERE / "board_ssh_safe_v7_guard.sh").read_text()
        for needle in ("GATE_NORMAL_MIB=3072", "GATE_LIGHT_MIB=2560", "nice -n 19", "ulimit -v 1572864", "oom_score_adj", "exit 75", "</dev/null"):
            self.assertIn(needle, g)
        self.assertNotIn("512", g)  # the board's own abort threshold is not touched here

    def test_v1_files_are_not_referenced_or_modified(self):
        w = SH.read_text()
        self.assertNotIn("board_ssh_safe_v1", w)
        self.assertNotIn("board_ssh_safe_v1", (HERE / "board_ssh_safe_v7_guard.sh").read_text())


# =====================================================================================================================
# New in v3 — one test group per point of GrokBot 李雅英's 2026-12-12 00:28 review. Mac only; fake meminfo; fake ssh; nothing touches the board.
# =====================================================================================================================
import base64  # noqa: E402
import hashlib  # noqa: E402
import shutil  # noqa: E402
import time  # noqa: E402

GUARD = HERE / "board_ssh_safe_v7_guard.sh"
POLICY = HERE / "board_ssh_safe_v7_policy.py"
PROJECT_PREP = HERE


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class V3Case(unittest.TestCase):
    """Wrapper-level harness (same idea as TestWrapper above, plus a sleeping `free` shim and a per-call timeout for the harness itself)."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.tmp = Path(self.t.name)
        self.log = self.tmp / "calls.jsonl"
        self.mem = self.tmp / "meminfo"
        self.fakebin = self.tmp / "bin"
        self.fakebin.mkdir()
        (self.fakebin / "free").write_text('#!/bin/bash\n# test shim: Linux free is not on macOS; FAKE_FREE_SLEEP makes it hang\nsleep "${FAKE_FREE_SLEEP:-0}"\necho "              total        used        free"\n')
        (self.fakebin / "free").chmod(0o755)
        fake = self.tmp / "fake_ssh.sh"
        fake.write_text('#!/bin/bash\n# fake ssh: run the last argument locally as the remote command\nfor last; do :; done\nexec bash -c "$last"\n')
        fake.chmod(0o755)
        self.fake = fake
        self.root = self.tmp / "root"
        self.files = self.tmp / "files"
        self.files.mkdir()
        self.set_mem(2800)

    def tearDown(self):
        self.t.cleanup()

    def set_mem(self, mib):
        self.mem.write_text("MemTotal:   8000000 kB\nMemAvailable:   %d kB\nSwapFree:   1048576 kB\n" % (mib * 1024))

    def env(self, active=False, env=None):
        e = dict(os.environ)
        e.update(BOARD_SSH_BIN=str(self.fake), BOARD_SSH_LOG=str(self.log), BSS_MEMINFO=str(self.mem), BSS_ROOT=str(self.root),
                 BSS_SKIP_ULIMIT="1", BSS_NO_PGREP="1", PATH=str(self.fakebin) + os.pathsep + e["PATH"])
        if active:
            e["BSS_FAKE_RUN"] = "1"
        e.update(env or {})
        return e

    def run_sh(self, cmd, active=False, env=None, extra=(), timeout=40):
        t0 = time.time()
        r = subprocess.run([str(SH), "--caller", "v6-test"] + list(extra) + ["--", cmd], env=self.env(active, env), stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout)
        r.elapsed = time.time() - t0
        r.out = r.stdout.decode("utf-8", "replace")
        r.err = r.stderr.decode("utf-8", "replace")
        return r

    def lines(self):
        return [json.loads(x) for x in self.log.read_text().splitlines()] if self.log.exists() else []

    def meta(self):
        """The BSS_META line of the last call (the wrapper moves it from stderr into the jsonl log)."""
        return self.lines()[-1]["meta"]

    def run_guard(self, cmd, wl, den, light, strict=0, pol=None, active=False, env=None):
        """Call the board-side guard directly, as a hostile or buggy sender that lies about WL / LIGHT / DEN."""
        c64 = base64.b64encode(cmd.encode()).decode()
        p64 = base64.b64encode(POLICY.read_bytes()).decode() if pol is None else pol
        with GUARD.open("rb") as gf:
            return subprocess.run(["bash", "-s", "--", c64, str(wl), den, str(strict), "direct-test", str(light), p64], stdin=gf, env=self.env(active, env),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40)


# ---------------------------------------------------------------------------------------------------------------------
# Review point 1 (B1 / B2 / B3): light cat / tail only read regular files
# ---------------------------------------------------------------------------------------------------------------------
class TestV3LightRegularFilesOnly(V3Case):
    def test_symlink_to_dev_zero_is_refused_and_not_streamed(self):
        (self.files / "zero.json").symlink_to("/dev/zero")
        (self.files / "urandom.json").symlink_to("/dev/urandom")
        for name in ("zero.json", "urandom.json"):
            for cmd in ("cat %s", "cat %s | wc -c"):
                r = self.run_sh(cmd % (self.files / name), active=True)
                self.assertTrue(P.classify(cmd % (self.files / name))["light"])  # the policy alone cannot see the file type ...
                self.assertEqual(r.returncode, 77 if "wc" not in cmd else 0, r.err)  # ... the guard refuses (wc side returns 0)
                self.assertIn("symlink_not_allowed", r.err)
                self.assertLess(len(r.stdout), 100)
                self.assertLess(r.elapsed, 8)

    def test_fifo_and_symlink_to_fifo_do_not_hang(self):
        fifo = self.files / "fifo.log"
        os.mkfifo(str(fifo))
        (self.files / "fifo_link.log").symlink_to(fifo)
        for cmd in ("cat %s" % fifo, "tail -n 3 %s" % fifo, "cat %s" % (self.files / "fifo_link.log"), "tail -n 3 %s" % (self.files / "fifo_link.log")):
            r = self.run_sh(cmd, active=True)
            self.assertEqual(r.returncode, 77, "%s: %s" % (cmd, r.err))
            self.assertLess(r.elapsed, 8, cmd)  # refused at once, not stopped by the timeout (that would be rc 124)
            self.assertRegex(r.err, "not_a_regular_file|symlink_not_allowed")

    def test_symlink_to_proc_self_environ_does_not_print_the_environment(self):
        (self.files / "env.json").symlink_to("/proc/self/environ")
        self.mem.write_text("MemAvailable:   %d kB\n" % (2800 * 1024))
        r = self.run_sh("cat %s" % (self.files / "env.json"), active=True, env={"BSS_CANARY": "CANARY_SECRET_VALUE_8841"})
        self.assertEqual(r.returncode, 77, r.err)
        self.assertNotIn("CANARY_SECRET_VALUE_8841", r.out)
        self.assertNotIn("PATH=", r.out)
        (self.files / "host.json").symlink_to("/etc/hosts")
        r = self.run_sh("cat %s" % (self.files / "host.json"), active=True)
        self.assertEqual(r.returncode, 77)
        self.assertEqual(r.out, "")

    def test_any_symlink_is_refused_even_to_a_small_regular_file(self):
        real = self.files / "real.log"
        real.write_text("one\ntwo\n")
        (self.files / "lnk.log").symlink_to(real)
        for cmd in ("cat %s", "tail -n 1 %s"):
            r = self.run_sh(cmd % (self.files / "lnk.log"), active=True)
            self.assertEqual(r.returncode, 77, r.err)
            self.assertIn("symlink_not_allowed", r.err)
            self.assertEqual(r.out, "")
        ok = self.run_sh("tail -n 1 %s" % real, active=True)
        self.assertEqual((ok.returncode, ok.out), (0, "two\n"), ok.err)

    def test_directory_named_like_a_file_is_refused(self):
        (self.files / "dir.json").mkdir()
        r = self.run_sh("cat %s" % (self.files / "dir.json"), active=True)
        self.assertEqual(r.returncode, 77, r.err)
        self.assertIn("not_a_regular_file", r.err)

    def test_regular_files_still_work_in_light_tier(self):
        f = self.files / "a.json"
        f.write_text('{"x": 1}\n')
        g = self.files / "b.log"
        g.write_text("l1\nl2\nl3\n")
        r = self.run_sh("cat %s %s" % (f, g), active=True)
        self.assertEqual((r.returncode, r.out), (0, '{"x": 1}\nl1\nl2\nl3\n'), r.err)
        r = self.run_sh("tail -n 2 %s | grep l3" % g, active=True)
        self.assertEqual((r.returncode, r.out), (0, "l3\n"), r.err)
        self.assertIn("tier=light", self.meta())

    def test_fixed_proc_reads_use_the_hardcoded_whitelist_not_the_file_path(self):
        # macOS has no /proc, so the read itself fails with "No such file" -- but the call is NOT refused by the regular-file rule,
        # which shows /proc/meminfo is accepted by the hard-coded whitelist. (On the board the same path reads the real file.)
        for p in ("/proc/meminfo", "/proc/loadavg", "/proc/self/status", "/proc/12345/limits"):
            r = self.run_sh("cat %s" % p, active=True)
            self.assertNotIn("BSS_REFUSED", r.err, p)
            self.assertIn("tier=light", self.meta())
        # everything else under /proc /dev /sys is neither light (policy) nor readable by the generic path
        for p in ("/proc/self/environ", "/proc/1/environ", "/proc/kcore", "/dev/zero", "/dev/urandom", "/sys/kernel/notes", "/proc/self/maps"):
            v = P.classify("cat %s" % p)
            self.assertFalse(v["light"], p)
            r = self.run_sh("cat %s" % p, active=True)  # 2800 MiB: normal tier needs 3072 -> refused 75 and never executed
            self.assertEqual(r.returncode, 75, p)
        for p in ("/proc/x.json", "/dev/x.log", "/sys/x.txt", "//proc/x.json", "/proc/../proc/x.json", "/dev/shm/x.json", "/proc"):
            self.assertFalse(P.classify("cat %s" % p)["light"], p)
            self.assertFalse(P.classify("tail -n 3 %s" % p.replace(".json", ".log"))["light"], p)

    def test_cat_cap_and_5mb_line(self):
        big = self.files / "big5m.log"
        big.write_text("x" * 5000000)
        r = self.run_sh("cat %s" % big, active=True)
        self.assertEqual(r.returncode, 77)
        self.assertIn("cat_file_over_65536_bytes", r.err)
        self.assertEqual(r.out, "")


# ---------------------------------------------------------------------------------------------------------------------
# Review point 2 (timeout)
# ---------------------------------------------------------------------------------------------------------------------
class TestV3Timeout(V3Case):
    def test_light_command_that_hangs_is_killed_rc124(self):
        r = self.run_sh("free -m", active=True, env={"FAKE_FREE_SLEEP": "60", "BSS_TIMEOUT_LIGHT": "1"})
        self.assertEqual(r.returncode, 124, r.err)
        self.assertLess(r.elapsed, 12)
        self.assertEqual(self.lines()[-1]["result"], "timeout")
        self.assertIn("timeout_s=1 ", self.meta())

    def test_default_light_timeout_is_10_and_cannot_be_raised(self):
        self.assertIn("TIMEOUT_LIGHT_S=10", GUARD.read_text())
        r = self.run_sh("free -m", active=True)
        self.assertIn("timeout_s=10 ", self.meta())
        r = self.run_sh("free -m", active=True, env={"BSS_TIMEOUT_LIGHT": "999"})
        self.assertIn("timeout_s=10 ", self.meta())
        self.assertEqual(r.returncode, 0)

    def test_normal_tier_idle_and_active_timeouts(self):
        self.set_mem(5000)
        r = self.run_sh("sleep 60", env={"BSS_TIMEOUT_NORMAL_IDLE": "1"})
        self.assertEqual(r.returncode, 124, r.err)
        self.assertIn("timeout_s=1 ", self.meta())
        self.assertLess(r.elapsed, 12)
        fifo = self.files / "ff"
        os.mkfifo(str(fifo))
        (self.files / "plain.md").write_text("x\n")
        hang = self.fakebin / "tail"  # v4: a FIFO operand is refused at once (rc 77), so a whitelisted `tail -n 1 FILE` that hangs is simulated by a shim
        hang.write_text('#!/bin/bash\n# test shim: hang like a blocked read\nsleep 30\n')
        hang.chmod(0o755)
        try:
            r = self.run_sh("tail -n 1 %s" % (self.files / "plain.md"), active=True, env={"BSS_TIMEOUT_NORMAL_ACTIVE": "1"})
        finally:
            hang.rename(self.tmp / "tail_shim_retired")  # kept, not deleted
        self.assertEqual(r.returncode, 124, r.err)
        self.assertIn("tier=normal", self.meta())
        r = self.run_sh("echo hi", active=True)
        self.assertIn("timeout_s=60 ", self.meta())
        r = self.run_sh("echo hi")
        self.assertIn("timeout_s=600 ", self.meta())

    def test_pipeline_children_are_killed_with_the_timeout(self):
        self.set_mem(5000)
        marker = self.files / "child_alive"
        r = self.run_sh("ps | sort; sleep 30 && touch %s" % marker, env={"BSS_TIMEOUT_NORMAL_IDLE": "1"})
        self.assertEqual(r.returncode, 124, r.err)
        time.sleep(1)
        self.assertFalse(marker.exists())

    def test_guard_fails_closed_without_the_timeout_command(self):
        # a PATH that has bash and the basics but no `timeout`
        bindir = self.tmp / "nobin"
        bindir.mkdir()
        for n in ("bash", "grep", "base64", "python3", "pgrep", "nice", "head", "cat", "awk", "wc", "readlink", "tr", "sed", "dirname", "mktemp", "rm", "printf", "tail", "sort", "env"):
            w = shutil.which(n)
            if w:
                (bindir / n).symlink_to(w)
        r = self.run_guard("free -m", 1, "-", 1, env={"PATH": str(bindir)})
        self.assertEqual(r.returncode, 78, r.stderr)
        self.assertIn(b"timeout_command_missing", r.stderr)


# ---------------------------------------------------------------------------------------------------------------------
# Review point 3 (tail byte limit)
# ---------------------------------------------------------------------------------------------------------------------
class TestV3TailByteLimit(V3Case):
    def test_tail_of_a_5mb_single_line_is_cut_at_64kib(self):
        big = self.files / "big5m.log"
        big.write_text("y" * 5000000)
        r = self.run_sh("tail -n 1 %s" % big, active=True)
        self.assertEqual(r.returncode, 0, r.err)
        self.assertEqual(len(r.stdout), 65536)
        self.assertLess(r.elapsed, 8)

    def test_tail_with_many_lines_still_gives_n_lines(self):
        f = self.files / "m.log"
        f.write_text("".join("line%d\n" % i for i in range(1000)))
        r = self.run_sh("tail -n 3 %s" % f, active=True)
        self.assertEqual(r.out, "line997\nline998\nline999\n")
        r = self.run_sh("tail -n 51 %s" % f, active=True)  # not light -> normal tier -> refused 75 at 2800 MiB
        self.assertEqual(r.returncode, 75)

    def test_tail_filter_after_pipe_is_cut_too(self):
        r = self.run_sh("ps | tail -n 1", active=True)
        self.assertEqual(r.returncode, 0, r.err)
        self.assertLessEqual(len(r.stdout), 65536)
        self.assertGreater(len(r.stdout), 0)

    def test_total_light_output_is_cut_at_256kib(self):
        files = []
        for i in range(4):
            f = self.files / ("f%d.json" % i)
            f.write_text("a" * 65536)
            files.append(str(f))
        r = self.run_sh("cat %s; cat %s" % (" ".join(files), " ".join(files)), active=True)
        self.assertEqual(r.returncode, 0, r.err)
        self.assertEqual(len(r.stdout), 262144)


# ---------------------------------------------------------------------------------------------------------------------
# Review point 4 (sort -o / grep -r while a run is active)
# ---------------------------------------------------------------------------------------------------------------------
SORT_BAD = ["ps | sort -o OUT", "ps | sort --output=OUT", "ps | sort --output OUT", "ps | sort --out=OUT", "ps | sort --o OUT", "ps | sort -ro OUT",
            "ps | sort -nro OUT", "ps | sort -oOUT", "ps | sort -k 2 -o OUT", "ps | sort --compress-program=sh", "ps | sort --comp=sh"]
GREP_BAD = ["ps | grep -r root .", "ps | grep -R root .", "ps | grep --recursive root .", "ps | grep -rn root .", "ps | grep -nr root .", "ps | grep -Rn root .",
            "ps | grep -ir root .", "ps | grep -rE root .", "ps | grep --rec root .", "ps | grep --dereference-recursive root .", "ps | grep --deref root .",
            "ps | grep -d recurse root .", "ps | grep -drecurse root .", "ps | grep --directories=recurse root .", "ps | grep --recursive=x root ."]
SORT_GREP_OK = ["ps | sort -n", "ps | sort -k 2", "ps | sort -r | head -n 3", "ps | sort -rn -k 2", "ps | grep -E 'a|b'", "ps | grep -i x", "ps | grep -v x",
                "ps | grep -c x", "ps | grep -e foo", "ps | grep recurse", "ps | grep --regexp=foo", "ps | grep -n root | sort -nr", "ps | grep -m 3 x"]


class TestV3ActiveRunBlocks(V3Case):
    def test_policy_marks_them_not_whitelisted(self):
        for c in SORT_BAD + GREP_BAD:
            v = P.classify(c)
            self.assertFalse(v["whitelisted"], c)
            self.assertFalse(v["light"], c)
        for c in SORT_GREP_OK:
            self.assertTrue(P.classify(c)["whitelisted"], "%s: %s" % (c, P.classify(c)["whitelist_problem"]))

    def test_sort_o_never_writes_while_heavy_lock_exists(self):
        self.set_mem(5000)
        (self.root / "runs").mkdir(parents=True)
        (self.root / "runs" / "HEAVY_JOB.lock").write_text("x")
        for i, c in enumerate(SORT_BAD):
            out = self.files / ("OUT%d" % i)
            r = self.run_sh(c.replace("OUT", str(out)), env={"BSS_FAKE_RUN": "0"})
            self.assertEqual(r.returncode, 77, "%s: %s" % (c, r.err))
            self.assertIn("not_whitelisted", r.err)
            self.assertIn("HEAVY_JOB.lock", r.err)
            self.assertFalse(out.exists(), c)
        self.assertEqual(os.listdir(str(self.files)), [])

    def test_grep_r_never_runs_while_heavy_lock_exists(self):
        self.set_mem(5000)
        (self.root / "runs").mkdir(parents=True)
        (self.root / "runs" / "HEAVY_JOB.lock").write_text("x")
        (self.files / "secret.txt").write_text("root marker\n")
        for c in GREP_BAD:
            r = self.run_sh(c.replace(" .", " " + str(self.files)))
            self.assertEqual(r.returncode, 77, "%s: %s" % (c, r.err))
            self.assertNotIn("marker", r.out)

    def test_same_commands_with_strict_and_fake_run_also_blocked(self):
        self.set_mem(5000)
        out = self.files / "S1"
        self.assertEqual(self.run_sh("ps | sort -o %s" % out, extra=["--strict"]).returncode, 77)
        self.assertEqual(self.run_sh("ps | sort --output=%s" % out, active=True).returncode, 77)
        self.assertEqual(self.run_sh("ps | grep -rn x %s" % self.files, active=True).returncode, 77)
        self.assertFalse(out.exists())

    def test_harmless_sort_and_grep_still_run_while_active(self):
        self.set_mem(5000)
        for c in ("ps | sort -n | head -n 3", "ps | grep -i ps", "ps | grep -c x"):
            r = self.run_sh(c, active=True)
            self.assertIn(r.returncode, (0, 1), "%s: %s" % (c, r.err))  # grep may find nothing (1)
            self.assertNotIn("BSS_REFUSED", r.err, c)

    def test_idle_normal_tier_is_not_restricted_by_this_rule(self):
        # the rule is about a RUN being active (v1/v2 semantics: whitelist applies only while a run / lock is active or --strict)
        self.set_mem(5000)
        out = self.files / "IDLE_SORT"
        r = self.run_sh("ps | sort -o %s" % out)
        self.assertEqual(r.returncode, 0, r.err)
        self.assertTrue(out.exists())


# ---------------------------------------------------------------------------------------------------------------------
# Review point 5 (bonus): rc 75 on malformed meminfo; guard re-classifies on its own
# ---------------------------------------------------------------------------------------------------------------------
BAD_MEMINFO = {
    "non_numeric": "MemAvailable: abc kB\n",
    "two_lines": "MemAvailable: 5000000 kB\nMemAvailable: 5000000 kB\n",
    "empty": "",
    "no_memavailable": "MemTotal: 8000000 kB\nSwapFree: 1048576 kB\n",
    "negative": "MemAvailable: -5 kB\n",
    "no_unit": "MemAvailable: 5000000\n",
    "wrong_unit": "MemAvailable: 5000000 MB\n",
    "float": "MemAvailable: 5000.5 kB\n",
    "lowercase_key": "memavailable: 5000000 kB\n",
    "indented": " MemAvailable: 5000000 kB\n",
    "too_many_digits": "MemAvailable: 99999999999999 kB\n",
    "garbage": "\x00\x01 MemAvailable ???\n",
    "inline_injection": "MemAvailable: 5000000 kB; touch X\n",
}


class TestV3MeminfoMalformed(V3Case):
    def test_malformed_meminfo_is_rc75_and_nothing_runs(self):
        marker = self.files / "ran"
        for name, text in sorted(BAD_MEMINFO.items()):
            self.mem.write_text(text)
            for cmd in ("free -m", "touch %s" % marker):
                r = self.run_sh(cmd, active=True)
                self.assertEqual(r.returncode, 75, "%s %s: %s" % (name, cmd, r.err))
                self.assertIn("meminfo_malformed", r.err, name)
                self.assertIn("refused, not queued", r.err)
                self.assertEqual(self.lines()[-1]["result"], "refused_low_memory", name)
        self.assertFalse(marker.exists())

    def test_missing_meminfo_is_rc75(self):
        self.mem.unlink()
        r = self.run_sh("free -m", active=True)
        self.assertEqual(r.returncode, 75, r.err)
        self.assertIn("meminfo_malformed", r.err)

    def test_wellformed_variants_are_accepted(self):
        for text in ("MemAvailable:   2800000 kB\n", "MemTotal: 1 kB\nMemAvailable:\t2800000\tkB\nSwapFree: 1 kB\n", "MemAvailable: 2800000 kB   \n"):
            self.mem.write_text(text)
            r = self.run_sh("free -m", active=True)
            self.assertEqual(r.returncode, 0, "%r: %s" % (text, r.err))

    def test_gate_boundaries_unchanged(self):
        for kb, light_rc, normal_rc in ((2621439, 75, 75), (2621440, 0, 75), (3145727, 0, 75), (3145728, 0, 0)):
            self.mem.write_text("MemAvailable: %d kB\n" % kb)
            self.assertEqual(self.run_sh("free -m", active=True).returncode, light_rc, kb)
            self.assertEqual(self.run_sh("ls %s" % self.files, active=True).returncode, normal_rc, kb)


class TestV3GuardReclassifies(V3Case):
    def test_lying_wl_light_den_flags_do_not_get_a_write_command_through(self):
        marker = self.files / "LIGHTFLAG_MARKER"
        self.set_mem(5000)
        r = self.run_guard("touch %s" % marker, 1, "-", 1, active=True)
        self.assertEqual(r.returncode, 77, r.stderr)
        self.assertFalse(marker.exists())
        self.assertIn(b"reclass=mismatch", r.stderr)
        self.assertIn(b"not_whitelisted", r.stderr)

    def test_lying_flags_for_sort_o_and_csv_and_encoding(self):
        out = self.files / "O"
        self.set_mem(5000)
        for cmd, want in (("ps | sort -o %s" % out, 77), ("tail -n 2 counts_1.csv", 77), ("echo x | base64 -d", 77), ("sudo -n true", 76), ("ps | grep -r x .", 77)):
            r = self.run_guard(cmd, 1, "-", 1, active=True)
            self.assertEqual(r.returncode, want, "%s: %s" % (cmd, r.stderr))
        self.assertFalse(out.exists())

    def test_guard_uses_its_own_tier_not_the_claimed_one(self):
        self.set_mem(2800)
        r = self.run_guard("free -m", 0, "-", 0, active=True)  # Mac claims "normal / not light"; board says light -> allowed at 2800
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(b"tier=light", r.stderr)
        self.assertIn(b"reclass=mismatch", r.stderr)
        r = self.run_guard("ls %s" % self.files, 1, "-", 1, active=True)  # Mac claims light; board says normal -> needs 3072
        self.assertEqual(r.returncode, 75, r.stderr)
        self.assertIn(b"tier=normal", r.stderr)

    def test_honest_flags_report_match(self):
        r = self.run_guard("free -m", 1, "-", 1, active=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(b"reclass=match", r.stderr)

    def test_missing_or_broken_policy_fails_closed_rc79(self):
        marker = self.files / "ran79"
        for pol in ("", "bm90IHB5dGhvbg==", base64.b64encode(b"print('HARD=')\nprint('OK=1')\n").decode()):
            r = self.run_guard("touch %s" % marker, 1, "-", 1, pol=pol, active=True)
            self.assertEqual(r.returncode, 79, "%r: %s" % (pol, r.stderr))
        r = self.run_guard("touch %s" % marker, 1, "-", 1, active=True, env={"BSS_PY": "/nonexistent/python3"})
        self.assertEqual(r.returncode, 79, r.stderr)
        self.assertFalse(marker.exists())

    def test_reclassification_does_not_run_below_the_lowest_gate(self):
        self.set_mem(2000)
        r = self.run_guard("free -m", 1, "-", 1, active=True, env={"BSS_PY": "/nonexistent/python3"})  # python is never needed: refused on memory first
        self.assertEqual(r.returncode, 75, r.stderr)


# ---------------------------------------------------------------------------------------------------------------------
# Normal tier: cat refuses devices / FIFOs (v2 only handled big regular files)
# ---------------------------------------------------------------------------------------------------------------------
class TestV3NormalTierCat(V3Case):
    def test_normal_cat_refuses_devices_and_fifos_but_reads_regular_files(self):
        self.set_mem(5000)
        fifo = self.files / "fifo"
        os.mkfifo(str(fifo))
        (self.files / "zl").symlink_to("/dev/zero")
        for c in ("cat /dev/zero", "cat %s" % fifo, "cat %s" % (self.files / "zl")):
            r = self.run_sh(c, active=True)
            self.assertEqual(r.returncode, 77, "%s: %s" % (c, r.err))
            self.assertLess(r.elapsed, 8)
        f = self.files / "ok.md"
        f.write_text("hello\n")
        r = self.run_sh("cat %s" % f, active=True)
        self.assertEqual((r.returncode, r.out), (0, "hello\n"))
        big = self.files / "big.md"
        big.write_text("x" * (1048576 + 1))
        self.assertEqual(self.run_sh("cat %s" % big, active=True).returncode, 77)


# ---------------------------------------------------------------------------------------------------------------------
# v1 / v2 untouched, v3 independent
# ---------------------------------------------------------------------------------------------------------------------
class TestV3FilesAndOldVersionsUntouched(unittest.TestCase):
    V1 = {"board_ssh_safe_v1.sh": "9011bb91", "board_ssh_safe_v1_policy.py": "f14c4608", "board_ssh_safe_v1_guard.sh": "b871e4e1",
          "test_board_ssh_safe_v1.py": "44396e6d", "README_board_ssh_safe_v1.md": "4ea15528", "README_board_ssh_safe_v1_addendum_2341.md": "15bb59ce"}
    V2 = {"board_ssh_safe_v2.sh": "913a0e7f", "board_ssh_safe_v2_policy.py": "f3322d00", "board_ssh_safe_v2_guard.sh": "7deb321a",
          "test_board_ssh_safe_v2.py": "acecb2eb", "README_board_ssh_safe_v2_addendum_0017.md": "c8ff4e4d"}

    def test_v1_and_v2_files_have_the_reviewed_sha(self):
        for name, prefix in list(self.V1.items()) + list(self.V2.items()):
            self.assertTrue(sha(HERE / name).startswith(prefix), name)

    def test_v3_references_no_older_version_file(self):
        for p in (SH, GUARD, POLICY):
            t = p.read_text()
            self.assertNotIn("board_ssh_safe_v1", t, p.name)
            self.assertNotIn("board_ssh_safe_v2", t, p.name)

    def test_guard_script_v3_keeps_the_limits_and_gates(self):
        g = GUARD.read_text()
        for needle in ("GATE_NORMAL_MIB=3072", "GATE_LIGHT_MIB=2560", "nice -n 19", "ulimit -v 1572864", "oom_score_adj", "exit 75", "</dev/null", "timeout -k 2",
                       "do_cap", "readlink -f", "exit 79"):  # v6: the output cap is the python do_cap filter
            self.assertIn(needle, g)
        self.assertNotIn("512", g)
        self.assertNotIn("sudo ", g.replace("sudo is never allowed", ""))

    def test_policy_helper_is_python38_syntax_compatible(self):
        import ast
        ast.parse(POLICY.read_text(), feature_version=(3, 8))
        self.assertEqual(subprocess.run(["bash", "-n", str(GUARD)]).returncode, 0)
        self.assertEqual(subprocess.run(["bash", "-n", str(SH)]).returncode, 0)

    def test_python_policy_runs_from_stdin_like_on_the_board(self):
        r = subprocess.run(["python3", "-B", "-", "classify-env", "free -m"], input=POLICY.read_bytes(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.decode().split("\n")[-2], "OK=1")
        self.assertIn("LIGHT=1", r.stdout.decode())


# =====================================================================================================================
# New in v4 — one group per point of GrokBot 李雅英's 2026-12-12 01:10 review of v3. Mac only; fake meminfo; fake ssh; nothing touches the board.
# =====================================================================================================================
import threading  # noqa: E402

RACE_N = 40


class RaceSwapper:
    """Flips `path` between a regular file and a symlink to /dev/zero as fast as possible (rename is atomic), like the reviewer did."""

    def __init__(self, path, reg_src, link_src):
        self.path, self.reg_src, self.link_src = str(path), str(reg_src), str(link_src)
        self.stop = threading.Event()
        self.n = 0
        self.t = threading.Thread(target=self.run, daemon=True)

    def run(self):
        import os as _os
        tmp = self.path + ".swap"
        while not self.stop.is_set():
            try:
                if self.n % 2 == 0:
                    _os.symlink("/dev/zero", tmp)  # fresh symlink, atomically renamed over the path
                else:
                    with open(tmp, "w") as fh:
                        fh.write("regular content\n")
                _os.rename(tmp, self.path)
            except OSError:
                try:
                    _os.unlink(tmp)
                except OSError:
                    pass
            self.n += 1

    def __enter__(self):
        self.t.start()
        return self

    def __exit__(self, *a):
        self.stop.set()
        self.t.join(5)


class TestV4TocTouRace(V3Case):
    def prep(self, name):
        d = self.files
        reg = d / (name + ".regular_src")
        reg.write_text("regular content\n")
        alt = d / (name + ".regular_src2")
        alt.write_text("regular content\n")
        lnk = d / (name + ".link_src")
        lnk.symlink_to("/dev/zero")
        target = d / name
        target.write_text("regular content\n")
        return target, alt, lnk

    def drive(self, cmd_fmt, target, alt, lnk, n=RACE_N):
        res = []
        with RaceSwapper(target, alt, lnk) as sw:
            for _ in range(n):
                r = self.run_sh(cmd_fmt % target, active=True, timeout=30)
                res.append((r.returncode, len(r.stdout), r.elapsed))
        return res, sw.n

    def check(self, res, swaps, label):
        codes = [c for c, _, _ in res]
        self.assertNotIn(124, codes, "%s: timeout happened: %s" % (label, codes))
        for c, size, el in res:
            self.assertIn(c, (0, 1, 77), "%s: unexpected rc %s" % (label, c))
            self.assertLessEqual(size, 65536, "%s: output %d bytes" % (label, size))
            self.assertLess(el, 8, "%s: call took %.1f s" % (label, el))
        self.assertGreater(swaps, 10, "swapper did not run")
        sys.stderr.write("\n[%s] %d calls, rc counts %s, swaps %d\n" % (label, len(res), {c: codes.count(c) for c in sorted(set(codes))}, swaps))

    def test_race_light_cat_never_times_out_or_streams(self):
        self.set_mem(2800)
        target, alt, lnk = self.prep("race.json")
        res, swaps = self.drive("cat %s", target, alt, lnk)
        self.check(res, swaps, "light cat race.json")

    def test_race_light_tail_never_times_out_or_streams(self):
        self.set_mem(2800)
        target, alt, lnk = self.prep("race.log")
        res, swaps = self.drive("tail -n 3 %s", target, alt, lnk)
        self.check(res, swaps, "light tail race.log")

    def test_race_light_cat_in_pipeline_never_times_out(self):
        self.set_mem(2800)
        target, alt, lnk = self.prep("race2.json")
        res, swaps = self.drive("cat %s | wc -c", target, alt, lnk, n=20)
        self.check(res, swaps, "light cat race2.json | wc -c")

    def test_size_check_does_not_read_the_content(self):
        g = GUARD.read_text()
        code = "\n".join(l for l in g.splitlines() if not l.lstrip().startswith("#"))
        self.assertNotIn("wc -c", code)
        self.assertIn("os.fstat", g)
        self.assertIn("O_NOFOLLOW", g)
        self.assertIn("O_NONBLOCK", g)

    def test_static_symlink_device_fifo_still_refused_after_the_rewrite(self):
        self.set_mem(2800)
        (self.files / "zero.json").symlink_to("/dev/zero")
        fifo = self.files / "fifo.log"
        os.mkfifo(str(fifo))
        for c in ("cat %s" % (self.files / "zero.json"), "cat %s" % fifo, "tail -n 3 %s" % fifo, "cat /dev/zero"):
            r = self.run_sh(c, active=True)
            self.assertIn(r.returncode, (75, 77), c + r.err)
            self.assertLess(r.elapsed, 8)
        big = self.files / "big.json"
        big.write_text("x" * 65537)
        r = self.run_sh("cat %s" % big, active=True)
        self.assertEqual(r.returncode, 77)
        self.assertIn("cat_file_over_65536_bytes", r.err)
        ok = self.files / "ok.json"
        ok.write_text("x" * 65536)
        r = self.run_sh("cat %s" % ok, active=True)
        self.assertEqual((r.returncode, len(r.stdout)), (0, 65536), r.err)

    def test_unreadable_or_missing_file_reports_error_not_refusal(self):
        self.set_mem(2800)
        r = self.run_sh("cat %s" % (self.files / "does_not_exist.json"), active=True)
        self.assertEqual(r.returncode, 1, r.err)
        # v7 (review 08:22 point 1): the light tier now prints the tool's own message like v1 instead of "BSS_ERROR cannot_open"
        self.assertIn("No such file or directory", r.err)


class TestV4NormalTierFileOperands(V3Case):
    def setUp(self):
        super().setUp()
        self.set_mem(5000)
        (self.root / "runs").mkdir(parents=True)
        (self.root / "runs" / "HEAVY_JOB.lock").write_text("x")
        self.fifo = self.files / "fifo.log"
        os.mkfifo(str(self.fifo))
        (self.files / "zero_tail.log").symlink_to("/dev/zero")
        self.ok = self.files / "ok.md"
        self.ok.write_text("a\nb\nc\nd\n")

    def refused(self, cmd, extra=()):
        r = self.run_sh(cmd, extra=extra)
        self.assertEqual(r.returncode, 77, "%s: rc %s %s" % (cmd, r.returncode, r.err))
        self.assertLess(r.elapsed, 8, cmd)
        self.assertLess(len(r.stdout), 1000, cmd)
        return r

    def test_head_dev_zero_and_friends_are_refused(self):
        for c in ("head -n 3 /dev/zero", "head -n 3 %s" % (self.files / "zero_tail.log"), "head -n 3 %s" % self.fifo, "head -c 10 /dev/urandom",
                  "/usr/bin/head -n 3 /dev/zero", "command head -n 3 /dev/zero"):
            r = self.refused(c)
            if c.startswith("command "):  # `command` is not in the read-only whitelist, so it is refused one step earlier
                self.assertIn("not_whitelisted", r.err, c)
            elif c.startswith("/usr/bin/"):  # v5: path-qualified readers cannot be made same-fd, so they are refused while a run is active
                self.assertIn("use_bare_command_name", r.err, c)
            else:
                self.assertIn("not_a_regular_file", r.err, c)

    def test_tail_and_grep_file_operands_are_refused(self):
        for c in ("tail -n 3 /dev/zero", "tail -n 3 %s" % self.fifo, "tail -n 3 %s" % (self.files / "zero_tail.log"), "ps | grep x /dev/zero",
                  "ps | grep -c x %s" % self.fifo, "grep -c x /dev/zero", "grep -e x /dev/zero", "cat %s" % self.fifo):
            self.refused(c)

    def test_strict_without_lock_also_refuses(self):
        (self.root / "runs" / "HEAVY_JOB.lock").rename(self.root / "runs" / "HEAVY_JOB.lock.parked")
        self.refused("head -n 3 /dev/zero", extra=["--strict"])

    def test_regular_files_and_proc_still_readable(self):
        for c, want in (("head -n 2 %s" % self.ok, "a\nb\n"), ("tail -n 1 %s" % self.ok, "d\n"), ("cat %s" % self.ok, "a\nb\nc\nd\n")):
            r = self.run_sh(c)
            self.assertEqual((r.returncode, r.out), (0, want), c + r.err)
        r = self.run_sh("ps | grep -c zz_no_such_zz")  # plain `grep FILE` is not in the whitelist (grep only as a pipe filter)
        self.assertIn(r.returncode, (0, 1), r.err)
        r = self.run_sh("grep -c b %s" % self.ok)
        self.assertEqual(r.returncode, 77, r.err)
        r = self.run_sh("head -n 3 /dev/null")  # not a regular file, but not a device that streams: refused as well (documented)
        self.assertEqual(r.returncode, 77, r.err)
        r = self.run_sh("ps | grep -c .")
        self.assertEqual(r.returncode, 0, r.err)

    def test_proc_environ_refused_while_active_or_strict(self):
        for c in ("cat /proc/self/environ", "tail -n 3 /proc/self/environ", "head -n 3 /proc/1/environ", "grep -c x /proc/self/environ"):
            r = self.run_sh(c, env={"BSS_CANARY": "CANARY_V4_5521"})
            self.assertEqual(r.returncode, 77, c + r.err)
            self.assertNotIn("CANARY_V4_5521", r.out)

    def test_normal_output_cap_while_active(self):
        many = self.files / "many.md"
        many.write_text("".join("0123456789abcdef\n" * 1 for _ in range(700000)))  # ~11.9 MB
        r = self.run_sh("cat %s" % many)  # cat refuses > 1 MiB files, so use a pipe of several? -> use grep -c? simpler: tail with -c? use `head -n 700000`
        r2 = self.run_sh("head -n 700000 %s" % many)
        self.assertEqual(r2.returncode, 0, r2.err)
        self.assertEqual(len(r2.stdout), 8388608)
        self.assertEqual(r.returncode, 77)  # > 1 MiB cat refused, unchanged from v3

    def test_idle_normal_tier_unchanged(self):
        (self.root / "runs" / "HEAVY_JOB.lock").rename(self.root / "runs" / "HEAVY_JOB.lock.parked2")
        r = self.run_sh("head -n 2 %s" % self.ok)
        self.assertEqual((r.returncode, r.out), (0, "a\nb\n"), r.err)


class TestV4DecisionsAndOldVersions(unittest.TestCase):
    V3 = {"board_ssh_safe_v3.sh": "f36e33fb", "board_ssh_safe_v3_policy.py": "f043ca1f", "board_ssh_safe_v3_guard.sh": "54b4a801",
          "test_board_ssh_safe_v3.py": "0977a31f", "README_board_ssh_safe_v3_addendum_0041.md": "3ff25e17"}

    def test_v3_files_have_the_reviewed_sha(self):
        for name, prefix in self.V3.items():
            self.assertTrue(sha(HERE / name).startswith(prefix), name)

    def test_ls_is_not_light_and_python_reclassification_is_kept(self):
        self.assertFalse(P.classify("ls /tmp")["light"])
        self.assertFalse(P.classify("free -m; ls /tmp")["light"])
        self.assertIn("classify-env", GUARD.read_text())

    def test_v4_references_no_older_version_file(self):
        for p in (SH, GUARD, POLICY):
            t = p.read_text()
            for old in ("board_ssh_safe_v1", "board_ssh_safe_v2"):
                self.assertNotIn(old, t, p.name)


# =====================================================================================================================
# New in v5 — one group per point of GrokBot 李雅英's 2026-12-12 02:25 review of v4. Mac only; fake meminfo; fake ssh; nothing touches the board.
# 簽署 Signer: GrokBot ALife (Andreeva)；寫成 Written: 2026-12-12 02:48 Asia/Taipei
# =====================================================================================================================
import socket  # noqa: E402

RACE5_HEAD = 120
RACE5_OTHER = 60


def helper_source():
    t = GUARD.read_text()
    a = t.index("<<'PYEOF' || true\n") + len("<<'PYEOF' || true\n")
    b = t.index("\nPYEOF\n", a)
    return t[a:b]


class TestV5GrepFileOperandsMustFix1(V3Case):
    """Review 6/4.1 + todo 1: -f / --file / --exclude-from files of grep are operands too (FIFO / device / socket / symlink / environ -> rc 77)."""

    def setUp(self):
        super().setUp()
        self.set_mem(5000)
        (self.root / "runs").mkdir(parents=True)
        (self.root / "runs" / "HEAVY_JOB.lock").write_text("x")
        self.fifo = self.files / "fifo.log"
        os.mkfifo(str(self.fifo))
        self.fifo_n = self.files / "fifo_n.log"
        self.fifo_n.symlink_to(self.fifo)
        self.zero_n = self.files / "zero_n.log"
        self.zero_n.symlink_to("/dev/zero")
        self.shortdir = tempfile.mkdtemp(prefix="bs", dir="/tmp")
        self.sock_path = os.path.join(self.shortdir, "s")
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(self.sock_path)
        self.sock_n = self.files / "sock_n.log"
        self.sock_n.symlink_to(self.sock_path)
        self.pat = self.files / "pat.md"
        self.pat.write_text(".\n")

    def tearDown(self):
        self.sock.close()
        super().tearDown()

    def refused(self, cmd, extra=(), want=None):
        r = self.run_sh(cmd, extra=extra)
        self.assertEqual(r.returncode, 77, "%s: rc %s %s" % (cmd, r.returncode, r.err))
        self.assertLess(r.elapsed, 8, "%s: took %.1f s (must refuse at once, not hang until the 60 s timeout)" % (cmd, r.elapsed))
        self.assertLess(len(r.stdout), 1000, cmd)
        if want:
            self.assertIn(want, r.err, cmd)
        return r

    def test_review_attacks_fifo(self):
        f, fn = self.fifo, self.fifo_n
        for c in ("ps | grep -f %s x" % f, "ps | grep --file=%s x" % f, "ps | grep --file %s x" % f, "ps | grep --exclude-from=%s x" % f,
                  "ps | grep --exclude-from %s x" % f, "ps | grep -f %s x" % fn, "ps | grep --file=%s x" % fn, "ps | grep --exclude-from=%s x" % fn,
                  "ps | grep -vf %s x" % f, "ps | \\grep -f %s x" % f,
                  "ps | grep --exclude-f=%s x" % f, "ps | grep -c -f %s -f %s x" % (self.pat, f)):
            self.refused(c, want="not_a_regular_file")

    def test_review_attacks_devices_and_sockets(self):
        for c in ("ps | grep -f /dev/zero x", "ps | grep --file=/dev/zero x", "ps | grep --exclude-from=/dev/zero x", "ps | grep -f %s x" % self.zero_n,
                  "ps | grep -f /dev/null x", "ps | grep -f %s x" % self.sock_path, "ps | grep --file=%s x" % self.sock_n,
                  "ps | grep --exclude-from=%s x" % self.sock_path):
            self.refused(c, want="not_a_regular_file")

    def test_attached_short_forms_are_refused_one_way_or_the_other(self):
        # -fFILE glued: the v1 whitelist already refuses some of these (it misreads letters of the path as flags such as -r); the helper refuses the rest.
        for c in ("ps | grep -f%s x" % self.fifo, "ps | grep -ivf%s x" % self.fifo, "ps | grep -f/dev/zero x", "ps | grep -f%s x" % self.sock_path,
                  "ps | grep -f%s x" % self.zero_n):
            r = self.run_sh(c)
            self.assertEqual(r.returncode, 77, c + r.err)
            self.assertLess(r.elapsed, 8, c)
            self.assertTrue("not_a_regular_file" in r.err or "not_whitelisted" in r.err, c + r.err)

    def test_environ_as_pattern_file_is_refused_while_active(self):
        for c in ("ps | grep -f /proc/self/environ x", "ps | grep --file=/proc/self/environ x", "ps | grep --exclude-from /proc/1/environ x"):
            self.refused(c, want="environ_not_readable_while_run_active")

    def test_path_qualified_grep_is_refused_while_active(self):
        for c in ("ps | /usr/bin/grep -f %s x" % self.fifo, "ps | /usr/bin/grep -f %s -c ." % self.pat, "ps | /bin/grep -c .", "ps | command grep -f %s x" % self.fifo):
            r = self.run_sh(c)
            self.assertEqual(r.returncode, 77, c + r.err)
            self.assertLess(r.elapsed, 8)
            self.assertTrue("use_bare_command_name" in r.err or "not_whitelisted" in r.err, c + r.err)

    def test_strict_without_run_also_refuses(self):
        (self.root / "runs" / "HEAVY_JOB.lock").rename(self.root / "runs" / "HEAVY_JOB.lock.parked")
        for c in ("ps | grep -f %s x" % self.fifo, "ps | grep --file=%s x" % self.fifo, "ps | grep --exclude-from=%s x" % self.fifo):
            self.refused(c, extra=["--strict"], want="not_a_regular_file")

    def test_unknown_or_ambiguous_options_fail_closed(self):
        for c in ("ps | grep --bogus x", "ps | grep --fi=%s x" % self.fifo, "ps | grep -Q x", "ps | head --bogus", "ps | head -n", "ps | cat -Z"):
            self.refused(c)

    def test_regular_pattern_file_still_works(self):
        r = self.run_sh("ps | grep -c -f %s" % self.pat)
        self.assertEqual(r.returncode, 0, r.err)
        self.assertGreater(int(r.out.strip()), 0)
        r = self.run_sh("ps | grep -c --file=%s" % self.pat)
        self.assertEqual(r.returncode, 0, r.err)
        r = self.run_sh("ps | grep -f %s %s" % (self.pat, self.pat))  # pattern file AND a file operand
        self.assertEqual((r.returncode, r.out), (0, ".\n"), r.err)

    def test_idle_normal_tier_also_checks_grep_pattern_file(self):
        (self.root / "runs" / "HEAVY_JOB.lock").rename(self.root / "runs" / "HEAVY_JOB.lock.parked")
        for c in ("ps | grep -f %s x" % self.fifo, "ps | egrep -f %s x" % self.fifo, "ps | fgrep --file=%s x" % self.fifo):
            r = self.run_sh(c)
            self.assertEqual(r.returncode, 77, c + r.err)
            self.assertIn("not_a_regular_file", r.err, c)
            self.assertLess(r.elapsed, 8)


class TestV5SameFdRaceMustFix2(V3Case):
    """Review 6 + todo 2: normal-tier cat / head / tail / grep read the SAME open file that was checked. Same swap attack as the review."""

    def setUp(self):
        super().setUp()
        self.set_mem(5000)
        (self.root / "runs").mkdir(parents=True)
        (self.root / "runs" / "HEAVY_JOB.lock").write_text("x")

    def attack(self, name, cmd_fmt, n, label, extra_files=None):
        d = self.files
        target = d / name
        target.write_text("regular content\n")
        alt = d / (name + ".regular_src2")
        alt.write_text("regular content\n")
        lnk = d / (name + ".link_src")
        lnk.symlink_to("/dev/zero")
        res = []
        with RaceSwapper(target, alt, lnk) as sw:
            for _ in range(n):
                r = self.run_sh(cmd_fmt % target, timeout=30)
                res.append((r.returncode, r.out, r.elapsed, r.err))
        codes = [c for c, _, _, _ in res]
        counts = {c: codes.count(c) for c in sorted(set(codes))}
        sys.stderr.write("\n[%s] %d calls, rc counts %s, max out %d bytes, max %.2f s, swaps %d\n" % (
            label, n, counts, max(len(o) for _, o, _, _ in res), max(e for _, _, e, _ in res), sw.n))
        self.assertNotIn(124, codes, "%s: timeout: %s" % (label, counts))
        for c, out, el, err in res:
            self.assertIn(c, (0, 77), "%s: rc %s %s" % (label, c, err))
            if c == 0:
                self.assertEqual(out, "regular content\n", "%s: rc 0 but wrong content (%d bytes)" % (label, len(out)))
            else:
                self.assertEqual(len(out), 0, label)
            self.assertLess(el, 10, label)
        self.assertGreater(sw.n, 10, "swapper did not run")
        self.assertEqual(n, len(res))

    def test_race_head_n3_120(self):
        self.attack("nrace.log", "head -n 3 %s", RACE5_HEAD, "normal head -n 3 nrace.log x120")

    def test_race_cat_dat_60(self):
        self.attack("nrace.dat", "cat %s", RACE5_OTHER, "normal cat nrace.dat x60")

    def test_race_tail_dat_60_never_rc1(self):
        self.attack("nrace2.dat", "tail -n 3 %s", RACE5_OTHER, "normal tail -n 3 nrace2.dat x60")

    def test_race_ps_grep_file_60(self):
        self.attack("nrace3.log", "ps | grep l %s", RACE5_OTHER, "normal ps | grep l nrace3.log x60")

    def test_race_grep_pattern_file_60(self):
        ok = self.files / "ok_for_pat.md"
        ok.write_text("regular content\nsomething else\n")
        d = self.files
        target = d / "nrace4.pat"
        target.write_text("regular content\n")
        alt = d / "nrace4.alt"
        alt.write_text("regular content\n")
        lnk = d / "nrace4.lnk"
        lnk.symlink_to("/dev/zero")
        res = []
        with RaceSwapper(target, alt, lnk) as sw:
            for _ in range(RACE5_OTHER):
                r = self.run_sh("ps | grep -f %s %s" % (target, ok), timeout=30)
                res.append((r.returncode, r.out, r.elapsed, r.err))
        codes = [c for c, _, _, _ in res]
        sys.stderr.write("\n[normal ps | grep -f nrace4.pat ok x60] rc counts %s, max %.2f s, swaps %d\n" % (
            {c: codes.count(c) for c in sorted(set(codes))}, max(e for _, _, e, _ in res), sw.n))
        self.assertNotIn(124, codes)
        for c, out, el, err in res:
            self.assertIn(c, (0, 77), err)
            self.assertEqual(out, "regular content\n" if c == 0 else "")
            self.assertLess(el, 10)

    def test_check_and_read_use_the_same_descriptor_by_construction(self):
        g = GUARD.read_text()
        code = "\n".join(l for l in g.splitlines() if not l.lstrip().startswith("#"))
        for forbidden in ("command cat", "command head", "command tail", "command grep", "normal-check"):
            self.assertNotIn(forbidden, code)
        for needle in ("normal-exec", "subprocess.Popen(", "stdin=fd", "os.fstat(fd)", "O_NONBLOCK"):  # v6: per-file run with the same opened fd as stdin
            self.assertIn(needle, code)

    def test_single_operand_goes_to_stdin_and_grep_keeps_the_file_name_label(self):
        ok = self.files / "lab.md"
        ok.write_text("alpha\nbeta\n")
        r = self.run_sh("ps | grep -H alpha %s" % ok)
        self.assertEqual(r.returncode, 0, r.err)
        self.assertEqual(r.out, "%s:alpha\n" % ok)
        r = self.run_sh("ps | grep -l alpha %s" % ok)
        self.assertEqual((r.returncode, r.out), (0, "%s\n" % ok), r.err)

    def test_several_operands_use_dev_fd_paths_and_still_work(self):
        a = self.files / "a.md"
        b = self.files / "b.md"
        a.write_text("A1\nA2\n")
        b.write_text("B1\nB2\n")
        r = self.run_sh("cat %s %s" % (a, b))
        self.assertEqual((r.returncode, r.out), (0, "A1\nA2\nB1\nB2\n"), r.err)
        r = self.run_sh("ps | grep -h 1 %s %s" % (a, b))
        self.assertEqual((r.returncode, r.out), (0, "A1\nB1\n"), r.err)
        r = self.run_sh("head -n 1 %s %s" % (a, b))
        self.assertEqual(r.returncode, 0, r.err)
        self.assertIn("A1", r.out)
        self.assertIn("B1", r.out)

    def test_symlink_to_regular_file_is_read(self):
        a = self.files / "real.md"
        a.write_text("L1\nL2\n")
        (self.files / "lnk.md").symlink_to(a)
        r = self.run_sh("head -n 1 %s" % (self.files / "lnk.md"))
        self.assertEqual((r.returncode, r.out), (0, "L1\n"), r.err)

    def test_missing_file_reports_the_tool_style_error(self):
        r = self.run_sh("head -n 1 %s" % (self.files / "nope.md"))
        self.assertEqual(r.returncode, 1, r.err)
        self.assertIn("No such file", r.err)
        r = self.run_sh("ps | grep x %s" % (self.files / "nope.md"))
        self.assertEqual(r.returncode, 2, r.err)

    def test_path_qualified_readers_are_refused_while_active_but_not_when_idle(self):
        a = self.files / "p.md"
        a.write_text("P1\n")
        for c in ("/usr/bin/head -n 1 %s" % a, "/bin/cat %s" % a, "ps | /usr/bin/grep P %s" % a):
            r = self.run_sh(c)
            self.assertEqual(r.returncode, 77, c + r.err)
            self.assertIn("use_bare_command_name", r.err, c)
        r = self.run_sh("\\head -n 1 %s" % a)  # backslash only skips aliases; the same-fd function still runs
        self.assertEqual((r.returncode, r.out), (0, "P1\n"), r.err)
        (self.root / "runs" / "HEAVY_JOB.lock").rename(self.root / "runs" / "HEAVY_JOB.lock.parked")
        r = self.run_sh("/usr/bin/head -n 1 %s" % a)
        self.assertEqual((r.returncode, r.out), (0, "P1\n"), r.err)

    def test_truncation_notice_at_8mib(self):
        many = self.files / "many.md"
        many.write_text("0123456789abcdef\n" * 700000)
        r = self.run_sh("head -n 700000 %s" % many)
        self.assertEqual(r.returncode, 0, r.err)
        self.assertEqual(len(r.stdout), 8388608)
        self.assertIn("BSS_NOTE output_truncated", r.err)
        exact = self.files / "exact.md"
        exact.write_text("x" * 8388607 + "\n")
        r = self.run_sh("head -c 8388608 %s" % exact)
        self.assertEqual((r.returncode, len(r.stdout)), (0, 8388608), r.err)
        self.assertNotIn("output_truncated", r.err)

    def test_light_output_cap_also_says_so(self):
        self.set_mem(2800)
        src = helper_source()
        r = subprocess.run(["python3", "-B", "-c", src, "cap", "10"], input=b"x" * 25, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual((r.returncode, r.stdout), (0, b"x" * 10))
        self.assertIn(b"BSS_NOTE output_truncated", r.stderr)
        r = subprocess.run(["python3", "-B", "-c", src, "cap", "10"], input=b"x" * 10, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"x" * 10, b""))


class TestV5HelperDirect(unittest.TestCase):
    """The python helper called directly (no wrapper), active run assumed."""

    def run_helper(self, args, active="1", stdin=b""):
        e = dict(os.environ, BSS_ACTIVE=active, BSS_STRICT="0", BSS_TIER="normal")
        return subprocess.run(["python3", "-B", "-c", helper_source()] + args, env=e, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)

    def test_parse_matrix_refuses_every_form_of_a_fifo_pattern_file(self):
        with tempfile.TemporaryDirectory() as d:
            fifo = os.path.join(d, "f.log")
            os.mkfifo(fifo)
            forms = [["-f", fifo, "x"], ["-f" + fifo, "x"], ["--file=" + fifo, "x"], ["--file", fifo, "x"], ["--exclude-from=" + fifo, "x"],
                     ["--exclude-from", fifo, "x"], ["-vf", fifo, "x"], ["-ivf" + fifo, "x"], ["--exclude-f=" + fifo, "x"],
                     ["-e", "y", "-f", fifo], ["--regexp=y", "--file=" + fifo], ["-A", "2", "-f", fifo, "x"], ["--", "x", fifo]]
            for a in forms:
                r = self.run_helper(["normal-exec", "grep"] + a)
                self.assertEqual(r.returncode, 77, "%s: %s" % (a, r.stderr))
                self.assertIn(b"not_a_regular_file", r.stderr, a)

    def test_regular_pattern_file_forms_run_the_real_grep_on_the_same_file(self):
        with tempfile.TemporaryDirectory() as d:
            pat = os.path.join(d, "pat.md")
            with open(pat, "w") as fh:
                fh.write("b\n")
            for a in (["-f", pat], ["-f" + pat], ["--file=" + pat], ["--file", pat], ["-vf", pat]):
                r = self.run_helper(["normal-exec", "grep"] + a, stdin=b"a\nb\nc\n")
                want = b"a\nc\n" if a[0] == "-vf" else b"b\n"
                self.assertEqual((r.returncode, r.stdout), (0, want), "%s: %s" % (a, r.stderr))

    def test_pattern_given_by_e_makes_every_positional_a_file(self):
        with tempfile.TemporaryDirectory() as d:
            fifo = os.path.join(d, "f.log")
            os.mkfifo(fifo)
            r = self.run_helper(["normal-exec", "grep", "-e", "x", fifo])
            self.assertEqual(r.returncode, 77, r.stderr)
            r = self.run_helper(["normal-exec", "grep", "x", fifo])
            self.assertEqual(r.returncode, 77, r.stderr)

    def test_head_tail_cat_operands(self):
        with tempfile.TemporaryDirectory() as d:
            fifo = os.path.join(d, "f.log")
            os.mkfifo(fifo)
            for tool, a in (("head", ["-n", "3", fifo]), ("head", ["-n3", fifo]), ("head", ["--lines=3", fifo]), ("head", ["--lines", "3", fifo]),
                            ("head", ["-c", "5", "--", fifo]), ("head", ["-3", fifo]), ("tail", ["-n", "+2", fifo]), ("tail", ["-qn", "3", fifo]),
                            ("tail", ["--lines=3", "--", fifo]), ("cat", ["-n", fifo]), ("cat", ["--", fifo]), ("cat", ["-A", "/dev/zero"])):
                r = self.run_helper(["normal-exec", tool] + a)
                self.assertEqual(r.returncode, 77, "%s %s: %s" % (tool, a, r.stderr))


class TestV5OldVersionsUntouched(unittest.TestCase):
    V4 = {"board_ssh_safe_v4.sh": "286f232411d54a0b", "board_ssh_safe_v4_policy.py": "9435d27b3f8c26507277", "board_ssh_safe_v4_guard.sh": "5e5bf7385d55416d",
          "test_board_ssh_safe_v4.py": "a779fd8fac969ae2", "README_board_ssh_safe_v4_addendum_0130.md": "077741fbd10d9bebdf9d",
          "test_results_board_ssh_safe_v4_0132.txt": "97ea3e752928b4b4"}

    def test_v4_files_have_the_reviewed_sha(self):
        for name, prefix in self.V4.items():
            self.assertTrue(sha(HERE / name).startswith(prefix), name)

    def test_v5_references_no_older_version_file(self):
        for p in (SH, GUARD, POLICY):
            t = p.read_text()
            for old in ("board_ssh_safe_v1", "board_ssh_safe_v2", "board_ssh_safe_v3", "board_ssh_safe_v4"):
                self.assertNotIn(old, t.replace("board_ssh_safe_v4 remote", ""), p.name)

    def test_v5_policy_classifies_like_v4(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("p4", str(HERE / "board_ssh_safe_v4_policy.py"))
        p4 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(p4)
        for c in ("free -m", "ps | grep x", "cat /proc/meminfo", "tail -n 3 a.log", "head -n 3 a.md", "ls /tmp", "python3 x.py", "cat a.csv", "grep -f x y"):
            self.assertEqual(P.classify(c), p4.classify(c), c)


# =====================================================================================================================
# New in v6 — one group per point of GrokBot 李雅英's 2026-12-12 03:59 review of v5. Fake meminfo; fake ssh; nothing touches the board.
# Signer: GrokBot ALife (Andreeva), written 2026-12-12 04:45 Asia/Taipei.
# Output of v6 is compared with the plain tool run directly (same platform), i.e. what v1 produced; stderr of the direct tool is compared too
# when the tool itself reports an error.
# =====================================================================================================================
V1_SH = HERE / "board_ssh_safe_v1.sh"


class TestV6Base(V3Case):
    def setUp(self):
        super().setUp()
        self.set_mem(5000)
        d = self.files
        (d / "a.log").write_text("a\nb\nneedle\n")
        (d / "b.log").write_text("needle x\nzz\n")
        (d / "c.log").write_text("nothing here\n")
        (d / "pat.txt").write_text("a\nneedle\nzz\n")
        (d / "dd").mkdir()
        (d / "dd" / "f.txt").write_text("needle in d\n")
        (d / "dd" / "sub").mkdir()
        (d / "dd" / "sub" / "g.txt").write_text("needle in sub\n")
        (d / "lst").write_bytes(b"a.log\0b.log\0")
        h1 = hashlib.sha256((d / "a.log").read_bytes()).hexdigest()
        h2 = hashlib.sha256((d / "b.log").read_bytes()).hexdigest()
        (d / "sums").write_text("%s  a.log\n%s  b.log\n" % (h1, h2))
        (d / "fifo").parent.mkdir(exist_ok=True)
        os.mkfifo(str(d / "fifo"))

    def direct(self, cmd):
        r = subprocess.run(["bash", "-c", cmd], cwd=str(self.files), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

    def wrapped(self, cmd, active=False):
        import shlex
        full = "cd %s && %s" % (shlex.quote(str(self.files)), cmd)
        r = self.run_sh(full, active=active, timeout=40)
        return r

    def same_as_direct(self, cmd, active=False, check_err=True):
        rc, out, err = self.direct(cmd)
        r = self.wrapped(cmd, active=active)
        if active and r.returncode == 77 and "not_whitelisted" in r.err:
            return r  # active tier whitelist refuses this command form (same as v1..v5); nothing to compare
        self.assertEqual(r.returncode, rc, "%s: rc v6=%s direct=%s stderr=%s" % (cmd, r.returncode, rc, r.err))
        self.assertEqual(r.out, out, "%s: stdout differs\nv6=%r\ndirect=%r" % (cmd, r.out, out))
        self.assertNotIn("/dev/fd/", r.out, cmd)
        if check_err and err:
            got = "\n".join(l for l in r.err.splitlines() if "BSS_" not in l and "oom_score_adj" not in l and "stat:" not in l and "usage: stat" not in l and "integer expression" not in l)
            norm = lambda s: s.replace(": open: ", ": ").replace("cannot open ", "").replace("'", "")
            self.assertEqual(norm(got.strip()), norm(err.strip()), "%s: stderr differs" % cmd)
        return r


class TestV6Fix1MultiFileNames(TestV6Base):
    """Fix 1: several files -> headers / file names are the original paths, never /dev/fd/N."""

    def test_head_tail_multi_file_headers_are_original_paths(self):
        for active in (False, True):
            for c in ("head a.log b.log", "tail a.log b.log", "head -n 2 a.log b.log c.log", "tail -n 1 c.log b.log a.log", "head -n 1 a.log b.log"):
                if active and c in ("head a.log b.log", "tail a.log b.log"):
                    continue  # active tier: plain head/tail without -n is not whitelisted (same as v1..v5)
                r = self.same_as_direct(c, active=active)
                if r.out:
                    self.assertIn("==> ", r.out, c)

    def test_grep_l_c_H_multi_file_print_original_names(self):
        for c in ("grep -l needle a.log b.log", "grep -c needle a.log b.log c.log", "grep -H needle a.log b.log", "grep -Hn needle a.log b.log",
                  "grep needle a.log b.log", "grep -n needle a.log b.log", "grep -L needle a.log b.log c.log", "grep -l needle a.log",
                  "ps | grep -l needle a.log b.log", "ps | grep -c needle a.log b.log", "grep -f pat.txt a.log b.log", "grep -f pat.txt -l a.log b.log",
                  "grep -f pat.txt -c a.log b.log", "grep -f pat.txt -H a.log b.log"):
            self.same_as_direct(c)
            if not c.startswith("grep"):
                self.same_as_direct(c, active=True)

    def test_cat_numbering_multi_file_matches_plain_cat(self):
        for c in ("cat -n a.log b.log", "cat -b a.log b.log", "cat a.log b.log"):
            self.same_as_direct(c)
            self.same_as_direct(c, active=True)

    def test_wc_and_sha256sum_multi_file_match_plain_tools(self):
        for c in ("wc a.log b.log", "wc -l a.log b.log", "wc -c a.log", "wc -l a.log", "sha256sum a.log b.log", "sha256sum -c sums"):
            self.same_as_direct(c)
            self.same_as_direct(c, active=True)


class TestV6Fix2GrepRecursiveDirectory(TestV6Base):
    """Fix 2: idle `grep -r PATTERN DIR` searches DIR (the directory operand is passed on by its original path), not the cwd."""

    def test_idle_grep_recursive_directory_searches_that_directory(self):
        for c in ("grep -rn needle dd", "grep -rl needle dd", "grep -r needle dd/sub", "grep -rh needle dd/", "grep -rc needle dd", "grep -rH needle dd",
                  "grep -rl needle dd a.log", "grep -rn needle dd a.log", "grep -R needle dd", "grep -r needle dd missing", "grep -rn needle missing dd"):
            self.same_as_direct(c)

    def test_idle_grep_recursive_does_not_fall_back_to_cwd(self):
        r = self.wrapped("grep -rl needle dd")
        self.assertEqual(r.returncode, 0, r.err)
        self.assertNotIn("a.log", r.out)
        self.assertNotIn("./", r.out)
        self.assertIn("dd/", r.out)


class TestV6Fix3MissingFileAmongSeveral(TestV6Base):
    """Fix 3: one missing file among several: the existing files are still printed, the missing one is reported, rc equals the plain tool."""

    def test_missing_file_among_several_keeps_the_other_contents(self):
        for c in ("cat a.log missing b.log", "cat -n a.log missing b.log", "head -n 2 a.log missing b.log", "tail -n 1 missing a.log b.log",
                  "head -n 1 missing a.log", "grep needle missing a.log", "grep -c needle a.log missing b.log", "grep -l needle a.log b.log missing",
                  "grep -H needle missing a.log b.log", "wc -l a.log missing b.log", "sha256sum missing a.log", "cat missing", "grep needle missing"):
            self.same_as_direct(c)
        for c in ("cat a.log missing b.log", "cat -n a.log missing b.log", "head -n 2 a.log missing b.log", "wc -l a.log missing b.log", "sha256sum missing a.log"):
            self.same_as_direct(c, active=True)
        r = self.wrapped("cat a.log missing b.log")
        self.assertIn("needle", r.out)
        self.assertIn("zz", r.out)


class TestV6Fix4WcSha256sumSpecialFiles(TestV6Base):
    """Fix 4: wc (incl. --files0-from) and sha256sum (incl. files listed by -c) on a FIFO or /dev/zero -> rc 77 quickly, no timeout."""

    def check77(self, cmd, active):
        r = self.wrapped(cmd, active=active)
        self.assertEqual(r.returncode, 77, "%s active=%s rc=%s err=%s" % (cmd, active, r.returncode, r.err))
        self.assertLess(r.elapsed, 15, cmd)
        self.assertIn("BSS_REFUSED", r.err, cmd)

    def test_wc_fifo_and_dev_zero_refused(self):
        for active in (False, True):
            for c in ("wc fifo", "wc -l fifo", "wc -c /dev/zero", "wc a.log fifo", "wc /dev/zero a.log"):
                self.check77(c, active)

    def test_wc_files0_from_fifo_or_listing_fifo_refused(self):
        (self.files / "lst_fifo").write_bytes(b"fifo\0")
        (self.files / "lst_zero").write_bytes(b"/dev/zero\0a.log\0")
        for active in (False, True):
            for c in ("wc --files0-from=fifo", "wc --files0-from=lst_fifo", "wc --files0-from=lst_zero"):
                r = self.wrapped(c, active=active)
                if sys.platform == "darwin" and r.returncode != 77:
                    self.fail("%s rc=%s err=%s" % (c, r.returncode, r.err))
                self.assertEqual(r.returncode, 77, "%s rc=%s err=%s" % (c, r.returncode, r.err))
                self.assertLess(r.elapsed, 15, c)

    def test_sha256sum_fifo_and_dev_zero_refused(self):
        h = "0" * 64
        (self.files / "sums_fifo").write_text("%s  fifo\n" % h)
        (self.files / "sums_zero").write_text("%s  a.log\n%s  /dev/zero\n" % (h, h))
        for active in (False, True):
            for c in ("sha256sum fifo", "sha256sum /dev/zero", "sha256sum a.log fifo", "sha256sum -c fifo", "sha256sum -c sums_fifo", "sha256sum -c sums_zero"):
                self.check77(c, active)

    def test_regular_files_still_work_for_wc_and_sha256sum(self):
        for c in ("wc -l a.log", "sha256sum a.log", "sha256sum -c sums"):
            self.same_as_direct(c)


class TestV6FilesAndVersions(unittest.TestCase):
    def test_v6_meta_and_names(self):
        self.assertTrue(SH.name.endswith("v7.sh"))  # v7: this copied v6 test now checks the v7 entry

    def test_v5_files_have_the_reviewed_sha(self):
        exp = {"board_ssh_safe_v5.sh": "27b73b20", "board_ssh_safe_v5_policy.py": "69242f71", "board_ssh_safe_v5_guard.sh": "2bf63e7d",
               "test_board_ssh_safe_v5.py": "d6bfee02"}
        for name, pre in exp.items():
            self.assertTrue(sha(HERE / name).startswith(pre), name)



# =====================================================================================================================================
# New in v7 — one group per point of GrokBot 李雅英's 2026-12-12 08:22 review of v6 (signer GrokBot ALife (Andreeva); written 2026-12-12 09:14
# Asia/Taipei). Fake meminfo; fake ssh that runs the remote command locally; nothing touches the board. Each v1-parity test runs the SAME
# command through board_ssh_safe_v1.sh and board_ssh_safe_v7.sh and compares rc, stdout and stderr (BSS_META lines removed).
# =====================================================================================================================================
import ctypes
import resource
import shlex as _shlex
import time as _time

SH1 = HERE / "board_ssh_safe_v1.sh"
LINUX = sys.platform.startswith("linux")


class V7Base(V3Case):
    def setUp(self):
        super().setUp()
        self.set_mem(5000)
        d = self.files
        (d / "f1.log").write_text("l1\nneedle one\nl3\n")
        (d / "f2.log").write_text("needle two\nz\n")
        (d / "f4.txt").write_bytes(b"no newline")
        (d / "sub").mkdir()
        (d / "sub" / "s.log").write_text("needle sub\n")
        (d / "list").write_bytes(b"f1.log\0f2.log\0")
        (d / "other.log").write_text("needle in cwd only\n")

    def run_sh(self, cmd, active=False, env=None, extra=(), timeout=40, sh=None, cwd=None):
        """v7 groups: the remote command runs in cwd (default: the fixture dir), so no 'cd X &&' prefix is needed (cd is not on the
        read-only whitelist, so with a prefix every active-state command would only test the whitelist refusal)."""
        t0 = time.time()
        r = subprocess.run([str(sh or SH), "--caller", "v7-test"] + list(extra) + ["--", cmd], env=self.env(active, env), stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout, cwd=str(cwd or self.files))
        r.elapsed = time.time() - t0
        r.out = r.stdout.decode("utf-8", "replace")
        r.err = r.stderr.decode("utf-8", "replace")
        return r

    def both(self, cmd, active=False):
        out = []
        for sh in (SH1, SH):
            r = self.run_sh(cmd, active=active, timeout=60, sh=sh)
            # Mac only: v1's guard calls Linux-only 'stat -c' and /proc/$$/oom_score_adj; those platform lines are dropped (same filter as v6 tests)
            err = "\n".join(l for l in r.err.splitlines() if not l.startswith("BSS_META") and "oom_score_adj" not in l
                             and "stat: illegal option" not in l and "usage: stat" not in l and "integer expression expected" not in l)
            out.append((r.returncode, r.out, err))
        return out

    def assert_v1_parity(self, cmd, active=False):
        v1, v7 = self.both(cmd, active=active)
        self.assertEqual(v7, v1, "%s (active=%s)\nv1=%r\nv7=%r" % (cmd, active, v1, v7))
        self.assertNotIn("/dev/fd/", v7[1] + v7[2], cmd)
        self.assertNotIn("bss7_", v7[1] + v7[2], cmd)
        return v7


class TestV7Item1LightCatMissing(V7Base):
    """review point 1: light tier 'cat A missing B' prints A and B like v1, reports the error, rc 1."""

    def test_light_cat_missing_middle_and_first(self):
        for cmd in ("cat f1.log nonexist.log f2.log", "cat nonexist.log f1.log", "cat nonexist.log"):
            v = P.classify(cmd)
            self.assertTrue(v["light"], cmd)
            r = self.assert_v1_parity(cmd)
            self.assertEqual(r[0], 1, cmd)
        r = self.assert_v1_parity("cat f1.log nonexist.log f2.log")
        self.assertEqual(r[1], "l1\nneedle one\nl3\nneedle two\nz\n")
        self.assertIn("nonexist.log: No such file or directory", r[2])

    def test_light_meta_says_light(self):
        r = self.run_sh("cat f1.log nonexist.log f2.log", timeout=60)
        self.assertEqual(r.returncode, 1)
        self.assertIn("tier=light", self.meta())

    def test_light_tail_missing_rc_like_v1(self):
        v1, v7 = self.both("tail -n 1 nonexist.log")
        self.assertEqual(v7[0], v1[0])
        self.assertEqual(v7[1], v1[1])
        if LINUX:
            self.assertEqual(v7[2], v1[2])


class DirSwapper:
    """swaps the path DIR between a real directory and a symlink -> FIFO or /dev/zero with an atomic exchange
    (Linux renameat2(RENAME_EXCHANGE), macOS renamex_np(RENAME_SWAP)) in a separate process."""
    CODE = r'''
import ctypes, os, sys, time
a, b, stop = sys.argv[1], sys.argv[2], sys.argv[3]
libc = ctypes.CDLL(None, use_errno=True)
n = 0
if sys.platform.startswith("linux"):
    f = libc.renameat2
    f.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    swap = lambda: f(-100, a.encode(), -100, b.encode(), 2)
else:
    f = libc.renamex_np
    f.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
    swap = lambda: f(a.encode(), b.encode(), 2)
while not os.path.exists(stop):
    if swap() == 0:
        n += 1
print(n)
'''

    def __init__(self, a, b, stop):
        self.stop = stop
        self.p = subprocess.Popen([sys.executable, "-B", "-c", self.CODE, a, b, stop], stdout=subprocess.PIPE, universal_newlines=True)

    def finish(self):
        Path(self.stop).write_text("x")
        out, _ = self.p.communicate(timeout=30)
        return int(out.strip() or 0)


class TestV7Item2DirectoryOperandRace(V7Base):
    """review point 2: a directory operand of grep is opened once (fstat + reads through the same fd). 200 runs per target while
    another process swaps the directory with a symlink -> FIFO / /dev/zero: hangs (rc 124 or wall-clock timeout) must be 0."""
    RUNS_PER_TARGET = 200

    def race(self, target_kind):
        d = self.files / ("race_" + target_kind)
        d.mkdir()
        real = d / "DIR"
        real.mkdir()
        (real / "x.txt").write_text("l1\nl2\n")
        (d / "other.txt").write_text("l9\n")
        if target_kind == "fifo":
            fifo = d / "the_fifo"
            os.mkfifo(str(fifo))
            os.symlink(str(fifo), str(d / "ALT"))
        else:
            os.symlink("/dev/zero", str(d / "ALT"))
        sw = DirSwapper(str(real), str(d / "ALT"), str(d / "STOP"))
        cmds = [("grep l DIR", False), ("grep -r l DIR", False), ("grep -c l DIR other.txt", False),
                ("ps | grep l DIR", True), ("ps | grep -c l DIR other.txt", True)]
        hangs, rcs, n = 0, {}, 0
        env = {"BSS_TIMEOUT_NORMAL_IDLE": "8", "BSS_TIMEOUT_NORMAL_ACTIVE": "8"}
        try:
            for k in range(self.RUNS_PER_TARGET):
                cmd, active = cmds[k % len(cmds)]
                try:
                    r = self.run_sh(cmd, active=active, env=env, timeout=30, cwd=d)
                    rc = r.returncode
                    self.assertLess(len(r.out), 65536, cmd)
                except subprocess.TimeoutExpired:
                    rc = "wallclock_timeout"
                if rc in (124, "wallclock_timeout"):
                    hangs += 1
                rcs[(cmd, rc)] = rcs.get((cmd, rc), 0) + 1
                n += 1
        finally:
            swaps = sw.finish()
        sys.stderr.write("\n[v7 dir race %s] runs=%d swaps=%d hangs=%d rc=%s\n" % (target_kind, n, swaps, hangs, sorted(rcs.items(), key=str)))
        self.assertGreater(swaps, 0)
        self.assertEqual(n, self.RUNS_PER_TARGET)
        self.assertEqual(hangs, 0, rcs)

    def test_dir_swap_with_fifo_200(self):
        self.race("fifo")

    def test_dir_swap_with_dev_zero_200(self):
        self.race("devzero")


class TestV7Item3DirectoriesRecurse(V7Base):
    """review point 3: 'grep -d recurse PATTERN FILE' searches FILE (never the cwd), like v1."""

    def test_d_recurse_file_operand(self):
        for cmd in ("true; grep -d recurse needle f1.log", "true; grep --directories=recurse needle f1.log",
                    "true; grep -d recurse -n needle f1.log f2.log", "true; grep -d recurse needle sub"):
            r = self.assert_v1_parity(cmd)
            self.assertNotIn("in cwd only", r[1], cmd)
        r = self.assert_v1_parity("true; grep -d recurse needle f1.log")
        if LINUX:  # GNU grep: no file name for a single file operand; BSD grep (Mac) prints it, and v7 then matches v1 there
            self.assertEqual(r[1], "needle one\n")

    def test_d_skip_and_read(self):
        for cmd in ("true; grep -d skip needle sub f1.log", "true; grep -d read needle sub f1.log"):
            self.assert_v1_parity(cmd)


class TestV7Item4StreamingMemory(V7Base):
    """review point 4: grep that shows file names streams its output (bounded buffer) and cuts it at 8 MiB with a BSS_NOTE.
    A 1.5 GB input whose output would be > 1.5 GB: the largest descendant (helper, grep, bash) must stay below 64 MiB RSS."""
    BIG = 1536 * 1024 * 1024

    @classmethod
    def setUpClass(cls):
        cls.bigdir = tempfile.mkdtemp(prefix="bss7_big_")
        cls.big = os.path.join(cls.bigdir, "big.log")
        chunk = (b"0123456789abcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789abcdefghijklmnopqrstuvwxyz012345\n") * 8192
        with open(cls.big, "wb") as f:
            left = cls.BIG
            while left > 0:
                f.write(chunk[:left])
                left -= len(chunk)
        with open(os.path.join(cls.bigdir, "small.log"), "w") as f:
            f.write("a\nb\n")

    @classmethod
    def tearDownClass(cls):
        import shutil
        shutil.rmtree(cls.bigdir, ignore_errors=True)

    MEASURE = r'''
import os, resource, subprocess, sys, json
r = subprocess.run(sys.argv[2:], env=json.loads(sys.argv[1]), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=900)
ru = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
mib = ru / 1024.0 if sys.platform.startswith("linux") else ru / 1048576.0
print(json.dumps({"rc": r.returncode, "out_len": len(r.stdout), "out_head": r.stdout[:200].decode("utf-8", "replace"),
                  "err": r.stderr.decode("utf-8", "replace")[-2000:], "maxrss_mib": mib}))
'''

    def measure(self, cmd, active=False):
        e = dict(os.environ)
        e = self.env(active)
        full = "cd %s && %s" % (_shlex.quote(self.bigdir), cmd)
        r = subprocess.run([sys.executable, "-B", "-c", self.MEASURE, json.dumps(e), str(SH), "--caller", "v7-mem", "--", full],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=1000)
        res = json.loads(r.stdout)
        sys.stderr.write("\n[v7 mem] %s active=%s -> rc=%s out=%d maxrss=%.1f MiB\n" % (cmd, active, res["rc"], res["out_len"], res["maxrss_mib"]))
        return res

    def test_grep_H_15GB_streams_and_truncates(self):
        res = self.measure("true; grep -H . big.log")
        self.assertEqual(res["rc"], 0)
        self.assertEqual(res["out_len"], 8388608)
        self.assertTrue(res["out_head"].startswith("big.log:0123"), res["out_head"])
        self.assertIn("BSS_NOTE output_truncated", res["err"])
        self.assertLess(res["maxrss_mib"], 64.0)

    def test_grep_multi_file_15GB_streams_and_truncates(self):
        res = self.measure("true; grep -n . small.log big.log")
        self.assertEqual(res["rc"], 0)
        self.assertEqual(res["out_len"], 8388608)
        self.assertTrue(res["out_head"].startswith("small.log:1:a\nsmall.log:2:b\nbig.log:1:"), res["out_head"])
        self.assertIn("BSS_NOTE output_truncated", res["err"])
        self.assertLess(res["maxrss_mib"], 64.0)

    def test_grep_c_and_l_on_15GB_small_memory(self):
        res = self.measure("true; grep -c . big.log small.log")
        self.assertEqual(res["rc"], 0)
        self.assertLess(res["maxrss_mib"], 64.0)
        self.assertIn("small.log:2", res["out_head"])
        res = self.measure("true; grep -l 012345 small.log big.log")
        self.assertEqual(res["rc"], 0)
        self.assertEqual(res["out_head"], "big.log\n")
        self.assertLess(res["maxrss_mib"], 64.0)


class TestV7Item5V1Parity(V7Base):
    """review point 5: every listed difference from v1, run through v1 and v7 on the same platform (normal tier forced by 'true;' when
    idle, 'echo ==X==;' while a run is active)."""

    def test_wc_column_width(self):
        for c in ("wc f1.log f2.log", "wc -l f1.log", "wc -l f1.log f2.log", "wc sub", "wc f4.txt", "wc -c f1.log sub f2.log", "wc -l f1.log -"):
            self.assert_v1_parity("true; " + c)
            self.assert_v1_parity("echo ==X==; " + c, active=True)

    def test_sha256sum_tag_and_escape(self):
        (self.files / "b\\s.log").write_text("x\n")
        for c in ("sha256sum --tag f1.log", "sha256sum --tag f1.log f2.log", "sha256sum f1.log f2.log", "sha256sum 'b\\s.log'",
                  "sha256sum --tag 'b\\s.log'", "sha256sum f1.log nonexist.log"):
            self.assert_v1_parity("true; " + c)

    def test_head_tail_v_one_header(self):
        for c in ("head -v -n1 f1.log", "tail -v -n1 f1.log", "head -n1 f1.log f2.log", "tail -n1 f1.log f2.log", "head -q -n1 f1.log f2.log",
                  "head -n1 f1.log nonexist.log f2.log"):
            self.assert_v1_parity("true; " + c)
            self.assert_v1_parity("echo ==X==; " + c, active=True)
        if LINUX:
            for c in ("head -zv f1.log f2.log", "tail -zv -n1 f1.log f2.log", "tail -n 0 f1.log f2.log", "tail -3 f1.log f2.log"):
                self.assert_v1_parity("true; " + c)

    def test_grep_context_separator_between_files(self):
        for c in ("grep -A1 needle f1.log f2.log", "grep -B1 -A1 needle f1.log f2.log", "grep -C1 -n needle f1.log f2.log"):
            r = self.assert_v1_parity("true; " + c)
            self.assertIn("--\n", r[1], c)
            self.assert_v1_parity("ps | " + c, active=True)

    def test_grep_q_missing_file_rc(self):
        for c in ("grep -q needle nonexist.log f1.log", "grep -q needle f1.log nonexist.log", "grep -s needle nonexist.log f1.log",
                  "grep -qs nomatch nonexist.log f1.log"):
            self.assert_v1_parity("true; " + c)
        r = self.assert_v1_parity("true; grep -q needle nonexist.log f1.log")
        self.assertEqual(r[0], 0)

    def test_cat_n_without_final_newline(self):
        for c in ("cat -n f4.txt f1.log", "cat -b f4.txt f1.log", "cat -n f1.log f4.txt f2.log", "cat -sn f1.log f2.log"):
            self.assert_v1_parity("true; " + c)
            self.assert_v1_parity("echo ==X==; " + c, active=True)

    def test_wc_total(self):
        for c in ("wc --total=only f1.log f2.log", "wc --total=always f1.log", "wc --total=never f1.log f2.log", "wc --total=auto f1.log f2.log"):
            self.assert_v1_parity("true; " + c)

    def test_wc_files0_from_with_extra_operand(self):
        for c in ("wc --files0-from=list f1.log", "wc --files0-from=list", "wc -l --files0-from=list", "wc --files0-from=nonexist.list"):
            self.assert_v1_parity("true; " + c)
        if LINUX:
            v1, v7 = self.both("true; wc --files0-from=list f1.log")
            self.assertEqual(v7[0], 1)

    def test_other_names_and_labels(self):
        for c in ("grep --label=X needle f1.log f2.log", "grep -l needle f1.log f2.log nonexist.log", "grep -c needle f1.log f2.log",
                  "grep -H needle f1.log", "grep -Z -l needle f1.log f2.log", "grep -n needle f1.log f2.log", "grep -L needle f1.log f4.txt",
                  "grep -r --include=*.log needle f1.log f2.log", "grep --exclude=f1.log needle f1.log f2.log", "cat sub"):
            self.assert_v1_parity("true; " + c)
        if LINUX:
            for c in ("grep -r needle sub", "grep -r needle sub/", "grep -rl needle sub f1.log", "grep -rc needle sub", "grep needle sub",
                      "grep -rh needle sub", "grep -r --exclude-dir=sub needle ."):
                self.assert_v1_parity("true; " + c)


class TestV7Item6PolicyQuotedPipe(unittest.TestCase):
    """review point 6: '|python' inside a quoted grep pattern is not a pipe into an interpreter; real pipes still are."""
    REPLAY = "ps -eo pid,stat,etime,args | grep -E 'run8A_waiter|run8B_waiter|observe_waiter|chain|python|engine' | grep -v grep"

    def test_quoted_pattern_not_blocked(self):
        for c in (self.REPLAY, 'ps -ef | grep -E "a|chain|python|engine"', "grep 'a|bash' f.log", 'grep -E "x|sh" f.log',
                  "cat a.log | grep -E '(x|python3)'", "ps | grep 'a | python'"):
            self.assertNotIn("pipe into shell or interpreter", P.classify(c)["encoding_block"], c)

    def test_real_pipes_still_blocked(self):
        for c in ("echo ls | sh", 'ls | "python3"', "ps | nice -n 5 bash", "ps|python", "cat a | env X=1 sh", "ps | p\"y\"thon", "ps |& bash",
                  "ps | /bin/sh", "echo x | timeout 5 sh", "ps | grep 'x' | python3", "ps | grep \"a|b\" | bash", "echo 'x' | 'sh'",
                  "ps | grep 'unbalanced | sh"):
            self.assertIn("pipe into shell or interpreter", P.classify(c)["encoding_block"], c)

    def test_v1_v7_whitelist_unchanged_for_replay(self):
        v = P.classify(self.REPLAY)
        self.assertEqual(v["encoding_block"], [])
        self.assertIn("python", v["denied_tokens"])  # unchanged: the token rule still refuses it while a run is active


class TestV7OldVersionsUntouched(unittest.TestCase):
    EXPECT = {
        "board_ssh_safe_v1.sh": "9011bb918a2abfb7178c01330e64c39869c4fe2e6cbc04621f4d77b2a56a4ab4",
        "board_ssh_safe_v1_policy.py": "f14c46085cf79a88fcc5b3d674e291aa72e898573a62ca1ededbfc4606a1eb26",
        "board_ssh_safe_v1_guard.sh": "b871e4e107b2e9a48dcc27501e05e07691c58c18c40968190fb6011bc4b45501",
        "board_ssh_safe_v5.sh": "27b73b20531a855b446a4dc9358ca99b785338ad34ed65ad7c547c4ca6bc761f",
        "board_ssh_safe_v6.sh": "229f53342d6b2748c5856a896536375c156fda112833e4e3f00eb89922c0e67a",
        "board_ssh_safe_v6_policy.py": "6f71589d7865bd3c03f64e5a8b14076c9a97d2721271dc00ffb4ba156fd34a01",
        "board_ssh_safe_v6_guard.sh": "cc3de56a9057dc7ddb67a5bde3b4db468a5635f562d2f3ea336f0d166ec2de39",
        "test_board_ssh_safe_v6.py": "c4fd0c29ea8e7818aec6032e46e1909d8ca2562415f4d0c82801ec470815cff2",
    }

    def test_old_files_have_the_reviewed_sha(self):
        for name, exp in self.EXPECT.items():
            self.assertEqual(sha(HERE / name), exp, name)

    def test_v7_files_reference_only_v7(self):
        self.assertIn("board_ssh_safe_v7_guard.sh", SH.read_text())
        self.assertIn("board_ssh_safe_v7_policy.py", SH.read_text())
        self.assertNotIn("board_ssh_safe_v6_guard.sh", SH.read_text())


class TestV7TransportSize(V3Case):
    """v7 found while testing: guard + policy travel base64-encoded inside ONE ssh command argument (Linux MAX_ARG_STRLEN 131072).
    v7 removed the v6 per-file runners it no longer calls and the entry refuses (rc 77) a command that would push the argument over the limit."""

    def test_guard_and_policy_leave_room_for_commands(self):
        g = len(base64.b64encode(GUARD.read_bytes()))
        p = len(base64.b64encode(POLICY.read_bytes()))
        sys.stderr.write("\n[v7 transport] guard_b64=%d policy_b64=%d sum=%d limit=126976\n" % (g, p, g + p))
        self.assertLess(g + p + 12000, 126976)

    def test_too_long_command_is_refused_not_e2big(self):
        self.set_mem(5000)
        r = self.run_sh("echo " + "x" * 30000)
        self.assertEqual(r.returncode, 77, r.err)
        self.assertIn("transport_too_long", r.err)
        r = self.run_sh("echo " + "y" * 4000)
        self.assertEqual(r.returncode, 0, r.err)
        self.assertEqual(r.out, "y" * 4000 + "\n")

if __name__ == "__main__":
    unittest.main()
