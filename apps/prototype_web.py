#!/usr/bin/env python3
"""Restored ALIFE PROTOTYPE web UI (port 8080)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "runs/live_engine/live_evolution.json"
WEB = ROOT / "web/prototype"


def _read_live() -> dict:
    if not LIVE.exists():
        raise HTTPException(404, f"Missing {LIVE.relative_to(ROOT)}; run tools/build_live_evolution.py first")
    return json.loads(LIVE.read_text(encoding="utf-8"))


def _run_dir_from_live(data: dict) -> Path:
    rel = data.get("run_dir") or ""
    path = ROOT / rel
    if path.exists():
        return path
    # fallback: search by run_id
    rid = data.get("run_id")
    cand = ROOT / "runs/asal" / str(rid)
    return cand


def _list_recent(limit: int = 12) -> list[dict[str, Any]]:
    asal = ROOT / "runs/asal"
    rows = []
    if not asal.exists():
        return rows
    dirs = sorted([p for p in asal.iterdir() if p.is_dir() and (p / "summary.json").exists()], reverse=True)
    for p in dirs[:limit]:
        try:
            s = json.loads((p / "summary.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        rows.append(
            {
                "id": p.name,
                "best_score": (s.get("metrics") or {}).get("best_score"),
                "label": (s.get("details") or {}).get("substrate") or s.get("mode"),
                "path": str(p.relative_to(ROOT)),
            }
        )
    return rows


def _status_for(run_id: str | None = None) -> dict:
    data = _read_live()
    if run_id and run_id != data.get("run_id"):
        # rebuild-lite from that run's summary if present
        run_dir = ROOT / "runs/asal" / run_id
        if not run_dir.exists():
            raise HTTPException(404, "Unknown run")
        summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
        details = summary.get("details") or {}
        narr = {}
        ns = run_dir / "narrative_summary.json"
        if ns.exists():
            narr = json.loads(ns.read_text(encoding="utf-8"))
        keyframes = details.get("narrative_keyframes") or {}
        phases = []
        for name, rel in keyframes.items():
            phases.append({"name": name, "image": f"/artifact/{run_id}/{rel}"})
        # also accept phase_keyframes dir order
        if not phases:
            kf = run_dir / "phase_keyframes"
            if kf.exists():
                for p in sorted(kf.glob("*.png")):
                    phases.append({"name": p.stem.replace("phase1_", "").replace("phase2_", "").replace("phase3_", "").replace("phase4_", ""), "image": f"/artifact/{run_id}/phase_keyframes/{p.name}"})
        caps = {
            "asal_worklogs": True,
            "morphology_narrative": True,
            "boids_phase_control": True,
            "cell_fusion_config": True,
            "web_presentation": True,
            "digital_clone": True,
            "gemma_voice": True,
            "formal_lora": False,
        }
        chips = [
            {"label": "ASAL 核心工具與生命週期狀態", "on": True},
            {"label": "morphology analysis / narrative scoring 驅動", "on": True},
            {"label": "cycle phase controlled dynamics prototype", "on": True},
            {"label": "cell fusion narrative config", "on": True},
            {"label": "web presentation of ASAL artifacts", "on": True},
            {"label": "Digital Clone + Gemma", "on": True},
            {"label": "formal LoRA held-out", "on": False},
        ]
        main = "best.gif" if (run_dir / "best.gif").exists() else "best.png"
        return {
            "run_id": run_id,
            "run_dir": str(run_dir.relative_to(ROOT)),
            "status": summary.get("status", "completed"),
            "engine": "llama_cpp / gemma",
            "engine_state": "idle",
            "best_score": (summary.get("metrics") or {}).get("best_score"),
            "narrative_score": details.get("narrative_score") or narr.get("total_score"),
            "phase_order_valid": details.get("narrative_phase_order_valid")
            if details.get("narrative_phase_order_valid") is not None
            else narr.get("phase_order_valid"),
            "main_image": f"/artifact/{run_id}/{main}",
            "phases": phases,
            "chips": chips,
            "capabilities_done": sum(1 for v in caps.values() if v),
            "capabilities_total": len(caps),
            "tasks_done": 7,
            "tasks_pending": 2,
            "recent_runs": _list_recent(),
            "heartbeat_rows": None,
        }

    run_dir = _run_dir_from_live(data)
    rid = data.get("run_id")
    keyframes = data.get("keyframes") or {}
    phases = []
    for name, rel in keyframes.items():
        phases.append({"name": name, "image": f"/artifact/{rid}/{rel}"})
    if not phases:
        kf = run_dir / "phase_keyframes"
        if kf.exists():
            for p in sorted(kf.glob("*.png")):
                label = p.stem
                for pref in ("phase1_", "phase2_", "phase3_", "phase4_"):
                    if label.startswith(pref):
                        label = label[len(pref) :]
                phases.append({"name": label, "image": f"/artifact/{rid}/phase_keyframes/{p.name}"})
    caps = data.get("capabilities") or {}
    chips = [
        {"label": "ASAL 舊工作日誌可搜尋", "on": bool(caps.get("asal_worklogs"))},
        {"label": "morphology / narrative scoring", "on": bool(caps.get("morphology_narrative"))},
        {"label": "Boids phase-controlled dynamics", "on": bool(caps.get("boids_phase_control"))},
        {"label": "cell fusion narrative config", "on": bool(caps.get("cell_fusion_config"))},
        {"label": "Web presentation of lifeform artifacts", "on": bool(caps.get("web_presentation"))},
        {"label": "Digital Clone", "on": bool(caps.get("digital_clone"))},
        {"label": "Gemma voice/chat", "on": bool(caps.get("gemma_voice"))},
        {"label": "formal LoRA", "on": bool(caps.get("formal_lora"))},
    ]
    art = data.get("artifacts") or {}
    main = art.get("gif") or art.get("png") or "best.png"
    return {
        "run_id": rid,
        "run_dir": data.get("run_dir"),
        "status": data.get("status"),
        "engine": data.get("engine"),
        "engine_state": data.get("engine_state"),
        "best_score": data.get("best_score"),
        "narrative_score": data.get("narrative_score"),
        "phase_order_valid": data.get("phase_order_valid"),
        "main_image": f"/artifact/{rid}/{main}",
        "phases": phases,
        "chips": chips,
        "capabilities_done": sum(1 for v in caps.values() if v),
        "capabilities_total": max(len(caps), 1),
        "tasks_done": 7,
        "tasks_pending": 2,
        "recent_runs": _list_recent(),
        "heartbeat_tail": (data.get("rows") or [])[-8:],
    }


app = FastAPI(title="ALIFE PROTOTYPE", version="0.1.0-restored")


@app.get("/", response_class=HTMLResponse)
def index():
    return (WEB / "index.html").read_text(encoding="utf-8")


@app.get("/api/status")
def api_status(run_id: str | None = None):
    return _status_for(run_id)


@app.get("/api/heartbeat")
def api_heartbeat():
    return _read_live()


@app.get("/artifact/{run_id}/{filename:path}")
def artifact(run_id: str, filename: str):
    root = (ROOT / "runs/asal" / run_id).resolve()
    path = (root / filename).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(404, "Artifact not found")
    return FileResponse(path)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    run_id: str | None = None


@app.post("/api/chat")
def api_chat(body: ChatIn):
    status = _status_for(body.run_id)
    phases = ", ".join(p["name"] for p in status.get("phases") or []) or "n/a"
    q = body.message.strip()
    briefing = (
        f"目前載入 run `{status.get('run_id')}`（{status.get('status')}）。\n"
        f"best_score={status.get('best_score')}，narrative_score={status.get('narrative_score')}，"
        f"phase_order_valid={status.get('phase_order_valid')}。\n"
        f"階段：{phases}。引擎 {status.get('engine')} 狀態 {status.get('engine_state')}。\n"
        f"針對你的問題「{q}」：左側可看 GIF 與 phase keyframes；"
        f"指令列可用 `tools/viz_life_history.py -f runs/live_engine/live_evolution.json` 觀察 heartbeat log。"
    )
    # Fast path by default so the UI stays responsive on CPU hosts.
    # Set ALIFE_PROTOTYPE_LLM=1 to enable local Gemma replies.
    import os
    if os.environ.get("ALIFE_PROTOTYPE_LLM") != "1":
        return {"reply": briefing, "mode": "status_briefing"}
    try:
        from genai.llm.adapter import LLMRequest
        from genai.llm.factory import create_llm_adapter
        from core.config import load_config

        cfg = load_config(str(ROOT / "configs/clone/clone_gemma_llama_cpp.yaml"), profile="cpu_smoke")
        cfg.setdefault("llm", {})["max_tokens"] = 96
        cfg.setdefault("llm", {})["temperature"] = 0.2
        cfg.setdefault("llm", {})["subprocess_timeout"] = 45
        llm = create_llm_adapter(cfg)
        health = llm.healthcheck()
        if not health.get("ok"):
            return {"reply": briefing + "\n\n（Gemma runtime 不可用，已回狀態摘要）", "mode": "status_briefing"}
        req = LLMRequest(
            prompt=q,
            context=json.dumps(status, ensure_ascii=False)[:2500],
            system=(
                "You are the ALIFE PROTOTYPE assistant. Answer briefly in Traditional Chinese. "
                "Use only the provided run status context. Do not invent scores."
            ),
            max_tokens=96,
            temperature=0.2,
            metadata={"disable_prompt_profile": True, "disable_reasoning_extractor": True},
        )
        out = llm.generate(req)
        text = (out.text or "").strip()
        return {"reply": text or briefing, "mode": "gemma" if text else "status_briefing"}
    except Exception as exc:
        return {"reply": briefing + f"\n\n（Gemma 失敗：{type(exc).__name__}）", "mode": "status_briefing"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("apps.prototype_web:app", host="127.0.0.1", port=8080, reload=False)
