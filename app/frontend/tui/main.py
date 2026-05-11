"""Terminal chat loop: thin HTTP client talking to the backend on port 8001."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from typing import Any

import httpx
from dotenv import load_dotenv
from prompt_toolkit import PromptSession
from prompt_toolkit.formatted_text import HTML

_ALL_FLAGS = (
    "nodearcs_granular",
    "nodearcs_batch",
    "params_noflat",
    "params_noflat_batch",
    "params_flat",
    "params_flat_batch",
    "coding",
    "skill",
)


def _backend_url() -> str:
    return os.environ.get("BACKEND_URL", "http://127.0.0.1:8001").rstrip("/")


async def new_session(http: httpx.AsyncClient, flags: dict[str, bool] | None = None) -> str:
    resp = await http.post(f"{_backend_url()}/chat/new-session", json=flags or {})
    resp.raise_for_status()
    data = resp.json()
    if data.get("warning"):
        print(f"Warning: {data['warning']}")
    return data["session_id"]


async def clear_history(http: httpx.AsyncClient, session_id: str) -> None:
    await http.delete(f"{_backend_url()}/chat/history", params={"session_id": session_id})


def _parse_sse_lines(raw: str) -> list[tuple[str, Any]]:
    """Parse a raw SSE chunk into a list of (event_name, parsed_data) tuples."""
    events: list[tuple[str, Any]] = []
    current_event: str = "message"
    current_data: list[str] = []

    for line in raw.splitlines():
        if line.startswith("event:"):
            current_event = line[len("event:"):].strip()
        elif line.startswith("data:"):
            current_data.append(line[len("data:"):].strip())
        elif line == "":
            if current_data:
                raw_data = "\n".join(current_data)
                try:
                    parsed = json.loads(raw_data)
                except json.JSONDecodeError:
                    parsed = raw_data
                events.append((current_event, parsed))
            current_event = "message"
            current_data = []

    return events


async def stream_question(
    http: httpx.AsyncClient,
    session_id: str,
    question: str,
    show_json: bool,
    local_history: list[dict[str, Any]],
) -> None:
    payload = {"message": question, "session_id": session_id}
    local_history.append({"role": "user", "content": question})

    print()
    tools_seen: list[dict[str, Any]] = []
    final_text: str | None = None

    async with http.stream(
        "POST",
        f"{_backend_url()}/chat/",
        json=payload,
        timeout=httpx.Timeout(None),
    ) as resp:
        resp.raise_for_status()
        buffer = ""
        async for chunk in resp.aiter_text():
            buffer += chunk
            # Process complete SSE blocks (terminated by blank line)
            while "\n\n" in buffer:
                block, buffer = buffer.split("\n\n", 1)
                for event_name, data in _parse_sse_lines(block + "\n\n"):
                    if event_name == "tool_call":
                        tools_seen.append(data)
                    elif event_name == "message":
                        final_text = data.get("text") if isinstance(data, dict) else str(data)
                    elif event_name == "mcp_abort":
                        tool = data.get("tool", "unknown") if isinstance(data, dict) else "unknown"
                        errs = data.get("consecutive_errors", "?") if isinstance(data, dict) else "?"
                        print(f"\n[Aborted] Tool '{tool}' failed {errs} times consecutively.")

    print("—" * 50)
    if tools_seen:
        print("Tools:")
        for t in tools_seen:
            print(f"  - {t.get('tool', '?')}", end="")
            ms = t.get("latency_ms")
            if ms is not None:
                print(f"  ({ms} ms)", end="")
            print()
            if show_json:
                result = t.get("result", {})
                print(f"    input:  {json.dumps(result.get('input', {}), indent=4, ensure_ascii=False)}")
                out = result.get("output") or result.get("error")
                print(f"    output: {json.dumps(out, indent=4, ensure_ascii=False) if isinstance(out, (dict, list)) else out}")

    print(final_text or "No response found")
    print("—" * 50)

    if final_text:
        local_history.append({"role": "assistant", "content": final_text})


def _print_history(history: list[dict[str, Any]]) -> None:
    print("\n" + "=" * 60)
    for i, entry in enumerate(history):
        role = entry["role"].capitalize()
        print(f"\n[{i + 1}] {role}:\n{entry['content']}")
    print("=" * 60 + "\n")


async def interactive_session(flags: dict[str, bool]) -> None:
    load_dotenv()

    async with httpx.AsyncClient(timeout=httpx.Timeout(None)) as http:
        print(f"Connecting to backend at {_backend_url()}…")
        session_id = await new_session(http, flags)
        active = [k for k, v in flags.items() if v]
        print(f"Session ready (id: {session_id[:8]}…)" + (f"  flags: {', '.join(active)}" if active else ""))
        print("\nCommands: exit | clear | history | json | !json | multiline (multiline on) | !multiline (multiline off)\n")

        local_history: list[dict[str, Any]] = []
        show_json = False
        multiline = False
        session_sl = PromptSession()
        session_ml = PromptSession()

        while True:
            try:
                if multiline:
                    prompt_msg = HTML("\n<ansigreen>[ML]</ansigreen> You (Esc+Enter to send): ")
                    line = await session_ml.prompt_async(
                        prompt_msg,
                        multiline=True,
                        prompt_continuation=lambda w, ln, ws: " " * w,
                    )
                else:
                    line = await session_sl.prompt_async("\nYou: ")
            except (EOFError, KeyboardInterrupt):
                print()
                break

            line = line.strip()
            if not line:
                continue
            lowered = line.lower()
            if lowered == "exit":
                break
            if lowered == "clear":
                session_id = await new_session(http, flags)
                local_history.clear()
                print(f"New session (id: {session_id[:8]}…)")
                continue
            if lowered == "history":
                _print_history(local_history)
                continue
            if lowered == "json":
                show_json = True
                print("JSON debug ON.")
                continue
            if lowered == "!json":
                show_json = False
                print("JSON debug OFF.")
                continue
            if lowered == "multiline":
                multiline = True
                print("Multiline ON. Paste freely, press Esc then Enter (or Alt+Enter) to send.")
                continue
            if lowered == "!multiline":
                multiline = False
                print("Multiline OFF.")
                continue

            try:
                await stream_question(http, session_id, line, show_json, local_history)
            except httpx.HTTPStatusError as e:
                print(f"\nHTTP error {e.response.status_code}: {e.response.text}")
            except Exception as e:
                print(f"\nError: {e}")


def _parse_args() -> dict[str, bool]:
    parser = argparse.ArgumentParser(
        description="TUI chat client for the prototype backend.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Capability flags (at least one nodearcs_* AND one params_* required for diagram tools):\n"
            "  --nodearcs-granular   individual add/delete node & arc tools\n"
            "  --nodearcs-batch      build_graph (create full graph in one call)\n"
            "  --params-noflat       set_cpt_noflat / set_utility_table_noflat\n"
            "  --params-noflat-batch set_tables_noflat_batch\n"
            "  --params-flat         set_cpt_flat / set_utility_table_flat\n"
            "  --params-flat-batch   set_tables_flat_batch\n"
            "  --coding              execute_code\n"
            "  --skill               inject workflow skill text into the system prompt\n\n"
            "Examples:\n"
            "  uv run python main.py --nodearcs-batch --params-noflat-batch --skill\n"
            "  uv run python main.py --coding\n"
        ),
    )
    for flag in _ALL_FLAGS:
        parser.add_argument(f"--{flag.replace('_', '-')}", action="store_true", default=False)
    ns = parser.parse_args()
    return {flag: getattr(ns, flag.replace("-", "_")) for flag in _ALL_FLAGS}


def main() -> None:
    flags = _parse_args()
    asyncio.run(interactive_session(flags))


if __name__ == "__main__":
    main()
