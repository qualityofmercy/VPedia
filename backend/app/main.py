"""FastAPI application for VPedia FloorOps — Enterprise Knowledge & Action Voice Agent."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .connector import build_connector
from .enterprise_db import EnterpriseDB
from .gemini_live import GeminiLiveBridge
from .knowledge_base import CrossLingualKnowledgeBase
from .pending_actions import PendingActionManager
from .tools import ToolRouter

BACKEND_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_ROOT / ".env")

db = EnterpriseDB()
connector = build_connector(db)
pending_manager = PendingActionManager(connector)
kb = CrossLingualKnowledgeBase(db)
tool_router = ToolRouter(connector, kb, pending_manager=pending_manager, enforce_confirmation=True)
live_bridge = GeminiLiveBridge(connector, tool_router)

app = FastAPI(
    title="VPedia FloorOps API",
    version="1.0.0",
    description="Real-time vernacular voice-to-voice enterprise knowledge & CMMS action proxy powered by Gemini Live API.",
)

cors_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    machine_id: str | None = None
    alarm_code: str | None = None
    source_filter: str | None = None


class ToolInvokeRequest(BaseModel):
    tool_name: str
    args: dict[str, Any] = Field(default_factory=dict)


@app.get("/api/health")
def health() -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    use_vertex = os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").strip().lower() == "true"
    return {
        "status": "ok",
        "gemini_configured": bool(api_key or use_vertex),
        "mode": "vertex_ai" if use_vertex else "ai_studio",
        "model": os.getenv("GEMINI_LIVE_MODEL", "gemini-live-2.5-flash-preview"),
        "cmms_mode": connector.mode,
        "cmms_base_url": connector.base_url,
    }


@app.get("/api/state")
def get_state() -> dict[str, Any]:
    state = connector.get_full_state()
    state["pending_actions"] = pending_manager.list_pending()
    return state


@app.post("/api/reset")
def reset_demo_state() -> dict[str, Any]:
    pending_manager.clear_all()
    state = connector.reset_from_seed()
    state["pending_actions"] = []
    return {"status": "reset", "state": state}


@app.get("/api/actions/pending")
def list_pending_actions() -> dict[str, Any]:
    return {"pending_actions": pending_manager.list_pending()}


@app.post("/api/actions/{pending_id}/confirm")
def confirm_action(pending_id: str) -> dict[str, Any]:
    out = tool_router.execute("confirm_pending_action", {"pending_id": pending_id})
    state = connector.get_full_state()
    state["pending_actions"] = pending_manager.list_pending()
    out["state"] = state
    return out


@app.post("/api/actions/{pending_id}/cancel")
def cancel_action(pending_id: str) -> dict[str, Any]:
    out = tool_router.execute("cancel_pending_action", {"pending_id": pending_id})
    state = connector.get_full_state()
    state["pending_actions"] = pending_manager.list_pending()
    out["state"] = state
    return out


@app.post("/api/rag/search")
def rag_search(req: SearchRequest) -> dict[str, Any]:
    return kb.search(
        query=req.query,
        machine_id=req.machine_id,
        alarm_code=req.alarm_code,
        source_filter=req.source_filter,
        top_k=4,
    )


@app.post("/api/tools/execute")
def execute_tool(req: ToolInvokeRequest) -> dict[str, Any]:
    out = tool_router.execute(req.tool_name, req.args)
    state = connector.get_full_state()
    state["pending_actions"] = pending_manager.list_pending()
    out["state"] = state
    return out


@app.websocket("/ws/voice")
async def voice_websocket(
    websocket: WebSocket,
    noisy_mode: bool = Query(default=False),
    voice: str = Query(default="Kore"),
    model: str | None = Query(default=None),
    tech_name: str | None = Query(default=None),
    ui_lang: str | None = Query(default=None),
) -> None:
    await live_bridge.handle_websocket(
        websocket=websocket,
        noisy_mode=noisy_mode,
        voice_name=voice,
        model_override=model,
        tech_name=tech_name,
        ui_lang=ui_lang,
    )


# Serve built React/Vite frontend in single-service Cloud Run deployments
_frontend_dist = Path(
    os.getenv("FRONTEND_DIST_DIR", str(BACKEND_ROOT.parent / "frontend" / "dist"))
)
if (_frontend_dist / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=_frontend_dist / "assets"), name="assets")


@app.get("/", include_in_schema=False)
def serve_spa_root() -> FileResponse:
    index_file = _frontend_dist / "index.html"
    if not index_file.is_file():
        raise HTTPException(status_code=404, detail="Frontend build not found. Run 'npm run build' in frontend/.")
    return FileResponse(index_file)


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa_fallback(full_path: str) -> FileResponse:
    if full_path.startswith("api/") or full_path.startswith("ws/"):
        raise HTTPException(status_code=404, detail="Not found")
    candidate = _frontend_dist / full_path
    if candidate.is_file():
        return FileResponse(candidate)
    index_file = _frontend_dist / "index.html"
    if not index_file.is_file():
        raise HTTPException(status_code=404, detail="Frontend build not found")
    return FileResponse(index_file)
