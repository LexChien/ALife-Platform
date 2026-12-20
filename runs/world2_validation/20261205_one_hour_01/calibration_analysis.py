#!/usr/bin/env python3
"""Read-only descriptive CAL analysis of a quiescent world2 sealed export.

No simulator import, fitting feedback, seed choice or biological acceptance.
The fixed [6300, 36000] s window was defined while the run was in progress:
IN_RUN_DEFINED_DESCRIPTIVE, never a preregistered validation gate.
"""
from __future__ import annotations

import argparse
import collections
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import statistics
import sys

WINDOW_S = (6300.0, 36000.0)
REFERENCE_S = 6300.0
MAX_LINE_BYTES = 8 * 1024 * 1024


class AnalysisError(ValueError):
    pass


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise AnalysisError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_constant(value):
    raise AnalysisError(f"nonfinite JSON constant: {value}")


def parse_json(data, label):
    try:
        return json.loads(data, object_pairs_hook=_unique, parse_constant=_reject_constant)
    except (UnicodeError, json.JSONDecodeError, TypeError) as exc:
        raise AnalysisError(f"invalid complete JSON in {label}: {exc}") from exc


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode()


def sha_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def integer(value, name, minimum=0):
    if type(value) is not int or value < minimum:
        raise AnalysisError(f"{name} must be integer >= {minimum}")
    return value


def finite(value, name):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise AnalysisError(f"{name} must be finite")
    return float(value)


def safe_file(root, relative):
    if not isinstance(relative, str) or not relative or "\\" in relative:
        raise AnalysisError("invalid sealed relative path")
    parts = PurePosixPath(relative).parts
    if PurePosixPath(relative).is_absolute() or any(p in (".", "..") for p in parts):
        raise AnalysisError(f"unsafe sealed relative path: {relative}")
    path = root
    for part in parts:
        path = path / part
        if path.is_symlink():
            raise AnalysisError(f"symlink forbidden in sealed input: {relative}")
    if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        raise AnalysisError(f"missing or out-of-root sealed input: {relative}")
    return path


