#!/usr/bin/env python3
"""Read-only board resource observer; no world2 imports, RNG, or core control.

Only this script's directory receives resources.jsonl and monitor_result.json.
The measured run directory and /proc/corePID are read-only. A complete hour is
measured between actual monotonic sample timestamps, never inferred from an
exit code. COMPLETE_MONITORING_ONLY does not certify UI/FPS or model biology.
"""
import argparse
import hashlib
import json
import math
import os
import signal
import stat
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

INTERVAL_S = 1.0
ONE_HOUR_S = 3600.0
GAP_DIAGNOSTIC_S = 2.0
MAX_SNAPSHOT_BYTES = 32 * 1024 * 1024
SAFETY_REASONS = {"rss_limit", "run_disk_limit", "available_memory_floor", "free_disk_floor",
                  "population_cap", "clock_int64_limit", "initial_array_allocation_floor",
                  "initial_available_memory_floor"}


def utc_now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def reject_constant(value):
    raise ValueError("nonfinite JSON constant: " + value)


def read_json(path, limit=MAX_SNAPSHOT_BYTES):
    with Path(path).open("rb") as source:
        raw = source.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("JSON exceeds bounded read size")
    return json.loads(raw.decode("utf-8"), parse_constant=reject_constant)


def finite_tree(value):
    if type(value) is float:
        return math.isfinite(value)
    if type(value) is dict:
        return all(finite_tree(item) for item in value.values())
    if type(value) is list:
        return all(finite_tree(item) for item in value)
    return True


