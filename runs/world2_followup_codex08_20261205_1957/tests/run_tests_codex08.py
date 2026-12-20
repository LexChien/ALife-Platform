import subprocess, sys, time, json, hashlib
from pathlib import Path
REAL = Path.home() / "Documents/ALife-Platform"
sys.path.insert(0, str(REAL))
from world2.lock import HeavyJobLock
F = REAL / Path(open("/tmp/andreeva_followup_dir").read().strip())
out = F / "tests"
lock = HeavyJobLock(REAL / "runs/HEAVY_JOB.lock", "andreeva_codex08_tests")
lock.acquire()
summary = {"started_local": time.strftime("%Y-%m-%d %H:%M:%S %z"), "runs": []}
try:
    for name, args in (("full_test_world2", ["-m", "unittest", "discover", "-v", "-s", "tests", "-p", "test_world2*.py"]),
                       ("viewer_only", ["-m", "unittest", "-v", "tests.test_world2_viewer", "tests.test_world2_viewer_integrity"]),
                       ("death_readers_only", ["-m", "unittest", "-v", "tests.test_world2_artificial_death_readers", "tests.test_world2_artificial_death"])):
        t0 = time.monotonic()
        p = subprocess.run([str(REAL / ".venv/bin/python"), *args], cwd=REAL, capture_output=True, text=True)
        (out / f"{name}.stdout.txt").write_text(p.stdout)
        (out / f"{name}.stderr.txt").write_text(p.stderr)
        tail = [l for l in p.stderr.splitlines() if l.startswith(("Ran ", "OK", "FAILED"))]
        summary["runs"].append({"name": name, "cmd": ".venv/bin/python " + " ".join(args), "rc": p.returncode,
                                "wall_s": round(time.monotonic() - t0, 2), "result": tail,
                                "stderr_sha256": hashlib.sha256(p.stderr.encode()).hexdigest()})
finally:
    lock.release()
summary["finished_local"] = time.strftime("%Y-%m-%d %H:%M:%S %z")
(out / "summary.json").write_text(json.dumps(summary, indent=1))
print(json.dumps(summary, indent=1))