def verify_seal(root):
    seal = parse_json(safe_file(root, "SEALED_MANIFEST.json").read_bytes(), "SEALED_MANIFEST.json")
    if not isinstance(seal, dict) or seal.get("schema_version") != "world2.sealed.v1":
        raise AnalysisError("unsupported sealed manifest schema")
    files = seal.get("files")
    if not isinstance(files, list) or not files:
        raise AnalysisError("empty/missing sealed file manifest")
    verified = {}
    for entry in files:
        if not isinstance(entry, dict) or set(entry) != {"path", "sha256"}:
            raise AnalysisError("invalid sealed file record")
        relative, digest = entry["path"], entry["sha256"]
        if relative in verified:
            raise AnalysisError(f"duplicate sealed path: {relative}")
        path = safe_file(root, relative)
        if sha_file(path) != digest:
            raise AnalysisError(f"sealed SHA256 mismatch: {relative}")
        verified[relative] = digest
    for required in ("manifest.json", "state/latest.json", "projection/index.json"):
        if required not in verified:
            raise AnalysisError(f"required file absent from seal: {required}")
    manifest = parse_json(safe_file(root, "manifest.json").read_bytes(), "manifest.json")
    snapshot = parse_json(safe_file(root, "state/latest.json").read_bytes(), "state/latest.json")
    index = parse_json(safe_file(root, "projection/index.json").read_bytes(), "projection/index.json")
    run_id = seal.get("run_id")
    if not isinstance(run_id, str) or not run_id:
        raise AnalysisError("missing sealed run_id")
    for name, document in (("manifest", manifest), ("state", snapshot), ("index", index)):
        if not isinstance(document, dict) or document.get("run_id") != run_id:
            raise AnalysisError(f"{name} run_id disagrees with sealed run")
    head = integer(seal.get("commit_seq"), "seal.commit_seq")
    last_event = integer(seal.get("last_event_seq"), "seal.last_event_seq")
    integer(snapshot.get("commit_seq"), "state.commit_seq")
    integer(snapshot.get("seq"), "state.seq")
    integer(snapshot.get("last_event_seq"), "state.last_event_seq")
    integer(index.get("committed_through_commit_seq"), "index.committed_through_commit_seq")
    integer(index.get("last_event_seq"), "index.last_event_seq")
    if (snapshot.get("commit_seq") != head or snapshot.get("seq") != head or
            index.get("committed_through_commit_seq") != head):
        raise AnalysisError("sealed snapshot/index commit watermarks disagree")
    if snapshot.get("last_event_seq") != last_event or index.get("last_event_seq") != last_event:
        raise AnalysisError("sealed snapshot/index event watermarks disagree")
    digest = seal.get("state_hash")
    if (not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)
            or snapshot.get("state_hash") != digest):
        raise AnalysisError("sealed/state scientific hashes disagree")
    for name, document in (("manifest", manifest), ("index", index)):
        if "state_hash" in document and document["state_hash"] != digest:
            raise AnalysisError(f"optional {name}.state_hash disagrees")
    if manifest.get("profile_id") != "syn3a_sat_cal_v1" or snapshot.get("profile_id") != manifest["profile_id"]:
        raise AnalysisError("analysis supports only the declared syn3a_sat_cal_v1 CAL profile")
    if manifest.get("coupling_status") != "uncoupled_saturating" or snapshot.get("coupling_status") != "uncoupled_saturating":
        raise AnalysisError("quantitative nutrient coupling is outside this analysis scope")
    if manifest.get("scientific_status") != "UNASSESSED" or snapshot.get("scientific_status") != "UNASSESSED":
        raise AnalysisError("unexpected scientific acceptance claim in CAL source")
    config = manifest.get("config", {})
    tick_seconds = finite(config.get("tick_seconds"), "config.tick_seconds")
    if tick_seconds != 10.0 or snapshot.get("tick_seconds") != tick_seconds:
        raise AnalysisError("expected frozen 10 second population sampling")
    if hashlib.sha256(canonical(config)).hexdigest() != manifest.get("config_hash"):
        raise AnalysisError("manifest config hash does not match frozen config")
    if config.get("life", {}).get("doubling_time_s") != REFERENCE_S:
        raise AnalysisError("unexpected calibration input")
    return seal, manifest, snapshot, index, verified


