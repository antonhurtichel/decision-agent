"""Runtime configuration for the chat backend."""

from __future__ import annotations

import os
import json
import shlex
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from langfuse import get_client
from langfuse.langchain import CallbackHandler


def load_environment() -> None:
    """Load .env files walking up from package dir to the repo root."""
    package_dir = Path(__file__).resolve().parent
    for env_dir in _candidate_env_dirs(package_dir):
        load_dotenv(env_dir / ".env")
    if os.environ.get("LANGFUSE_BASE_URL") and not os.environ.get("LANGFUSE_HOST"):
        os.environ["LANGFUSE_HOST"] = os.environ["LANGFUSE_BASE_URL"]


def _candidate_env_dirs(package_dir: Path) -> list[Path]:
    dirs: list[Path] = []
    seen: set[Path] = set()
    for path in (Path.cwd(), package_dir, *package_dir.parents):
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        dirs.append(resolved)
        if (resolved / ".git").exists():
            break
    return dirs


def temperature_from_env() -> float:
    raw = os.environ.get("CHAT_TEMPERATURE", "0").strip()
    try:
        return float(raw)
    except ValueError as e:
        msg = f"CHAT_TEMPERATURE must be a number, got {raw!r}"
        raise ValueError(msg) from e


def openrouter_model_from_env() -> str:
    model = os.environ.get("OPENROUTER_MODEL", "").strip()
    if not model:
        raise ValueError("OPENROUTER_MODEL is required")
    return model


def openrouter_provider_from_env() -> dict[str, Any] | None:
    raw = os.environ.get("OPENROUTER_PROVIDER", "").strip()
    if not raw:
        return None
    if raw.startswith("{"):
        try:
            provider = json.loads(raw)
        except json.JSONDecodeError as e:
            msg = f"OPENROUTER_PROVIDER must be valid JSON when it starts with '{{': {raw!r}"
            raise ValueError(msg) from e
        if not isinstance(provider, dict):
            raise ValueError("OPENROUTER_PROVIDER JSON must be an object")
        return provider
    return {"order": [raw]}


def build_llm(callbacks: list[Any] | None = None) -> ChatOpenAI:
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY is required")

    default_headers = {}
    if site_url := os.environ.get("OPENROUTER_SITE_URL"):
        default_headers["HTTP-Referer"] = site_url
    if site_name := os.environ.get("OPENROUTER_SITE_NAME"):
        default_headers["X-Title"] = site_name
    extra_body = {}
    if provider := openrouter_provider_from_env():
        extra_body["provider"] = provider

    return ChatOpenAI(
        api_key=api_key,
        base_url=os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        model=openrouter_model_from_env(),
        temperature=temperature_from_env(),
        default_headers=default_headers or None,
        extra_body=extra_body or None,
        callbacks=callbacks,
    )


def get_langfuse_handler() -> CallbackHandler:
    get_client()
    return CallbackHandler()


def get_langfuse_trace_id() -> str:
    return get_client().create_trace_id()


def mcp_base_url_from_env() -> str:
    mcp_url = os.environ.get("MCP_URL", "http://127.0.0.1:8000/mcp").rstrip("/")
    return mcp_url[: mcp_url.rfind("/")]


def build_mcp_client() -> MultiServerMCPClient:
    """Build MultiServerMCPClient from environment (stdio or streamable HTTP)."""
    transport = os.environ.get("MCP_TRANSPORT", "streamable_http").lower().strip()

    if transport == "stdio":
        cmd = os.environ.get("MCP_STDIO_COMMAND", "").strip()
        if not cmd:
            raise ValueError(
                "MCP_TRANSPORT=stdio requires MCP_STDIO_COMMAND (e.g. 'uv run python -m my_mcp_server').",
            )
        parts = shlex.split(cmd)
        return MultiServerMCPClient(
            {
                "local": {
                    "command": parts[0],
                    "args": parts[1:],
                    "env": {**os.environ},
                    "transport": "stdio",
                },
            },
        )

    if transport in ("streamable_http", "http"):
        url = os.environ.get("MCP_URL", "http://127.0.0.1:8000/mcp").rstrip("/")
        return MultiServerMCPClient(
            {
                "local": {
                    "url": url,
                    "transport": "streamable_http",
                },
            },
        )

    if transport == "sse":
        url = os.environ.get("MCP_URL", "http://127.0.0.1:8000/sse").rstrip("/")
        return MultiServerMCPClient(
            {
                "local": {
                    "url": url,
                    "transport": "sse",
                },
            },
        )

    raise ValueError(
        f"Unknown MCP_TRANSPORT={transport!r}. Use streamable_http, sse, or stdio.",
    )
