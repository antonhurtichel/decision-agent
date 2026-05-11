import json
import logging
import pathlib

from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from .tools.arcs import router as arcs_router
from .tools.execute import router as execute_router
from .tools.graph import router as graph_router
from .tools.graph_batch import router as graph_batch_router
from .tools.inference import router as inference_router
from .tools.nodes import router as nodes_router
from .tools.params import router as cpt_router
from .tools.params_flat import router as cpt_flat_router

load_dotenv()

# ── MCP call logging ──────────────────────────────────────────────────────────
LOG_MCP_IO: bool = True  # set False to hide input/output JSON
# ─────────────────────────────────────────────────────────────────────────────

logger = logging.getLogger("mcp.calls")
logging.basicConfig(level=logging.INFO, format="%(message)s")

# Lazy cache: operation_id → full description (built once from the OpenAPI schema)
_tool_desc_cache: dict[str, str] | None = None


def _get_tool_descriptions() -> dict[str, str]:
    """Return a map of operationId → description from the app's OpenAPI schema."""
    global _tool_desc_cache
    if _tool_desc_cache is not None:
        return _tool_desc_cache
    result: dict[str, str] = {}
    try:
        schema = app.openapi()
        for path_item in schema.get("paths", {}).values():
            for method, operation in path_item.items():
                if method not in ("get", "post", "put", "patch", "delete"):
                    continue
                op_id = operation.get("operationId", "")
                description = operation.get("description") or operation.get("summary", "")
                if op_id and description:
                    result[op_id] = description
    except Exception:
        pass
    _tool_desc_cache = result
    return result


def _enrich_validation_error(resp_body: bytes, tool_name: str) -> bytes:
    """If the MCP response contains a validation error, append the tool's description."""
    try:
        resp_json = json.loads(resp_body)
    except Exception:
        return resp_body

    descriptions = _get_tool_descriptions()
    desc = descriptions.get(tool_name, "")
    if not desc:
        return resp_body

    hint = f"\n\n--- Tool description (use this to fix the input) ---\n{desc}"
    modified = False

    # Format 1: JSON-RPC error object  {"error": {"message": "Input validation error: ..."}}
    error_obj = resp_json.get("error")
    if isinstance(error_obj, dict):
        msg = error_obj.get("message", "")
        if "validation error" in msg.lower():
            error_obj["message"] = msg + hint
            modified = True

    # Format 2: tool result with isError  {"result": {"content": [{"type": "text", "text": "..."}], "isError": true}}
    result = resp_json.get("result", {})
    if isinstance(result, dict) and result.get("isError"):
        for item in result.get("content", []):
            if isinstance(item, dict) and item.get("type") == "text":
                text = item.get("text", "")
                if "validation error" in text.lower():
                    item["text"] = text + hint
                    modified = True

    if modified:
        return json.dumps(resp_json, ensure_ascii=False).encode()
    return resp_body


class MCPLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method == "POST" and request.url.path.startswith("/mcp"):
            body_bytes = await request.body()

            # Rebuild a receivable body so downstream handlers still get it
            async def receive():
                return {"type": "http.request", "body": body_bytes, "more_body": False}

            request = Request(request.scope, receive)

            try:
                payload = json.loads(body_bytes)
            except Exception:
                payload = {}

            method = payload.get("method", "")
            params = payload.get("params", {})

            # MCP tool calls arrive as method="tools/call"
            if method == "tools/call":
                tool_name = params.get("name", "<unknown>")
                tool_input = params.get("arguments", params.get("input", {}))

                logger.info("\n" + "─" * 60)
                logger.info(f"  TOOL CALL  ▶  {tool_name}")
                if LOG_MCP_IO:
                    logger.info("  Input:")
                    logger.info(json.dumps(tool_input, indent=4, ensure_ascii=False))

                response = await call_next(request)

                # Always buffer so we can enrich validation errors and optionally log
                resp_body = b""
                async for chunk in response.body_iterator:
                    resp_body += chunk

                resp_body = _enrich_validation_error(resp_body, tool_name)

                if LOG_MCP_IO:
                    try:
                        resp_json = json.loads(resp_body)
                        output = resp_json.get("result", {}).get("content", resp_json.get("result", resp_json))
                        logger.info("  Output:")
                        logger.info(json.dumps(output, indent=4, ensure_ascii=False))
                    except Exception:
                        logger.info(f"  Output (raw): {resp_body[:500]}")
                    logger.info("─" * 60)

                headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
                return Response(
                    content=resp_body,
                    status_code=response.status_code,
                    headers=headers,
                    media_type=response.media_type,
                )

        return await call_next(request)


app = FastAPI(title="Influence Diagram API")

app.add_middleware(MCPLoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Core API routes
app.include_router(nodes_router)
app.include_router(arcs_router)
app.include_router(cpt_router)
app.include_router(cpt_flat_router)
app.include_router(graph_batch_router)
app.include_router(inference_router)
app.include_router(graph_router)
app.include_router(execute_router)

# Optional: Chat routes (only if chat module is available)
try:
    import importlib

    _chat = importlib.import_module("chat.chat")
    app.include_router(_chat.router)
except ImportError:
    pass

from fastapi.responses import PlainTextResponse  # noqa: E402
from fastapi_mcp import FastApiMCP  # noqa: E402

_SKILLS_DIR = pathlib.Path(__file__).parent / "skills"
_WORKFLOW_GENERAL: str = (_SKILLS_DIR / "skill_general.md").read_text(encoding="utf-8")
_WORKFLOW_BY_FLAG: dict[str, str] = {
    "nodearcs_granular": (_SKILLS_DIR / "skill_nodearcs_granular.md").read_text(encoding="utf-8"),
    "nodearcs_batch": (_SKILLS_DIR / "skill_nodearcs_batch.md").read_text(encoding="utf-8"),
    "params_noflat": (_SKILLS_DIR / "skill_params_noflat.md").read_text(encoding="utf-8"),
    "params_noflat_batch": (_SKILLS_DIR / "skill_params_noflat_batch.md").read_text(encoding="utf-8"),
    "params_flat": (_SKILLS_DIR / "skill_params_flat.md").read_text(encoding="utf-8"),
    "params_flat_batch": (_SKILLS_DIR / "skill_params_flat_batch.md").read_text(encoding="utf-8"),
    "coding": (_SKILLS_DIR / "skill_coding.md").read_text(encoding="utf-8"),
}

mcp = FastApiMCP(app)


@app.get("/workflow/general", tags=["meta"], response_class=PlainTextResponse)
async def get_workflow_general() -> str:
    """Return the general decision-analysis workflow guide."""
    return _WORKFLOW_GENERAL


@app.get("/workflow/{flag}", tags=["meta"], response_class=PlainTextResponse)
async def get_workflow_flag(flag: str) -> str:
    """Return the workflow guide for a specific capability flag."""
    return _WORKFLOW_BY_FLAG.get(flag, "")


# mount() is SSE-only (GET /mcp + POST /mcp/messages/). LangChain streamable_http
# expects POST on /mcp — use mount_http() instead.
mcp.mount_http()