def indexed_rows(root, index, verified, kind, diagnostics):
    """Read only indexed complete visible rows, without globbing history.

    Identical adjacent duplicate sequence IDs are deduplicated. A conflicting
    duplicate, sequence regression/gap, invalid complete row or watermark
    inconsistency is an error. An incomplete visible tail is never parsed.
    """
    segments = index.get(kind + "_segments")
    if not isinstance(segments, list) or not segments:
        raise AnalysisError(f"missing {kind} index")
    sequence_key = "commit_seq" if kind == "metrics" else "event_seq"
    expected = 0 if kind == "metrics" else 1
    previous, previous_commit = None, None
    seen, paths = {}, set()
    diagnostics[kind] = {"complete_rows": 0, "unique_rows": 0, "identical_duplicates": 0,
                         "incomplete_visible_tail_bytes_ignored": 0}
    stats = diagnostics[kind]
    for segment in segments:
        if not isinstance(segment, dict):
            raise AnalysisError(f"invalid {kind} segment")
        relative = segment.get("path")
        if not isinstance(relative, str) or relative in paths or relative not in verified:
            raise AnalysisError(f"unsealed/duplicate {kind} segment path")
        paths.add(relative)
        path = safe_file(root, relative)
        visible = integer(segment.get("visible_bytes"), f"{relative}.visible_bytes")
        if visible > path.stat().st_size:
            raise AnalysisError(f"visible bytes exceed segment size: {relative}")
        if segment.get("sealed") is not True or segment.get("sha256") != verified[relative]:
            raise AnalysisError(f"index segment is not sealed with its declared SHA: {relative}")
        first_seq = last_seq = first_commit = last_commit = None
        with path.open("rb") as stream:
            remaining = visible
            line_no = 0
            while remaining:
                line = stream.readline(min(remaining, MAX_LINE_BYTES + 1))
                if not line:
                    raise AnalysisError(f"premature EOF: {relative}")
                remaining -= len(line)
                line_no += 1
                if len(line) > MAX_LINE_BYTES:
                    raise AnalysisError(f"JSONL row exceeds engineering read bound: {relative}:{line_no}")
                if not line.endswith(b"\n"):
                    if remaining:
                        raise AnalysisError(f"invalid oversized/incomplete line: {relative}:{line_no}")
                    stats["incomplete_visible_tail_bytes_ignored"] += len(line)
                    break
                row = parse_json(line, f"{relative}:{line_no}")
                if not isinstance(row, dict) or row.get("run_id") != index["run_id"]:
                    raise AnalysisError(f"wrong run or invalid row: {relative}:{line_no}")
                seq = integer(row.get(sequence_key), sequence_key, 0 if kind == "metrics" else 1)
                commit = integer(row.get("commit_seq"), "row.commit_seq")
                if commit > index["committed_through_commit_seq"]:
                    raise AnalysisError("row exceeds committed visible head")
                if previous is not None and (seq < previous or commit < previous_commit):
                    raise AnalysisError(f"regressing {kind} sequence")
                body_digest = hashlib.sha256(canonical(row)).hexdigest()
                if seq in seen and seen[seq] != body_digest:
                    raise AnalysisError(f"conflicting duplicate {kind} {seq}")
                if first_seq is None:
                    first_seq, first_commit = seq, commit
                last_seq, last_commit = seq, commit
                stats["complete_rows"] += 1
                previous, previous_commit = seq, commit
                if seq in seen:
                    stats["identical_duplicates"] += 1
                    continue
                if seq != expected:
                    raise AnalysisError(f"missing {kind} sequence: expected {expected}, got {seq}")
                seen[seq] = body_digest
                expected += 1
                stats["unique_rows"] += 1
                yield row
        if (segment.get("first_commit_seq") != first_commit or
                segment.get("last_commit_seq") != last_commit):
            raise AnalysisError(f"segment commit bounds disagree: {relative}")
        if kind == "events" and (segment.get("first_event_seq") != first_seq or
                                 segment.get("last_event_seq") != last_seq):
            raise AnalysisError(f"segment event bounds disagree: {relative}")
    final_expected = index["committed_through_commit_seq"] if kind == "metrics" else index["last_event_seq"]
    if (previous if previous is not None else (-1 if kind == "metrics" else 0)) != final_expected:
        raise AnalysisError(f"{kind} rows do not reach the sealed watermark")


