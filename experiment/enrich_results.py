"""Enrich experiment results with Langfuse trace data and plot timelines.

Usage:
    python experiment/benchmark.py --input experiment/results.json --output experiment/results_enriched.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import pathlib
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

TRACE_LOOKUP_WINDOW_S = 60


def _load_env_file(path: pathlib.Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", ";")) or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if not key or key in os.environ:
            continue
        if value.startswith(("'", '"')) and value.endswith(("'", '"')):
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].strip()
        os.environ[key] = value


def _load_environment() -> None:
    root = pathlib.Path(__file__).parent.parent
    _load_env_file(root / ".env")


def _resolve_lf_creds() -> tuple[str, str, str]:
    _load_environment()
    public_key = os.environ.get("LANGFUSE_PUBLIC_KEY", "")
    secret_key = os.environ.get("LANGFUSE_SECRET_KEY", "")
    host = os.environ.get("LANGFUSE_HOST") or os.environ.get("LANGFUSE_BASE_URL") or "https://cloud.langfuse.com"
    if not public_key or not secret_key:
        print(
            "[error] Missing Langfuse credentials. Set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY.",
            file=sys.stderr,
        )
        sys.exit(1)
    return public_key, secret_key, host


def _base(host: str) -> str:
    return f"{host.rstrip('/')}/api/public"


async def _get(client: httpx.AsyncClient, host: str, path: str, params: dict | None = None) -> Any:
    resp = await client.get(f"{_base(host)}{path}", params=params, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def _dt_diff_s(a: str | None, b: str | None) -> float | None:
    da, db = _parse_dt(a), _parse_dt(b)
    if da is None or db is None:
        return None
    return round((db - da).total_seconds(), 3)


async def _find_trace(
    client: httpx.AsyncClient,
    host: str,
    result_timestamp: str,
    window_s: int,
) -> dict | None:
    ts = datetime.fromisoformat(result_timestamp)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)

    from_ts = (ts - timedelta(seconds=window_s)).strftime("%Y-%m-%dT%H:%M:%SZ")
    to_ts = (ts + timedelta(seconds=window_s * 2)).strftime("%Y-%m-%dT%H:%M:%SZ")

    data = await _get(
        client,
        host,
        "/traces",
        params={
            "fromTimestamp": from_ts,
            "toTimestamp": to_ts,
            "fields": "core,io,scores,metrics",
            "limit": 50,
            "orderBy": "timestamp.asc",
        },
    )
    candidates = data.get("data", [])
    if not candidates:
        return None

    def _delta(trace: dict) -> float:
        raw = trace.get("timestamp", "")
        if not raw:
            return float("inf")
        parsed = _parse_dt(raw)
        if parsed is None:
            return float("inf")
        diff = (parsed - ts).total_seconds()
        return abs(diff) if diff >= -5 else float("inf")

    best = min(candidates, key=_delta)
    return None if _delta(best) == float("inf") else best


async def _get_trace_full(client: httpx.AsyncClient, host: str, trace_id: str) -> dict:
    return await _get(client, host, f"/traces/{trace_id}")


def _extract_generation(obs: dict) -> dict:
    usage = obs.get("usageDetails") or obs.get("usage") or {}
    costs = obs.get("costDetails") or {}
    start = obs.get("startTime")
    end = obs.get("endTime")
    completion_start = obs.get("completionStartTime")

    return {
        "observation_id": obs.get("id"),
        "name": obs.get("name"),
        "model": obs.get("model") or obs.get("providedModelName"),
        "start_time": start,
        "end_time": end,
        "completion_start_time": completion_start,
        "latency_s": _dt_diff_s(start, end),
        "t_waiting_s": _dt_diff_s(start, completion_start),
        "t_generating_s": _dt_diff_s(completion_start, end),
        "time_to_first_token_s": obs.get("timeToFirstToken"),
        "input_tokens": usage.get("input") or obs.get("inputUsage"),
        "output_tokens": usage.get("output") or obs.get("outputUsage"),
        "total_tokens": usage.get("total") or obs.get("totalUsage"),
        "input_cache_creation": usage.get("input_cache_creation", 0),
        "input_cache_read": usage.get("input_cache_read", 0),
        "input_cost_usd": costs.get("input"),
        "output_cost_usd": costs.get("output"),
        "total_cost_usd": costs.get("total") or obs.get("totalCost"),
    }


def _process_full_trace(full_trace: dict) -> dict:
    trace_obj = full_trace.get("trace", full_trace)
    observations = full_trace.get("observations") or trace_obj.get("observations") or []
    gens_raw = sorted(
        [obs for obs in observations if obs.get("type") == "GENERATION"],
        key=lambda obs: obs.get("startTime", ""),
    )
    span_raw = next((obs for obs in observations if obs.get("type") == "SPAN"), None)
    generations = [_extract_generation(gen) for gen in gens_raw]

    mcp_gaps_s: list[float] = []
    for i in range(len(gens_raw) - 1):
        gap = _dt_diff_s(gens_raw[i].get("endTime"), gens_raw[i + 1].get("startTime"))
        if gap is not None:
            mcp_gaps_s.append(gap)

    total_input_tokens = sum(gen["input_tokens"] or 0 for gen in generations)
    total_output_tokens = sum(gen["output_tokens"] or 0 for gen in generations)
    total_tokens = sum(gen["total_tokens"] or 0 for gen in generations)
    total_cost_usd = round(sum(gen["total_cost_usd"] or 0 for gen in generations), 6)
    t_llm_total_s = round(sum(gen["latency_s"] or 0 for gen in generations), 3)
    t_mcp_total_s = round(sum(mcp_gaps_s), 3)
    langfuse_latency_s = trace_obj.get("latency") or (span_raw.get("latency") if span_raw else None)
    t_orch_s = (
        round(langfuse_latency_s - t_llm_total_s - t_mcp_total_s, 3)
        if langfuse_latency_s is not None
        else None
    )

    return {
        "trace_id": trace_obj.get("id"),
        "matched": True,
        "langfuse_latency_s": langfuse_latency_s,
        "t_llm_total_s": t_llm_total_s,
        "t_mcp_total_s": t_mcp_total_s,
        "t_orch_s": t_orch_s,
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens,
        "total_tokens": total_tokens,
        "total_cost_usd": total_cost_usd,
        "n_generations": len(generations),
        "mcp_gaps_s": mcp_gaps_s,
        "generations": generations,
        "input_tokens_per_turn": [gen["input_tokens"] for gen in generations],
        "output_tokens_per_turn": [gen["output_tokens"] for gen in generations],
        "latency_s_per_turn": [gen["latency_s"] for gen in generations],
        "t_waiting_s_per_turn": [gen["t_waiting_s"] for gen in generations],
        "t_generating_s_per_turn": [gen["t_generating_s"] for gen in generations],
        "raw_trace": full_trace,
    }


def _load_results(path: pathlib.Path) -> list[dict]:
    raw_text = path.read_text(encoding="utf-8").strip()
    if not raw_text:
        return []
    if raw_text.startswith("["):
        return json.loads(raw_text)
    return [json.loads(line) for line in raw_text.splitlines() if line.strip()]


async def enrich(input_path: pathlib.Path, output_path: pathlib.Path) -> None:
    if not input_path.exists():
        print(f"[error] Input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    public_key, secret_key, host = _resolve_lf_creds()
    results = _load_results(input_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"\n  Input   : {input_path}  ({len(results)} entries)")
    print(f"  Output  : {output_path}")
    print(f"  Langfuse: {_base(host)}\n")

    enriched: list[dict] = []
    async with httpx.AsyncClient(auth=(public_key, secret_key)) as client:
        for i, entry in enumerate(results, 1):
            pid = entry.get("problem_id", "?")
            ts = entry.get("timestamp", "")
            print(f"  [{i}/{len(results)}] {pid} ... ", end="", flush=True)

            langfuse_block: dict[str, Any] = {"trace_id": None, "matched": False}
            try:
                trace_id = entry.get("langfuse_trace_id")
                if not trace_id:
                    trace_stub = await _find_trace(client, host, ts, TRACE_LOOKUP_WINDOW_S)
                    trace_id = trace_stub["id"] if trace_stub else None

                if trace_id is None:
                    print("no Langfuse trace found")
                else:
                    full_trace = await _get_trace_full(client, host, trace_id)
                    langfuse_block = _process_full_trace(full_trace)
                    print(
                        "OK  "
                        f"tokens={langfuse_block['total_tokens']}  "
                        f"cost=${langfuse_block['total_cost_usd']:.5f}  "
                        f"lat={langfuse_block['langfuse_latency_s']:.1f}s  "
                        f"turns={langfuse_block['n_generations']}"
                    )
            except Exception as exc:
                langfuse_block["error"] = str(exc)
                print(f"ERROR: {exc}")

            enriched.append({**entry, "langfuse": langfuse_block})

    output_path.write_text(
        json.dumps(enriched, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    print(f"\n  Written {len(enriched)} records to {output_path}\n")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Enrich experiment results with Langfuse trace data.")
    parser.add_argument("--input", required=True, help="Path to input results JSON/JSONL")
    parser.add_argument("--output", required=True, help="Path to output enriched JSON")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    asyncio.run(enrich(pathlib.Path(args.input), pathlib.Path(args.output)))


if __name__ == "__main__":
    main()
