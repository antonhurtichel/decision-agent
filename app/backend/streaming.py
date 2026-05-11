"""SSE streaming and tracing for chat sessions."""

from __future__ import annotations

import json
import os
import time
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any

import httpx
from langfuse import get_client, propagate_attributes
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph.state import CompiledStateGraph


async def stream_chat(
    question: str,
    session_id: str,
    sessions: dict[str, dict[str, Any]],
    http: httpx.AsyncClient,
    graph_url: str,
    problem_id: str | None = None,
) -> AsyncIterator[str]:
    sess = sessions[session_id]
    agent: CompiledStateGraph = sess["agent"]
    chat_history: list = sess["chat_history"]
    trace_ctx: dict[str, str] = sess["trace_ctx"]
    flags: dict = sess["flags"]
    sess["query_index"] += 1
    query_index: int = sess["query_index"]

    human_message = HumanMessage(content=question)
    human_message.additional_kwargs = {"timestamp": datetime.now().isoformat()}
    chat_history.append(human_message)

    tool_inputs: dict[str, Any] = {}
    tool_start_times: dict[str, float] = {}
    final_output: str | None = None

    mcp_error_limit = int(os.environ.get("MCP_CONSECUTIVE_ERROR_LIMIT", "3"))
    consecutive_mcp_errors = 0
    total_tool_errors = 0
    last_failed_tool: str = "unknown"
    aborted_due_to_errors = False

    trace_metadata: dict[str, Any] = {**flags}
    if problem_id:
        trace_metadata["problem_id"] = problem_id

    langfuse = get_client()
    with propagate_attributes(
        session_id=session_id,
        trace_name="mcp_chat",
    ):
        with langfuse.start_as_current_observation(
            as_type="span",
            name="mcp_chat",
            trace_context=trace_ctx,
        ) as span:
            async for event in _stream_agent_events(
                agent=agent,
                chat_history=chat_history,
                recursion_limit=int(os.environ.get("LANGGRAPH_RECURSION_LIMIT", "50")),
                trace_metadata=trace_metadata,
                question=question,
                query_index=query_index,
                tool_inputs=tool_inputs,
                tool_start_times=tool_start_times,
                http=http,
                graph_url=graph_url,
                span=span,
                langfuse=langfuse,
                mcp_error_limit=mcp_error_limit,
                trace_id=trace_ctx.get("trace_id", ""),
            ):
                if event["kind"] == "payload":
                    yield event["value"]
                elif event["kind"] == "state":
                    final_output = event["final_output"]
                    consecutive_mcp_errors = event["consecutive_mcp_errors"]
                    total_tool_errors = event["total_tool_errors"]
                    last_failed_tool = event["last_failed_tool"]
                    aborted_due_to_errors = event["aborted_due_to_errors"]

    if aborted_due_to_errors:
        abort_payload = {
            "tool": last_failed_tool,
            "consecutive_errors": consecutive_mcp_errors,
        }
        yield _sse("mcp_abort", abort_payload)
    else:
        yield _sse("message", {"text": final_output or "No response found"})