def population_fit(points):
    selected = [(t, count) for t, count in points if WINDOW_S[0] <= t <= WINDOW_S[1] and count > 0]
    result = {
        "estimator": "OLS(log(alive) ~ sim_time_s)", "n": len(selected),
        "requested_window_s": list(WINDOW_S),
        "observed_fit_window_s": [selected[0][0], selected[-1][0]] if selected else None,
        "window_definition": "IN_RUN_DEFINED_DESCRIPTIVE", "preregistered_gate": False,
        "slope_per_s": None, "intercept_log_count": None, "r_squared": None,
        "doubling_time_s": None, "doubling_time_min": None,
        "reference_s": REFERENCE_S, "reference_observable": "Breuer 2019 Fig14 population DNA fluorescence",
        "model_observable": "simulated living individual count; not equivalent to DNA fluorescence",
        "observable_equivalence_established": False, "ci": None, "tolerance": None,
        "status": "INSUFFICIENT_POINTS", "scientific_status": "UNASSESSED",
    }
    if len(selected) < 2:
        return result
    xs, ys = zip(*[(t, math.log(count)) for t, count in selected])
    xm, ym = math.fsum(xs) / len(xs), math.fsum(ys) / len(ys)
    sxx = math.fsum((x - xm) ** 2 for x in xs)
    if sxx == 0:
        result["status"] = "NO_TIME_VARIATION"
        return result
    slope = math.fsum((x - xm) * (y - ym) for x, y in zip(xs, ys)) / sxx
    intercept = ym - slope * xm
    sst = math.fsum((y - ym) ** 2 for y in ys)
    sse = math.fsum((y - (intercept + slope * x)) ** 2 for x, y in zip(xs, ys))
    result.update(slope_per_s=slope, intercept_log_count=intercept,
                  r_squared=(1 - sse / sst) if sst else None,
                  status="DESCRIPTIVE_ESTIMATE" if slope > 0 else "NONPOSITIVE_SLOPE")
    if slope > 0:
        tau = math.log(2) / slope
        result.update(doubling_time_s=tau, doubling_time_min=tau / 60,
                      estimate_minus_cal_reference_s=tau - REFERENCE_S)
    return result


def cycle_summary(events, commit_times, tick_seconds):
    founders, births, divided, retired = set(), {}, set(), set()
    values, residuals = [], []
    missing_payload_age, excluded_founder_divisions = 0, 0
    event_types = collections.Counter()
    max_offset_error = 0.0
    previous_time = -math.inf
    for event in events:
        ident, kind = event.get("id"), event.get("type")
        if not isinstance(ident, str) or not ident or not isinstance(kind, str):
            raise AnalysisError("event lacks an individual ID/type")
        when = finite(event.get("sim_time_s"), "event.sim_time_s")
        tick = integer(event.get("tick"), "event.tick")
        commit = event["commit_seq"]
        if commit not in commit_times or commit_times[commit] != (tick, tick * tick_seconds):
            raise AnalysisError("event tick disagrees with its committed metric")
        if when < previous_time or when > tick * tick_seconds or when < 0:
            raise AnalysisError("event time regressed or exceeds its committed clock")
        previous_time = when
        payload = event.get("payload")
        if not isinstance(payload, dict):
            raise AnalysisError("event payload must be a dict")
        if ident in retired:
            raise AnalysisError("individual receives events after division retirement")
        event_types[kind] += 1
        if "offset_s" in payload:
            offset = finite(payload["offset_s"], "event.offset_s")
            if not 0 <= offset <= tick_seconds or tick == 0:
                raise AnalysisError("invalid within-step event offset")
            expected = (tick - 1) * tick_seconds + offset
            max_offset_error = max(max_offset_error, abs(when - expected))
            if when != expected:
                raise AnalysisError("event time does not equal macrostep start + offset")
        elif kind != "founder":
            raise AnalysisError("life event lacks explicit within-step offset")
        if kind == "founder":
            if when != 0 or ident in founders or ident in births or event.get("parent_id") is not None:
                raise AnalysisError("invalid/duplicate founder event")
            founders.add(ident)
        elif kind == "daughter_birth":
            if ident in births or ident in founders or not isinstance(event.get("parent_id"), str):
                raise AnalysisError("invalid/duplicate daughter birth")
            births[ident] = when
        elif kind == "division":
            if ident in divided:
                raise AnalysisError("duplicate individual division")
            divided.add(ident)
            if ident in births:
                duration = when - births[ident]
                if duration <= 0:
                    raise AnalysisError("nonpositive complete cycle duration")
                values.append(duration)
                if "division_age_s" in payload:
                    residuals.append(finite(payload["division_age_s"], "division_age_s") - duration)
                else:
                    missing_payload_age += 1
            elif ident in founders:
                excluded_founder_divisions += 1
            else:
                raise AnalysisError("division without an observed founder or daughter birth")
        elif kind == "division_parent_retired":
            if ident not in divided:
                raise AnalysisError("parent retirement without preceding division")
            retired.add(ident)
        else:
            raise AnalysisError(f"unsupported/GAP life event: {kind}")
    if retired != divided:
        raise AnalysisError("division and parent retirement identities disagree")
    if event_types["daughter_birth"] != 2 * event_types["division"]:
        raise AnalysisError("binary division daughter count mismatch")
    mean = statistics.fmean(values) if values else None
    sd = statistics.stdev(values) if len(values) > 1 else None
    return {
        "estimator": "actual division.sim_time_s minus actual daughter_birth.sim_time_s",
        "n": len(values), "mean_s": mean, "median_s": statistics.median(values) if values else None,
        "sample_sd_s": sd, "cv": sd / mean if sd is not None and mean else None,
        "min_s": min(values) if values else None, "max_s": max(values) if values else None,
        "excluded_founder_divisions_left_truncated": excluded_founder_divisions,
        "founders_not_divided_before_seal": len(founders - divided),
        "daughter_cycles_right_censored": len(set(births) - divided),
        "payload_age_diagnostic_only": {"n": len(residuals), "missing": missing_payload_age,
            "max_absolute_residual_s": max(map(abs, residuals)) if residuals else None,
            "mean_residual_s": statistics.fmean(residuals) if residuals else None},
        "event_type_counts": dict(event_types), "within_step_time_max_error_s": max_offset_error,
        "cv_is_experimental_P04_measurement": False,
        "ci": None, "ci_reason": "single run with related descendants; no independent sampling unit plan",
        "tolerance": None, "scientific_status": "UNASSESSED",
    }