def atomic_result(path, value):
    data = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    fd, name = tempfile.mkstemp(prefix=path.name + ".tmp-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.lexists(name):
            os.unlink(name)


def quantiles(values):
    values = sorted(float(v) for v in values if v is not None and math.isfinite(float(v)))
    if not values:
        return {"n": 0, "min": None, "p50": None, "p95": None, "p99": None, "max": None}
    def at(fraction):
        position = (len(values) - 1) * fraction
        lower = int(position)
        upper = min(lower + 1, len(values) - 1)
        return values[lower] + (values[upper] - values[lower]) * (position - lower)
    return {"n": len(values), "min": values[0], "p50": at(.5), "p95": at(.95), "p99": at(.99), "max": values[-1]}


def proc_identity(pid):
    text = Path(f"/proc/{pid}/stat").read_text()
    fields = text[text.rfind(")") + 2:].split()
    return {"start_time_ticks": int(fields[19]), "state": fields[0]}


def keyed_proc(path, keys):
    result = {}
    for line in Path(path).read_text().splitlines():
        key, separator, text = line.partition(":")
        if separator and key in keys:
            parts = text.split()
            value = int(parts[0])
            result[key + ("_bytes" if len(parts) > 1 and parts[1] == "kB" else "")] = value * (1024 if len(parts) > 1 and parts[1] == "kB" else 1)
    return result


def disk_usage(root):
    total = 0
    count = 0
    skipped_symlinks = 0
    for directory, directories, files in os.walk(root, followlinks=False):
        directories[:] = [name for name in directories if not (Path(directory) / name).is_symlink()]
        for name in files:
            path = Path(directory) / name
            try:
                info = path.lstat()
            except FileNotFoundError:
                continue  # concurrent temporary-file rename, not a data rewrite
            if stat.S_ISREG(info.st_mode):
                total += info.st_size
                count += 1
            elif stat.S_ISLNK(info.st_mode):
                skipped_symlinks += 1
    return {"bytes": total, "regular_files": count, "skipped_symlinks": skipped_symlinks}


def temperatures():
    zones = []
    for path in sorted(Path("/sys/class/thermal").glob("thermal_zone*")):
        entry = {"zone": path.name, "type": None, "temp_mC": None, "temperature_C": None}
        try:
            entry["type"] = (path / "type").read_text().strip()
        except (OSError, TypeError):
            pass
        try:
            value = int((path / "temp").read_text().strip())
            entry["temp_mC"], entry["temperature_C"] = value, value / 1000.0
        except (OSError, TypeError, ValueError):
            pass
        zones.append(entry)
    return zones or None


def snapshot(root, run_id, sample_epoch):
    value = read_json(root / "state/latest.json")
    if type(value) is not dict or value.get("run_id") != run_id:
        raise ValueError("snapshot run identity mismatch")
    if not finite_tree(value):
        raise ValueError("snapshot contains nonfinite numeric values")
    for key in ("tick", "commit_seq"):
        if type(value.get(key)) is not int or value[key] < 0:
            raise ValueError("invalid snapshot " + key)
    wall = datetime.fromisoformat(value["wall_time"].replace("Z", "+00:00"))
    if wall.tzinfo is None:
        raise ValueError("snapshot wall_time must have explicit timezone")
    return {key: value.get(key) for key in
            ("run_id", "commit_seq", "last_event_seq", "tick", "sim_time_s", "status", "reason", "wall_time", "state_hash")} | {
                "snapshot_age_s": time.time() - wall.timestamp(), "finite_json_numbers": True}


def telemetry(root, first_commit, last_commit):
    values = []
    seen = set()
    errors = []
    incomplete_tail = False
    path = root / "commit_telemetry.jsonl"
    try:
        with path.open("rb") as source:
            for line_number, raw in enumerate(source, 1):
                if not raw.endswith(b"\n"):
                    incomplete_tail = True
                    break
                try:
                    row = json.loads(raw, parse_constant=reject_constant)
                    seq, milliseconds = row["commit_seq"], row["sqlite_commit_ms"]
                    if type(seq) is not int or not isinstance(milliseconds, (int, float)) or isinstance(milliseconds, bool) or not math.isfinite(milliseconds) or milliseconds < 0:
                        raise ValueError("invalid commit timing")
                    if first_commit is not None and last_commit is not None and first_commit <= seq <= last_commit:
                        if seq in seen:
                            raise ValueError("duplicate commit timing")
                        seen.add(seq)
                        values.append(milliseconds)
                except (ValueError, TypeError, KeyError) as error:
                    errors.append({"line": line_number, "error": str(error)})
    except OSError as error:
        errors.append({"error": str(error)})
    expected = max(0, last_commit - first_commit + 1) if first_commit is not None and last_commit is not None else None
    return {"sqlite_commit_ms": quantiles(values), "expected_observed_commit_rows": expected,
            "missing_observed_commit_rows": max(0, expected - len(seen)) if expected is not None else None,
            "incomplete_tail": incomplete_tail, "errors": errors,
            "scope": "SQLite commit duration only; complete projection/publication duration NOT_MEASURED"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pid", type=int, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--duration-s", type=float, default=ONE_HOUR_S)
    args = parser.parse_args()
    if args.pid <= 0 or not math.isfinite(args.duration_s) or args.duration_s <= 0:
        parser.error("positive PID and finite duration required")
    output = Path(__file__).absolute().parent
    root = args.run_dir.resolve(strict=True)
    if not root.is_dir() or output.resolve() == root:
        parser.error("run-dir must be an existing separate board run directory")
    resources_path, result_path = output / "resources.jsonl", output / "monitor_result.json"
    if any(os.path.lexists(path) for path in (resources_path, result_path)):
        parser.error("refusing to replace an existing monitoring attempt")
    manifest = read_json(root / "manifest.json")
    if manifest.get("run_id") != args.run_id:
        parser.error("manifest run identity mismatch")
    budgets = manifest.get("budgets", manifest.get("config", {}).get("budgets", {}))
    identity = proc_identity(args.pid)
    interrupted = []
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, lambda received, frame: interrupted.append(received))
    metadata = {"schema_version": "world2.resource_monitor.v1", "status": "RUNNING",
                "scope": "Independent read-only resource observation; UI/FPS/biology NOT_ASSESSED",
                "monitor_pid": os.getpid(), "core_pid": args.pid, "core_identity": identity,
                "run_id": args.run_id, "run_dir": str(root), "target_duration_s": args.duration_s,
                "required_one_hour_s": ONE_HOUR_S, "sample_interval_s": INTERVAL_S,
                "sample_gap_diagnostic_threshold_s": GAP_DIAGNOSTIC_S,
                "started_utc": utc_now(), "budgets": budgets,
                "monitor_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "run_manifest_sha256": hashlib.sha256((root / "manifest.json").read_bytes()).hexdigest(),
                "no_core_control": True}
    atomic_result(result_path, metadata)
    rows, violations = [], []
    started = time.monotonic()
    next_due = started
    end_reason = None
    last_disk = None
    with resources_path.open("x", buffering=1) as destination:
        try:
            while True:
                now = time.monotonic()
                if next_due > now:
                    time.sleep(next_due - now)
                sampled = time.monotonic()
                if not rows:
                    # Anchor the deadline to the first actual sample, avoiding
                    # a nominal 3600s process lifetime but <3600s evidence span.
                    started = sampled
                    next_due = sampled
                epoch = time.time()
                row = {"sample": len(rows), "monotonic_s": sampled, "elapsed_s": sampled - started,
                       "utc": datetime.fromtimestamp(epoch, timezone.utc).isoformat().replace("+00:00", "Z"),
                       "errors": [], "process": None, "memory": None, "filesystem": None,
                       "thermal_zones": temperatures(), "snapshot": None, "run_disk_usage": None}
                try:
                    current = proc_identity(args.pid)
                    if current["start_time_ticks"] != identity["start_time_ticks"]:
                        raise ValueError("core PID reused by a different process")
                    row["process"] = dict(current, **keyed_proc(f"/proc/{args.pid}/status", {"VmRSS", "VmHWM", "VmSwap", "Threads"}))
                except (OSError, ValueError) as error:
                    row["errors"].append({"kind": "process", "error": str(error)})
                try:
                    row["memory"] = keyed_proc("/proc/meminfo", {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree"})
                    row["memory"]["SwapUsed_bytes"] = row["memory"]["SwapTotal_bytes"] - row["memory"]["SwapFree_bytes"]
                except (OSError, ValueError, KeyError) as error:
                    row["errors"].append({"kind": "memory", "error": str(error)})
                try:
                    disk = os.statvfs(root)
                    row["filesystem"] = {"disk_free_bytes": disk.f_bfree * disk.f_frsize,
                                         "disk_available_bytes": disk.f_bavail * disk.f_frsize,
                                         "disk_total_bytes": disk.f_blocks * disk.f_frsize}
                except OSError as error:
                    row["errors"].append({"kind": "filesystem", "error": str(error)})
                try:
                    row["snapshot"] = snapshot(root, args.run_id, epoch)
                except (OSError, ValueError, TypeError, KeyError) as error:
                    row["errors"].append({"kind": "snapshot", "error": str(error)})
                current_state = row["snapshot"] or {}
                final_due = sampled - started >= args.duration_s
                exited = row["process"] is None or row["process"].get("state") in ("Z", "X")
                terminal = current_state.get("status") in ("STOPPED", "FAILED")
                if len(rows) % 60 == 0 or final_due or exited or terminal or interrupted:
                    try:
                        last_disk = disk_usage(root)
                        row["run_disk_usage"] = last_disk
                    except OSError as error:
                        row["errors"].append({"kind": "run_disk", "error": str(error)})
                observed_checks = [("rss_limit", (row["process"] or {}).get("VmRSS_bytes"), budgets.get("rss_limit_bytes"), "maximum"),
                                   ("available_memory_floor", (row["memory"] or {}).get("MemAvailable_bytes"), budgets.get("min_mem_available_bytes"), "minimum"),
                                   ("free_disk_floor", (row["filesystem"] or {}).get("disk_free_bytes"), budgets.get("min_disk_free_bytes"), "minimum"),
                                   ("run_disk_limit", (last_disk or {}).get("bytes"), budgets.get("disk_limit_bytes"), "maximum")]
                row["budget_violations"] = []
                for reason, value, bound, direction in observed_checks:
                    if value is not None and bound is not None and ((direction == "maximum" and value > bound) or (direction == "minimum" and value < bound)):
                        entry = {"sample": row["sample"], "reason": reason, "measured": value, "bound": bound}
                        row["budget_violations"].append(entry)
                        violations.append(entry)
                row["sampling_work_s"] = time.monotonic() - sampled
                destination.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
                destination.flush()
                os.fsync(destination.fileno())
                rows.append(row)
                if interrupted:
                    end_reason = "monitor_signal_" + str(interrupted[-1]); break
                if final_due:
                    end_reason = "requested_monitor_window_complete"; break
                if exited:
                    end_reason = "core_process_exited_before_window"; break
                if terminal:
                    end_reason = "core_terminal_before_window"; break
                next_due += INTERVAL_S
        except Exception as error:
            end_reason = "monitor_error:" + type(error).__name__ + ":" + str(error)
    valid = [row["snapshot"] for row in rows if row["snapshot"] is not None]
    actual_span = rows[-1]["monotonic_s"] - rows[0]["monotonic_s"] if rows else 0.0
    gaps = [b["monotonic_s"] - a["monotonic_s"] for a, b in zip(rows, rows[1:])]
    long_gaps = [{"after_sample": i, "gap_s": gap} for i, gap in enumerate(gaps) if gap > GAP_DIAGNOSTIC_S]
    regressions = [{"at_valid_snapshot": i + 1, "before": a, "after": b} for i, (a, b) in enumerate(zip(valid, valid[1:]))
                   if b["tick"] < a["tick"] or b["commit_seq"] < a["commit_seq"]]
    paused = sum(s.get("status") == "PAUSED" for s in valid)
    error_samples = [{"sample": row["sample"], "errors": row["errors"]} for row in rows if row["errors"]]
    first, last = (valid[0], valid[-1]) if valid else ({}, {})
    timing = telemetry(root, first.get("commit_seq"), last.get("commit_seq"))
    # latest.json precedes post-commit timing publication. Give that final,
    # already observed commit a bounded chance to appear, never move our bound.
    for _ in range(20):
        if not timing["missing_observed_commit_rows"]:
            break
        time.sleep(.05)
        timing = telemetry(root, first.get("commit_seq"), last.get("commit_seq"))
    safety_stop = any(s.get("status") == "FAILED" or s.get("reason") in SAFETY_REASONS for s in valid)
    progress = last.get("tick", 0) - first.get("tick", 0)
    hour_complete = actual_span >= ONE_HOUR_S and actual_span >= args.duration_s
    if safety_stop or violations or regressions:
        status = "FAIL"
    elif (not hour_complete or end_reason != "requested_monitor_window_complete" or error_samples
          or long_gaps or paused or progress <= 0 or timing["errors"]
          or timing["missing_observed_commit_rows"]):
        status = "INCOMPLETE"
    else:
        status = "COMPLETE_MONITORING_ONLY"
    memory_values = [(row["memory"] or {}).get("MemAvailable_bytes") for row in rows]
    disk_rows = [row["run_disk_usage"] for row in rows if row["run_disk_usage"] is not None]
    zone_values = {}
    for row in rows:
        for zone in row["thermal_zones"] or []:
            zone_values.setdefault(zone["zone"] + ":" + str(zone["type"]), []).append(zone["temperature_C"])
    result = dict(metadata, status=status, end_reason=end_reason, finished_utc=utc_now(),
                  actual_monotonic_sample_span_s=actual_span, one_hour_complete=hour_complete,
                  samples=len(rows), tick_first=first.get("tick"), tick_last=last.get("tick"), tick_progress=progress,
                  observed_steps_per_wall_s=progress / actual_span if actual_span else None,
                  commit_first=first.get("commit_seq"), commit_last=last.get("commit_seq"),
                  terminal_snapshot=last, paused_samples=paused, sequence_regressions=regressions,
                  sample_gap_s=quantiles(gaps), sample_gaps_over_2s=long_gaps,
                  sampling_work_s=quantiles([row["sampling_work_s"] for row in rows]),
                  process_rss_bytes=quantiles([(row["process"] or {}).get("VmRSS_bytes") for row in rows]),
                  process_hwm_bytes=quantiles([(row["process"] or {}).get("VmHWM_bytes") for row in rows]),
                  memory_available_bytes=quantiles(memory_values),
                  shared_ram_reserve_fraction=quantiles([(row["memory"] or {}).get("MemAvailable_bytes", 0) / (row["memory"] or {}).get("MemTotal_bytes", 1) for row in rows if row["memory"]]),
                  swap_used_bytes=quantiles([(row["memory"] or {}).get("SwapUsed_bytes") for row in rows]),
                  disk_free_bytes=quantiles([(row["filesystem"] or {}).get("disk_free_bytes") for row in rows]),
                  run_disk_bytes_first=disk_rows[0]["bytes"] if disk_rows else None,
                  run_disk_bytes_last=disk_rows[-1]["bytes"] if disk_rows else None,
                  run_disk_growth_bytes=disk_rows[-1]["bytes"] - disk_rows[0]["bytes"] if disk_rows else None,
                  thermal_temperature_C={key: quantiles(values) for key, values in zone_values.items()} or None,
                  snapshot_age_s=quantiles([s.get("snapshot_age_s") for s in valid]),
                  finite_snapshot_samples=len(valid), sample_errors=error_samples,
                  budget_violations=violations, core_safety_stop_observed=safety_stop,
                  commit_telemetry=timing,
                  core_not_stopped_by_monitor=True, no_extra_simulation=True,
                  resources_sha256=hashlib.sha256(resources_path.read_bytes()).hexdigest())
    atomic_result(result_path, result)
    print(json.dumps({"status": status, "samples": len(rows), "actual_wallspan_s": actual_span,
                      "tick_progress": progress, "end_reason": end_reason,
                      "result": str(result_path)}, sort_keys=True), flush=True)
    return 0 if status == "COMPLETE_MONITORING_ONLY" else 2


if __name__ == "__main__":
    raise SystemExit(main())
