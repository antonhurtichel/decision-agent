"""FastAPI SSE backend: LangGraph ReAct agent with OpenRouter and MCP tools."""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

try:
    from .agent import build_agent
    from .capabilities import SessionFlags, resolve_capabilities
    from .config import build_mcp_client, get_langfuse_trace_id, load_environment, mcp_base_url_from_env
    from .streaming import stream_chat
except ImportError:
    from agent import build_agent
    from capabilities import SessionFlags, resolve_capabilities
    from config import build_mcp_client, get_langfuse_trace_id, load_environment, mcp_base_url_from_env
    from streaming import stream_chat

_SKILL_PATHS: tuple[tuple[str, str], ...] = (
    ("general", "/workflow/general"),
    ("nodearcs_granular", "/workflow/nodearcs_granular"),
    ("nodearcs_batch", "/workflow/nodearcs_batch"),
    ("params_noflat", "/workflow/params_noflat"),
    ("params_noflat_batch", "/workflow/params_noflat_batch"),
    ("params_flat", "/workflow/params_flat"),
    ("params_flat_batch", "/workflow/params_flat_batch"),
    ("coding", "/workflow/coding"),
)

# Server-level state shared across sessions.
_state: dict[str, Any] = {}

# Per-session state keyed by session_id.
_sessions: dict[str, dict[str, Any]] = {}


class ChatRequest(BaseModel):
    message: str
    session_id: str
    problem_id: str | None = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    load_environment()

    base_url = mcp_base_url_from_env()
    _state["base_url"] = base_url
    _state["graph_url"] = f"{base_url}/graph/"
    _state["http"] = httpx.AsyncClient()

    client = build_mcp_client()
    _state["all_tools"] = await client.get_tools()
    _state["skill_texts"] = await _fetch_skill_texts(base_url)

    yield
    await _state["http"].aclose()


app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/experiment/langfuse-keys", include_in_schema=False)
async def langfuse_keys() -> dict:
    """Return the active Langfuse credentials (dev/experiment use only)."""
    if os.environ.get("EXPERIMENT_KEYS_ENABLED", "false").lower() != "true":
        raise HTTPException(status_code=404)

    return {
        "public_key": os.environ.get("LANGFUSE_PUBLIC_KEY", ""),
        "secret_key": os.environ.get("LANGFUSE_SECRET_KEY", ""),
        "host": os.environ.get("LANGFUSE_HOST") or os.environ.get("LANGFUSE_BASE_URL") or "https://cloud.langfuse.com",
    }


@app.post("/chat/new-session")
async def new_session(req: SessionFlags = SessionFlags()) -> dict[str, str | None]:
    """Create a fresh session with the given capability flags. Returns session_id."""
    try:
        await _state["http"].delete(_state["graph_url"])
    except Exception:
        pass

    capabilities = resolve_capabilities(req)
    session_id = str(uuid.uuid4())
    agent = build_agent(
        all_tools=_state["all_tools"],
        skill_texts=_state["skill_texts"],
        capabilities=capabilities,
    )

    _sessions[session_id] = {
        "agent": agent,
        "chat_history": [],
        "flags": {
            **capabilities.metadata,
            "model": os.environ.get("OPENROUTER_MODEL", ""),
        },
        "query_index": 0,
        "trace_ctx": {"trace_id": get_langfuse_trace_id()},
    }
    return {"session_id": session_id, "warning": capabilities.warning}


@app.post("/chat/")
async def chat(req: ChatRequest) -> StreamingResponse:
    if req.session_id not in _sessions:
        raise HTTPException(
            status_code=404,
            detail=f"Session '{req.session_id}' not found. Call POST /chat/new-session first.",
        )
    return StreamingResponse(
        stream_chat(
            question=req.message,
            session_id=req.session_id,
            sessions=_sessions,
            http=_state["http"],
            graph_url=_state["graph_url"],
            problem_id=req.problem_id,
        ),
        media_type="text/event-stream",
    )


@app.delete("/chat/history")
async def clear_history(session_id: str | None = None) -> dict[str, bool]:
    """Clear chat history for a session (prefer new-session to reset fully)."""
    if session_id and session_id in _sessions:
        _sessions[session_id]["chat_history"].clear()
    return {"ok": True}


async def _fetch_skill_texts(base_url: str) -> dict[str, str]:
    skill_texts: dict[str, str] = {}
    async with httpx.AsyncClient() as http:
        for key, path in _SKILL_PATHS:
            try:
                resp = await http.get(f"{base_url}{path}", timeout=5.0)
                resp.raise_for_status()
                skill_texts[key] = resp.text
            except Exception:
                skill_texts[key] = ""
    return skill_texts