def analyze(sealed_dir):
    seal, manifest, snapshot, index, verified = verify_seal(sealed_dir)
    diagnostics, points, commits, ticks = {}, [], {}, {}
    latest_metric = None
    previous_tick = -1
    for metric in indexed_rows(sealed_dir, index, verified, "metrics", diagnostics):
        tick = integer(metric.get("tick"), "metric.tick")
        when = finite(metric.get("sim_time_s"), "metric.sim_time_s")
        if when != tick * 10.0 or tick < previous_tick:
            raise AnalysisError("population metric clock disagrees with frozen 10 s sampling")
        previous_tick = tick
        alive = integer(metric.get("alive"), "metric.alive")
        commits[metric["commit_seq"]] = (tick, when)
        if metric.get("status") == "RUNNING":
            signature = (when, alive, metric.get("state_hash"))
            if tick in ticks and ticks[tick] != signature:
                raise AnalysisError("conflicting RUNNING observations for one population tick")
            if tick not in ticks:
                ticks[tick] = signature
                points.append((when, alive))
        latest_metric = metric
    if latest_metric is None or latest_metric.get("state_hash") != seal["state_hash"]:
        raise AnalysisError("last metric does not identify the sealed scientific head")
    if latest_metric["tick"] != snapshot.get("tick") or latest_metric["sim_time_s"] != snapshot.get("sim_time_s"):
        raise AnalysisError("last metric clock disagrees with snapshot")
    for key, count in snapshot.get("counts", {}).items():
        if latest_metric.get(key) != count:
            raise AnalysisError(f"last metric/snapshot count mismatch: {key}")
    cycles = cycle_summary(indexed_rows(sealed_dir, index, verified, "events", diagnostics), commits, 10.0)
    output = {
        "schema_version": "world2.calibration_descriptive.v1", "run_id": seal["run_id"],
        "sealed_commit_seq": seal["commit_seq"], "last_event_seq": seal["last_event_seq"],
        "state_hash": seal["state_hash"], "source_digest": manifest.get("source_digest"),
        "config_hash": manifest.get("config_hash"), "analysis_source_sha256": sha_file(Path(__file__).resolve()),
        "created_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "scientific_status": "UNASSESSED", "tolerance": None, "ci": None,
        "scope": {"classification": "CAL_OUTPUT_DESCRIPTION_NOT_INDEPENDENT_VALIDATION",
            "window_definition": "IN_RUN_DEFINED_DESCRIPTIVE", "preregistered_gate": False,
            "seed_selection_or_parameter_tuning": False,
            "reference": "Breuer 2019 Fig14, population DNA fluorescence, 105 min; no published single-cell CV",
            "calibration_input_s": REFERENCE_S,
            "limitation": "105 min is the model CAL input; neither agreement nor model CV provides biological validation"},
        "data_integrity": {"verified_sealed_files": len(verified), "watermarks_coherent": True,
            "hash_comparison": "SEALED_MANIFEST.state_hash equals state/latest.state_hash and final metric.state_hash",
            "index_hash_note": "index binds commit/event watermarks; no separate state_hash field is required by world2.v1",
            "streams": diagnostics},
        "timing": {"tick_seconds": 10, "population_sampling_s": 10,
            "event_time_policy": "macrostep_start + within_step_offset_s; not rounded to 10 seconds",
            "sealed_sim_time_s": snapshot["sim_time_s"], "unique_running_ticks": len(ticks)},
        "population_doubling": population_fit(points), "complete_daughter_cycles": cycles,
    }
    return output


