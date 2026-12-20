"""Build the offline world2 archive from board-sealed cut points (board only). ALife Project - Andreeva, 2026-12-05.

ZH：只在 Jetson 執行。只讀 runs/world2/<run_id>/sealed/（核心在停寫切點產生），先逐檔核對 sealed 清單的 sha256，
不符就拒絕該 run；不讀活動中的 journal.sqlite3／WAL。輸出 runs/world2_archive/index.html（run 清單）與
runs/world2_archive/<run_id>/index.html（該 run 的世界紀錄與人工生命觀察），資料以安全跳脫的 data.js 內嵌，
Mac 用瀏覽器直接開即可，不需 Python 或伺服器。
EN: Board-only. Consumes only runs/world2/<run_id>/sealed/, verifying every file against the sealed manifest's sha256
first (mismatch => run rejected). Never touches the live SQLite/WAL. Writes self-contained pages with safely escaped
embedded data so the Mac only needs a browser.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "world2.v1"
MAX_METRICS = 20000
MAX_EVENTS = 60000
MANIFEST_NAMES = ("SEALED_MANIFEST.json", "sealed_manifest.json", "manifest.sealed.json", "files.json")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def js_embed(name: str, obj) -> str:
    """JSON for a <script> file: escape characters that could close the tag or break JS parsing."""
    s = json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    s = (s.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
         .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))
    return f"window.{name} = {s};\n"


class SealError(Exception):
    pass


def find_sealed_manifest(sealed: Path) -> tuple[Path, dict]:
    for n in MANIFEST_NAMES:
        p = sealed / n
        if p.is_file():
            return p, json.loads(p.read_text(encoding="utf-8"))
    raise SealError(f"no sealed manifest ({', '.join(MANIFEST_NAMES)}) in {sealed}")


def verify_sealed(sealed: Path) -> tuple[dict, dict[str, Path]]:
    mpath, man = find_sealed_manifest(sealed)
    files = man.get("files")
    if isinstance(files, dict):
        files = [{"path": k, "sha256": v if isinstance(v, str) else v.get("sha256")} for k, v in files.items()]
    if not files:
        raise SealError("sealed manifest lists no files")
    out = {}
    root = sealed.resolve()
    for f in files:
        rel, want = f.get("path"), f.get("sha256")
        if not rel or not want or rel.startswith("/") or ".." in rel.split("/"):
            raise SealError(f"bad entry {f!r}")
        p = (sealed / rel)
        if p.is_symlink() or not p.resolve().is_relative_to(root):
            raise SealError(f"entry escapes sealed dir: {rel}")
        if not p.is_file():
            raise SealError(f"missing sealed file {rel}")
        got = sha256(p)
        if got != want:
            raise SealError(f"sha256 mismatch {rel}: manifest {want} file {got}")
        out[rel] = p
    if man.get("schema_version") not in (None, "world2.sealed.v1"):
        raise SealError(f"unknown sealed schema {man.get('schema_version')!r}")
    if man.get("run_id") not in (None, sealed.parent.name):
        raise SealError("sealed run_id does not match run directory")
    return {"sealed_manifest": mpath.name, "sealed_schema": man.get("schema_version"), "run_id": man.get("run_id"), "sealed_manifest_sha256": sha256(mpath),
            "sealed_at_utc": man.get("sealed_at_utc") or man.get("created_utc"),
            "cut_commit_seq": man.get("commit_seq") or man.get("cut_commit_seq"),
            "cut_event_seq": man.get("last_event_seq") or man.get("cut_event_seq"),
            "state_hash": man.get("state_hash"), "file_count": len(out)}, out


def pick(files: dict[str, Path], *names):
    for n in names:
        if n in files:
            return files[n]
    for rel, p in files.items():
        if p.name in names:
            return p
    return None


def read_jsonl_rows(paths: list[Path], key: str) -> list[dict]:
    rows, last = [], None
    for p in paths:
        with open(p, "rb") as f:
            for raw in f:
                if not raw.endswith(b"\n"):
                    break
                try:
                    r = json.loads(raw)
                    k = int(r[key])
                except Exception:
                    raise SealError(f"unparsable complete line in sealed {p.name}")
                if last is not None and k <= last:
                    if k == last and r != rows[-1]:
                        raise SealError(f"conflicting duplicate {key}={k} in {p.name}")
                    if k < last:
                        raise SealError(f"{key} regressed {last} -> {k} in sealed {p.name}")
                    continue
                rows.append(r)
                last = k
    return rows


def stream_paths(files: dict[str, Path], index: dict | None, stream: str, default: str) -> list[Path]:
    if index:
        segs = index.get(f"{stream}_segments") or []
        out = []
        for s in segs:
            p = files.get(s.get("path"))
            if p is None:
                raise SealError(f"index names {s.get('path')} not in sealed manifest")
            out.append(p)
        return out
    p = pick(files, default)
    return [p] if p else []


def build_run(run_dir: Path, out_root: Path, page_dir: Path) -> dict:
    sealed = run_dir / "sealed"
    if not sealed.is_dir():
        raise SealError("no sealed/ cut point yet")
    seal_info, files = verify_sealed(sealed)
    load = lambda *n: (lambda p: json.loads(p.read_text(encoding="utf-8")) if p else None)(pick(files, *n))
    manifest = load("manifest.json")
    state = load("state/latest.json", "latest.json")
    if not state or state.get("schema_version") != SCHEMA:
        raise SealError("sealed latest.json missing or wrong schema")
    if seal_info.get("cut_commit_seq") is not None and state.get("commit_seq") != seal_info["cut_commit_seq"]:
        raise SealError(f"sealed commit_seq {seal_info['cut_commit_seq']} != latest.json {state.get('commit_seq')}")
    if seal_info.get("state_hash") and state.get("state_hash") != seal_info["state_hash"]:
        raise SealError("sealed state_hash != latest.json state_hash")
    if state.get("run_id") != run_dir.name:
        raise SealError("latest.json run_id does not match run directory")
    index = load("projection/index.json", "index.json")
    if index and int(index.get("committed_through_commit_seq") or 0) < int(state.get("commit_seq") or 0):
        raise SealError("sealed projection index ends before the sealed snapshot")
    metrics = read_jsonl_rows(stream_paths(files, index, "metrics", "metrics.jsonl"), "commit_seq")
    events = read_jsonl_rows(stream_paths(files, index, "events", "events.jsonl"), "event_seq")
    cut = state.get("commit_seq")
    metrics = [m for m in metrics if cut is None or m.get("commit_seq", 0) <= cut]
    events = [e for e in events if cut is None or e.get("commit_seq", 0) <= cut]
    # Slim rows for the offline page: per-row process_status duplicates the sealed state's (kept in state).
    metrics = [{k: v for k, v in m.items() if k != "process_status"} for m in metrics]
    metrics_note = None
    if len(metrics) > MAX_METRICS:
        step = -(-len(metrics) // MAX_METRICS)
        kept = metrics[::step]
        if kept[-1] is not metrics[-1]:
            kept.append(metrics[-1])
        metrics_note = (f"封存圖表每 {step} 筆 commit 取 1 筆（共 {len(metrics)} 筆，保留首末）；完整 metrics 在 runs/world2/{run_dir.name}/sealed/。"
                        f" / Archive charts keep every {step}th of {len(metrics)} commits; full metrics in sealed/.")
        metrics = kept
    note = None
    if len(events) > MAX_EVENTS:
        note = (f"封存只內嵌最後 {MAX_EVENTS} 筆事件（共 {len(events)} 筆，event_seq {events[0]['event_seq']}–{events[-1]['event_seq']}）；"
                f"完整 events 在同步的 runs/world2/{run_dir.name}/sealed/。/ Archive embeds the last {MAX_EVENTS} of {len(events)} events.")
        events = events[-MAX_EVENTS:]
    telemetry = []
    tp = pick(files, "commit_telemetry.jsonl")
    if tp:
        for raw in tp.read_bytes().split(b"\n")[:-1]:
            try:
                r = json.loads(raw)
            except ValueError:
                continue
            if cut is None or int(r.get("commit_seq", -1)) <= cut:
                telemetry.append({k: r.get(k) for k in ("commit_seq", "sqlite_commit_ms", "wall_time")})
        if len(telemetry) > 5000:
            step = -(-len(telemetry) // 5000)
            telemetry = telemetry[::step] + ([telemetry[-1]] if (len(telemetry) - 1) % step else [])
    logp = pick(files, "run.log")
    log_tail = logp.read_bytes()[-65536:].decode("utf-8", "replace") if logp else ""
    stopped = load("STOPPED", "STOPPED.json")
    c = state.get("counts") or {}
    summary = {"schema_version": SCHEMA, "run_id": run_dir.name, "view_status": "STOPPED" if stopped else "SEALED",
               "core_status": state.get("status"), "committed_head": cut, "snapshot_commit_seq": cut,
               "snapshot_age_s": None, "projection_error": None, "stopped": stopped,
               "profile_id": (manifest or {}).get("profile_id"), "model_scope": (manifest or {}).get("model_scope"),
               "started_utc": (manifest or {}).get("started_utc"), "final_alive": c.get("alive"),
               "sealed_at_utc": seal_info["sealed_at_utc"], "archive_href": f"{run_dir.name}/index.html"}
    data = {"summary": summary, "manifest": manifest, "state": state, "metrics": metrics, "events": events,
            "events_note": note, "metrics_note": metrics_note, "log_tail": log_tail, "telemetry": telemetry, "telemetry_status": "POSTCOMMIT_AUDIT_ONLY", "sealed": {**seal_info, "built_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "built_by": "tools/world2_viewer/build_archive.py (ALife Project - Andreeva)", "source_run_dir": f"runs/world2/{run_dir.name}"}}
    d = out_root / run_dir.name
    tmp = out_root / (run_dir.name + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    for n in ("index.html", "app.js", "style.css"):
        shutil.copyfile(page_dir / n, tmp / n)
    (tmp / "data.js").write_text(js_embed("W2_ARCHIVE", data), encoding="utf-8")
    if d.exists():
        shutil.rmtree(d)  # only our own generated per-run folder is replaced
    os.replace(tmp, d)
    return summary


PAGE_FILES = ("index.html", "app.js", "style.css", "data.js")
SUMS_RUN_DIR_RE = re.compile(r"^[0-9]{8}_[0-9]{4}_[A-Za-z0-9_-]{1,60}_[0-9a-f]{8}$")


def sums_members(out_root: Path) -> list[Path]:
    """Finalized archive page artifacts only (fix 2026-12-05 11:4x, Andreeva).

    SHA256SUMS used to hash every file under runs/world2_archive/, including logs that other processes keep
    appending (reports/*_after_seal.log, viewer_logs/, screens/), so lines went stale right after the build.
    Now only the pages this builder writes atomically are listed: the root index page set and each
    <run_id>/ page set. Reports, logs, screenshots and *.tmp work dirs are never listed."""
    out = [out_root / n for n in PAGE_FILES if (out_root / n).is_file()]
    for d in sorted(p for p in out_root.iterdir() if p.is_dir() and SUMS_RUN_DIR_RE.match(p.name)):
        out += [d / n for n in PAGE_FILES if (d / n).is_file() and not (d / n).is_symlink()]
    return out


def write_sums(out_root: Path):
    lines = [f"{sha256(p)}  {p.relative_to(out_root).as_posix()}" for p in sums_members(out_root)]
    tmp = out_root / "SHA256SUMS.tmp"
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, out_root / "SHA256SUMS")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs-root", default=str(ROOT / "runs" / "world2"))
    ap.add_argument("--out", default=str(ROOT / "runs" / "world2_archive"))
    ap.add_argument("--page-dir", default=str(ROOT / "web" / "world2_observer"))
    a = ap.parse_args(argv)
    runs_root, out_root, page_dir = Path(a.runs_root), Path(a.out), Path(a.page_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    built, rejected = [], []
    for d in sorted(runs_root.iterdir() if runs_root.is_dir() else [], reverse=True):
        if not d.is_dir() or d.is_symlink():
            continue
        try:
            built.append(build_run(d, out_root, page_dir))
        except SealError as e:
            rejected.append({"run_id": d.name, "reason": str(e)})
    for n in ("index.html", "app.js", "style.css"):
        shutil.copyfile(page_dir / n, out_root / n)
    idx = {"runs": built, "rejected": rejected, "built_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (out_root / "data.js").write_text(js_embed("W2_ARCHIVE_INDEX", idx), encoding="utf-8")
    write_sums(out_root)
    print(json.dumps({"built": [b["run_id"] for b in built], "rejected": rejected}, ensure_ascii=False))
    return 0 if built or not rejected else 1


if __name__ == "__main__":
    sys.exit(main())
