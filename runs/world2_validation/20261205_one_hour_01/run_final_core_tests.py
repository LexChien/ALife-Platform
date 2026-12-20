#!/usr/bin/env python3
"""Run frozen-source core regression on the board after the live core seals.

This tests small fixtures; it never resumes or changes the measured run.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parents[3]
RUN = ROOT / 'runs/world2/20261205_0358_live_530c07fe'
OUTPUT = Path(__file__).resolve().parent / 'final_core_tests'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources():
    paths = list((ROOT / 'world2').glob('*.py')) + list((ROOT / 'tests').glob('test_world2_core*.py'))
    return {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(paths)}


def main():
    if platform.system() != 'Linux' or platform.machine() not in ('aarch64', 'arm64'):
        raise RuntimeError('board only')
    if (ROOT / 'runs/HEAVY_JOB.lock').exists():
        raise RuntimeError('heavy core still locked; do not run overlapping regression')
    seal = json.loads((RUN / 'sealed/SEALED_MANIFEST.json').read_text())
    snapshot = json.loads((RUN / 'sealed/state/latest.json').read_text())
    if seal['run_id'] != RUN.name or snapshot['status'] != 'STOPPED':
        raise RuntimeError('terminal sealed run required')
    manifest = json.loads((RUN / 'sealed/manifest.json').read_text())
    before = sources()
    if before != manifest['source_hashes']:
        raise RuntimeError('current sources differ from the measured frozen core')
    OUTPUT.mkdir(exist_ok=False)
    command = [str(ROOT / '.venv/bin/python'), '-B', '-m', 'unittest', 'discover',
               '-s', 'tests', '-p', 'test_world2_core*.py', '-v']
    started = datetime.now(timezone.utc).isoformat()
    start = time.monotonic()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True)
    wall = time.monotonic() - start
    for name, data in (('stdout.log', result.stdout), ('stderr.log', result.stderr)):
        with (OUTPUT / name).open('xb') as f:
            f.write(data)
    after = sources()
    output = result.stderr.decode('utf-8', errors='replace')
    count = re.search(r'Ran (\d+) tests? in ([0-9.]+)s', output)
    skip = re.search(r'skipped=(\d+)', output)
    tests = int(count[1]) if count else None
    skipped = int(skip[1]) if skip else 0
    passed = result.returncode == 0 and tests == 83 and skipped == 0 and before == after
    report = {'schema_version': 'world2.frozen_core_regression.v1',
              'status': 'PASS' if passed else 'FAIL', 'scope': 'FROZEN_CORE_UNIT_FIXTURES_ONLY',
              'scientific_status': 'UNASSESSED', 'started_at_utc': started,
              'finished_at_utc': datetime.now(timezone.utc).isoformat(), 'wall_s': wall,
              'command': command, 'exit_code': result.returncode, 'tests': tests,
              'expected_tests': 83, 'skipped': skipped, 'source_stable': before == after,
              'source_hashes': before, 'measured_run_id': RUN.name,
              'measured_source_digest': manifest['source_digest'],
              'runner_sha256': sha(Path(__file__)),
              'stdout_sha256': sha(OUTPUT / 'stdout.log'), 'stderr_sha256': sha(OUTPUT / 'stderr.log'),
              'no_core_resume_or_run_data_changes': True}
    with (OUTPUT / 'result.json').open('x') as f:
        f.write(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: report[k] for k in ('status', 'tests', 'skipped', 'exit_code', 'source_stable', 'wall_s')}))
    return 0 if passed else 2


if __name__ == '__main__':
    raise SystemExit(main())