def markdown(report):
    fit, cycles = report["population_doubling"], report["complete_daughter_cycles"]
    return (
        "# CAL 輸出描述／Descriptive CAL output\n\n"
        f"Run: {report['run_id']}；commit {report['sealed_commit_seq']}；state hash {report['state_hash']}\n\n"
        "ZH：這是單一 run 的描述性分析，不是獨立生物學驗證。6300 秒（105 分鐘）是模型 CAL 輸入；"
        "時窗在執行中指定，標為 IN_RUN_DEFINED_DESCRIPTIVE，不冒稱事前註冊 gate。沒有調參或挑選 seed。\n\n"
        "EN: This describes one run, with no independent biological acceptance. The 105-minute reference is a CAL input. "
        "The window was defined during the run, not preregistered; no parameter tuning or seed selection occurred.\n\n"
        f"- 族群／Population OLS: n={fit['n']}; requested window={fit['requested_window_s']} s; "
        f"observed window={fit['observed_fit_window_s']} s; slope={fit['slope_per_s']} s^-1; "
        f"doubling={fit['doubling_time_s']} s ({fit['doubling_time_min']} min); R²={fit['r_squared']}.\n"
        "- 觀測量界線／Observable boundary: Breuer Fig14 measures population DNA fluorescence; "
        "this estimate uses living individual count. Their equivalence has not been established.\n"
        f"- 完整子代週期／Complete daughter cycles: n={cycles['n']}; mean={cycles['mean_s']} s; "
        f"median={cycles['median_s']} s; sample SD={cycles['sample_sd_s']} s; CV={cycles['cv']}; "
        f"min/max={cycles['min_s']}/{cycles['max_s']} s.\n"
        f"- 排除／Exclusions: founder divisions={cycles['excluded_founder_divisions_left_truncated']} (left truncation); "
        f"right-censored daughters={cycles['daughter_cycles_right_censored']}. "
        "Cycle time is recomputed from birth/division event times; payload age is diagnostic only.\n"
        "- CV 界線／CV boundary: the model CV is not an experimental P04 CV or a pass criterion.\n"
        "- 時間／Time: populations sampled every 10 s; events retain their within-step offsets, without 10 s rounding.\n"
        "- CI=null; tolerance=null; scientific_status=UNASSESSED. Single run and related descendants "
        "do not supply independent samples for a confidence interval. 單一 run 與親緣個體不提供獨立取樣，故不編信賴區間。\n\n"
        f"逐檔校驗／Per-file verification: {report['data_integrity']['verified_sealed_files']} sealed files; "
        "manifest/state/index run and commit/event watermarks checked. Invalid complete JSONL, regressions, "
        "conflicting duplicates and missing sequences are errors. Details are in calibration_report.json.\n"
    )


