#!/usr/bin/env python3
"""Independent raw-sample check of the pre-run one-hour monitoring criteria.

Prepared during the run; this is verification code, not a new acceptance gate.
No core imports/control and no live-run reads. Invoke only after monitor ends.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path


def unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('duplicate JSON key: ' + key)
        out[key] = value
    return out


def finite(value):
    if type(value) is float and not math.isfinite(value):
        raise ValueError('nonfinite JSON value')
    if isinstance(value, dict):
        for item in value.values():
            finite(item)
    elif isinstance(value, list):
        for item in value:
            finite(item)
    return value


def parse(raw):
    def reject(value):
        raise ValueError('nonfinite JSON constant: ' + value)
    return finite(json.loads(raw, object_pairs_hook=unique, parse_constant=reject))


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def verify(attempt, criteria_path):
    criteria = parse(criteria_path.read_bytes())
    result_path = attempt / 'monitor_result.json'
    result = parse(result_path.read_bytes())
    if result['status'] == 'RUNNING':
        raise ValueError('monitor is still active; refuse premature verification')
    errors = []
    def check(condition, message):
        if not condition:
            errors.append(message)
    check(result['status'] == 'COMPLETE_MONITORING_ONLY', 'monitor did not report full completion')
    budgets = criteria['budgets']
    check(result['budgets'] == budgets, 'monitor budgets differ from pre-run criteria')
    check(result['monitor_source_sha256'] == sha(attempt / 'monitor.py'), 'monitor source hash differs')
    previous = first = last = None
    n = 0
    max_gap = rss_peak = hwm_peak = run_peak = 0
    min_mem = min_disk = math.inf
    digest = hashlib.sha256()
    with (attempt / 'resources.jsonl').open('rb') as stream:
        for raw in stream:
            digest.update(raw)
            if not raw.endswith(b'\n'):
                raise ValueError('incomplete raw resource line')
            row = parse(raw)
            check(row['sample'] == n, f'sample {n}: noncontiguous sample index')
            check(not row['errors'], f'sample {n}: sample errors')
            check(not row['budget_violations'], f'sample {n}: reported budget violations')
            if first is None:
                first = row
            check(abs(row['elapsed_s'] - (row['monotonic_s'] - first['monotonic_s'])) <= 1e-6,
                  f'sample {n}: elapsed clock disagrees')
            proc, mem, disk, snap = (row[k] for k in ('process', 'memory', 'filesystem', 'snapshot'))
            if not all(isinstance(x, dict) for x in (proc, mem, disk, snap)):
                raise ValueError(f'sample {n}: missing measured component')
            check(proc['start_time_ticks'] == result['core_identity']['start_time_ticks'],
                  f'sample {n}: core identity differs')
            check(proc['state'] not in ('Z', 'X'), f'sample {n}: core already exited')
            check(snap['run_id'] == result['run_id'], f'sample {n}: run identity differs')
            check(snap['status'] == 'RUNNING', f'sample {n}: snapshot was not RUNNING')
            check(snap['finite_json_numbers'] is True, f'sample {n}: finite snapshot not established')
            rss_peak = max(rss_peak, proc['VmRSS_bytes'])
            hwm_peak = max(hwm_peak, proc['VmHWM_bytes'])
            min_mem = min(min_mem, mem['MemAvailable_bytes'])
            min_disk = min(min_disk, disk['disk_free_bytes'])
            if row['run_disk_usage'] is not None:
                run_peak = max(run_peak, row['run_disk_usage']['bytes'])
            if previous is not None:
                gap = row['monotonic_s'] - previous['monotonic_s']
                check(gap > 0, f'sample {n}: monotonic time regressed')
                max_gap = max(max_gap, gap)
                check(snap['tick'] >= previous['snapshot']['tick'], f'sample {n}: tick regressed')
                check(snap['commit_seq'] >= previous['snapshot']['commit_seq'], f'sample {n}: commit regressed')
            previous = last = row
            n += 1
    if n < 2:
        raise ValueError('too few samples for a monitoring interval')
    span = last['monotonic_s'] - first['monotonic_s']
    check(span >= criteria['required_monitor_monotonic_span_s'], 'raw monotonic span is below 3600 s')
    check(max_gap <= criteria['sample_gap_diagnostic_max_s'], 'sample gap exceeds frozen diagnostic threshold')
    check(last['snapshot']['tick'] > first['snapshot']['tick'], 'no positive tick progress')
    check(rss_peak <= budgets['rss_limit_bytes'], 'measured RSS exceeds budget')
    check(hwm_peak <= budgets['rss_limit_bytes'], 'measured HWM exceeds budget')
    check(min_mem >= budgets['min_mem_available_bytes'], 'available memory fell below frozen floor')
    check(min_disk >= budgets['min_disk_free_bytes'], 'free disk fell below frozen floor')
    check(run_peak <= budgets['disk_limit_bytes'], 'sampled run storage exceeds budget')
    check(result['samples'] == n, 'summary sample count differs from raw evidence')
    check(result['actual_monotonic_sample_span_s'] == span, 'summary interval differs from raw evidence')
    check(result['resources_sha256'] == digest.hexdigest(), 'summary raw-evidence SHA differs')
    for field, value in (('process_rss_bytes', rss_peak), ('process_hwm_bytes', hwm_peak),
                         ('sample_gap_s', max_gap)):
        check(result[field]['max'] == value, f'summary {field} maximum differs')
    check(result['memory_available_bytes']['min'] == min_mem, 'summary memory minimum differs')
    check(result['end_reason'] == 'requested_monitor_window_complete', 'monitor ended for another reason')
    telemetry = result['commit_telemetry']
    check(not telemetry['errors'] and telemetry['missing_observed_commit_rows'] == 0,
          'postcommit timing audit is incomplete; not an atomic metric')
    return {'schema_version': 'world2.independent_monitor_review.v1',
            'created_at_utc': datetime.now(timezone.utc).isoformat(),
            'code_prepared_during_run': True, 'criteria': str(criteria_path),
            'criteria_sha256': sha(criteria_path), 'monitor_result_sha256': sha(result_path),
            'resources_sha256': digest.hexdigest(), 'checker_sha256': sha(Path(__file__)),
            'run_id': result['run_id'], 'status': 'VERIFIED_MONITORING_ONLY' if not errors else 'FAIL',
            'errors': errors, 'samples': n, 'actual_monotonic_span_s': span,
            'sample_gap_max_s': max_gap, 'rss_peak_bytes': rss_peak, 'hwm_peak_bytes': hwm_peak,
            'memory_available_min_bytes': min_mem, 'disk_free_min_bytes': min_disk,
            'sampled_run_disk_peak_bytes': run_peak,
            'tick_first': first['snapshot']['tick'], 'tick_last': last['snapshot']['tick'],
            'first_sample_utc': first['utc'], 'last_sample_utc': last['utc'],
            'scope': 'Raw monitoring evidence only; whole-process/sealing peak, sealed integrity, UI/FPS and biology are separate checks',
            'scientific_status': 'UNASSESSED', 'complete_D0_D1_release': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--attempt-dir', type=Path, required=True)
    p.add_argument('--criteria-file', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    report = verify(args.attempt_dir, args.criteria_file)
    with args.output.open('x') as f:
        f.write(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    print(json.dumps(report, ensure_ascii=False))
    return 0 if not report['errors'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