async def _stream_agent_events(
    agent: CompiledStateGraph,
    chat_history: list,
    recursion_limit: int,
    trace_metadata: dict[str, Any],
    question: str,
    query_index: int,
    tool_inputs: dict[str, Any],
    tool_start_times: dict[str, float],
    http: httpx.AsyncClient,
    graph_url: str,
    span: Any,
    langfuse: Any,
    mcp_error_limit: int,
    trace_id: str,
) -> AsyncIterator[dict[str, Any]]:
    consecutive_mcp_errors = 0
    total_tool_errors = 0
    last_failed_tool: str = "unknown"
    aborted_due_to_errors = False
    final_output: str | None = None

    span.update(name=f"query {query_index}", input=question, metadata=trace_metadata)
    yield {"kind": "payload", "value": _sse("trace_id", {"trace_id": trace_id})}

    async for event in agent.astream_events(
        {"messages": chat_history},
        config={"recursion_limit": recursion_limit},
        version="v2",
    ):
        kind = event["event"]
        name = event.get("name", "")

        if kind == "on_tool_start":
            tool_inputs[event["run_id"]] = event["data"].get("input", {})
            tool_start_times[event["run_id"]] = time.perf_counter()

        elif kind == "on_tool_end":
            consecutive_mcp_errors = 0
            yield {"kind": "payload", "value": _tool_end_event(event, name, tool_inputs, tool_start_times)}
            async for graph_event in _graph_events(http, graph_url):
                yield {"kind": "payload", "value": graph_event}

        elif kind == "on_tool_error":
            consecutive_mcp_errors += 1
            total_tool_errors += 1
            last_failed_tool = name or "unknown"
            yield {
                "kind": "payload",
                "value": _tool_error_event(event, last_failed_tool, tool_inputs, tool_start_times, langfuse),
            }

            if consecutive_mcp_errors >= mcp_error_limit:
                aborted_due_to_errors = True
                break

            async for graph_event in _graph_events(http, graph_url):
                yield {"kind": "payload", "value": graph_event}

        elif kind == "on_chain_end" and name == "LangGraph":
            final_output = _append_new_messages(event, chat_history) or final_output

    _update_span_status(
        span=span,
        final_output=final_output,
        aborted_due_to_errors=aborted_due_to_errors,
        consecutive_mcp_errors=consecutive_mcp_errors,
        total_tool_errors=total_tool_errors,
        last_failed_tool=last_failed_tool,
    )

    yield {
        "kind": "state",
        "final_output": final_output,
        "aborted_due_to_errors": aborted_due_to_errors,
        "consecutive_mcp_errors": consecutive_mcp_errors,
        "total_tool_errors": total_tool_errors,
        "last_failed_tool": last_failed_tool,
    }


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _tool_end_event(
    event: dict[str, Any],
    name: str,
    tool_inputs: dict[str, Any],
    tool_start_times: dict[str, float],
) -> str:
    t_end = time.perf_counter()
    latency_ms = round((t_end - tool_start_times.pop(event["run_id"], t_end)) * 1000, 1)
    raw_inp = tool_inputs.pop(event["run_id"], {})
    inp = {k: v for k, v in raw_inp.items() if k != "runtime"}
    raw = event["data"].get("output")
    output_str = raw.content if hasattr(raw, "content") else str(raw)
    try:
        output = json.loads(output_str)
    except (json.JSONDecodeError, TypeError):
        output = output_str
    payload = {"tool": name, "latency_ms": latency_ms, "result": {"input": inp, "output": output}}
    return _sse("tool_call", payload)


def _tool_error_event(
    event: dict[str, Any],
    tool_name: str,
    tool_inputs: dict[str, Any],
    tool_start_times: dict[str, float],
    langfuse: Any,
) -> str:
    t_end = time.perf_counter()
    latency_ms = round((t_end - tool_start_times.pop(event["run_id"], t_end)) * 1000, 1)
    raw_inp = tool_inputs.pop(event["run_id"], {})
    inp = {k: v for k, v in raw_inp.items() if k != "runtime"}
    error = event["data"].get("error")
    error_str = str(error) if error else "Unknown error"

    with langfuse.start_as_current_observation(as_type="tool", name=tool_name) as tool_obs:
        tool_obs.update(
            input=inp,
            output=error_str,
            level="ERROR",
            status_message=error_str,
        )

    payload = {
        "tool": tool_name,
        "latency_ms": latency_ms,
        "result": {"input": inp, "error": error_str},
    }
    return _sse("tool_call", payload)


async def _graph_events(http: httpx.AsyncClient, graph_url: str) -> AsyncIterator[str]:
    try:
        resp = await http.get(graph_url)
        if resp.is_success:
            yield f"event: graph\ndata: {resp.text}\n\n"
    except Exception:
        pass


def _append_new_messages(event: dict[str, Any], chat_history: list) -> str | None:
    final_output: str | None = None
    messages = event["data"].get("output", {}).get("messages", [])
    for msg in messages:
        if msg in chat_history:
            continue
        msg.additional_kwargs = {"timestamp": datetime.now().isoformat()}
        chat_history.append(msg)
        if isinstance(msg, AIMessage) and msg.content:
            final_output = _message_text(msg.content)
    return final_output


def _message_text(content: Any) -> str:
    if isinstance(content, list):
        texts = [b["text"] for b in content if isinstance(b, dict) and b.get("type") == "text"]
        return "".join(texts)
    return str(content)


def _update_span_status(
    span: Any,
    final_output: str | None,
    aborted_due_to_errors: bool,
    consecutive_mcp_errors: int,
    total_tool_errors: int,
    last_failed_tool: str,
) -> None:
    if final_output is not None:
        span.update(output=final_output)

    if aborted_due_to_errors:
        span.update(
            level="ERROR",
            status_message=(
                f"Aborted after {consecutive_mcp_errors} consecutive errors in tool '{last_failed_tool}'"
            ),
        )
    elif total_tool_errors > 0:
        span.update(
            level="ERROR",
            status_message=f"Completed with {total_tool_errors} tool error(s) but recovered",
        )