def write_reports(output_dir, report):
    output_dir.mkdir(parents=True, exist_ok=True)
    targets = (output_dir / "calibration_report.json", output_dir / "calibration_report.md")
    if any(os.path.lexists(path) for path in targets):
        raise AnalysisError("report already exists; exclusive creation refuses overwrite")
    payloads = (json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False).encode() + b"\n",
                markdown(report).encode())
    opened = []
    try:
        for path in targets:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            opened.append((path, fd))
    except BaseException:
        for path, fd in opened:
            os.close(fd)
            path.unlink()  # only this call's newly reserved, still-empty staging file
        raise
    try:
        for (_, fd), payload in zip(opened, payloads):
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        directory_fd = os.open(output_dir, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except BaseException:
        # Keep any written evidence on failure; never overwrite it on a retry.
        raise
    return targets


def self_test():
    """Synthetic, no simulator import, active-data read or result production."""
    import tempfile
    import unittest

    class SyntheticTests(unittest.TestCase):
        def test_population_ols_known_synthetic_exponential_and_fixed_window(self):
            points = [(6000, 999999), (6300, 2.0), (12600, 4.0), (18900, 8.0), (40000, 999999)]
            result = population_fit(points)
            self.assertEqual(result["n"], 3)
            self.assertAlmostEqual(result["doubling_time_s"], 6300)
            self.assertAlmostEqual(result["r_squared"], 1)
            self.assertFalse(result["preregistered_gate"])
            self.assertEqual(result["scientific_status"], "UNASSESSED")

        def test_zero_slope_and_empty_window_are_descriptive_not_green(self):
            self.assertEqual(population_fit([(6300, 3), (6400, 3)])["status"], "NONPOSITIVE_SLOPE")
            self.assertIsNone(population_fit([(6300, 0), (6400, 0)])["doubling_time_s"])

        def _stream(self, root, raw, *, head=1, last=1):
            path = root / "metrics.jsonl"
            path.write_bytes(raw)
            index = {"run_id": "synthetic", "committed_through_commit_seq": head, "last_event_seq": 0,
                     "metrics_segments": [{"path": path.name, "visible_bytes": len(raw), "sealed": True,
                         "sha256": sha_file(path), "first_commit_seq": 0, "last_commit_seq": last}]}
            return index, {path.name: sha_file(path)}

        def test_visible_complete_rows_identical_duplicates_and_incomplete_tail(self):
            first = canonical({"run_id": "synthetic", "commit_seq": 0}) + b"\n"
            second = canonical({"run_id": "synthetic", "commit_seq": 1}) + b"\n"
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                index, verified = self._stream(root, first + first + second + b'{"partial":')
                stats = {}
                rows = list(indexed_rows(root, index, verified, "metrics", stats))
                self.assertEqual([r["commit_seq"] for r in rows], [0, 1])
                self.assertEqual(stats["metrics"]["identical_duplicates"], 1)
                self.assertGreater(stats["metrics"]["incomplete_visible_tail_bytes_ignored"], 0)

        def test_complete_cycle_uses_actual_event_times_not_payload_age_or_founder_age(self):
            def event(kind, ident, commit, tick, when, parent=None, age=None):
                payload = {} if kind == "founder" else {"offset_s": when - (tick - 1) * 10}
                if age is not None:
                    payload["division_age_s"] = age
                return {"type": kind, "id": ident, "parent_id": parent, "commit_seq": commit,
                        "tick": tick, "sim_time_s": when, "payload": payload}
            events = [event("founder", "F", 0, 0, 0),
                      event("division", "F", 1, 1, 2.5, age=6300),
                      event("division_parent_retired", "F", 1, 1, 2.5),
                      event("daughter_birth", "D1", 1, 1, 2.5, parent="F"),
                      event("daughter_birth", "D2", 1, 1, 2.5, parent="F"),
                      event("division", "D1", 2, 2, 15.125, parent="F", age=999),
                      event("division_parent_retired", "D1", 2, 2, 15.125, parent="F"),
                      event("daughter_birth", "G1", 2, 2, 15.125, parent="D1"),
                      event("daughter_birth", "G2", 2, 2, 15.125, parent="D1")]
            summary = cycle_summary(events, {0: (0, 0), 1: (1, 10), 2: (2, 20)}, 10)
            self.assertEqual(summary["n"], 1)
            self.assertEqual(summary["mean_s"], 12.625)
            self.assertEqual(summary["excluded_founder_divisions_left_truncated"], 1)
            self.assertEqual(summary["daughter_cycles_right_censored"], 3)
            self.assertEqual(summary["payload_age_diagnostic_only"]["max_absolute_residual_s"], 986.375)
            self.assertIsNone(summary["sample_sd_s"])
            self.assertIsNone(summary["ci"])
            self.assertFalse(summary["cv_is_experimental_P04_measurement"])
            events[-1]["sim_time_s"] += 0.01
            with self.assertRaises(AnalysisError):
                cycle_summary(events, {0: (0, 0), 1: (1, 10), 2: (2, 20)}, 10)

        def test_hidden_bytes_beyond_index_visibility_are_never_parsed(self):
            first = canonical({"run_id": "synthetic", "commit_seq": 0}) + b"\n"
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                index, verified = self._stream(root, first + b"{bad complete hidden line}\n", head=0, last=0)
                index["metrics_segments"][0]["visible_bytes"] = len(first)
                self.assertEqual(len(list(indexed_rows(root, index, verified, "metrics", {}))), 1)

        def test_invalid_complete_conflicting_duplicate_regression_and_gap_are_errors(self):
            first = canonical({"run_id": "synthetic", "commit_seq": 0}) + b"\n"
            second = canonical({"run_id": "synthetic", "commit_seq": 1}) + b"\n"
            bad_cases = [first + b"{bad}\n", first + canonical({"run_id": "synthetic", "commit_seq": 0, "x": 2}) + b"\n",
                         first + second + first, first + canonical({"run_id": "synthetic", "commit_seq": 2}) + b"\n"]
            for raw in bad_cases:
                with self.subTest(raw=raw), tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    index, verified = self._stream(root, raw)
                    with self.assertRaises(AnalysisError):
                        list(indexed_rows(root, index, verified, "metrics", {}))

        def test_path_traversal_and_nonfinite_or_duplicate_json_are_errors(self):
            with tempfile.TemporaryDirectory() as directory:
                for name in ("../other", "/etc/passwd", "a\\b"):
                    with self.assertRaises(AnalysisError):
                        safe_file(Path(directory), name)
            for raw in (b'{"x":NaN}', b'{"x":1,"x":2}'):
                with self.assertRaises(AnalysisError):
                    parse_json(raw, "synthetic")

    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SyntheticTests))
    return 0 if result.wasSuccessful() else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sealed-dir", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        if args.sealed_dir or args.output_dir:
            parser.error("--self-test does not read a run or produce reports")
        return self_test()
    if not args.sealed_dir or not args.output_dir or not args.sealed_dir.is_absolute() or not args.output_dir.is_absolute():
        parser.error("--sealed-dir ABS and --output-dir ABS are required")
    sealed = args.sealed_dir.resolve(strict=True)
    output = args.output_dir.resolve()
    if args.sealed_dir.is_symlink() or output.is_relative_to(sealed.parent):
        parser.error("input must not be a symlink; output must be outside the source run")
    try:
        report = analyze(sealed)
        targets = write_reports(output, report)
    except (AnalysisError, OSError, KeyError, TypeError) as exc:
        print(f"CAL_ANALYSIS_ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"run_id": report["run_id"], "scientific_status": "UNASSESSED",
                      "outputs": [str(path) for path in targets]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
