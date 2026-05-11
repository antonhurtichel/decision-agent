"""Experiment runner: LLM-only vs LLM+MCP (pyAgrum).

Usage
-----
Flags are passed directly as CLI args and sent to the backend per-problem via
POST /chat/new-session. A single backend instance handles all conditions.

    # Terminal A — MCP server (always needed when using tools)
    #   uv run uvicorn mcp_server.main:app --port 8000

    # Terminal B — single backend (serves all conditions)
    #   uv run uvicorn backend.main:app --port 8001

    # batch node/arcs + flat params + coding + skill
    python experiment/run_experiment.py --backend http://localhost:8001 \\
        --nodearcs-batch --params-flat --coding --skill

    # batch node/arcs + batch-flat params
    python experiment/run_experiment.py --backend http://localhost:8001 \\
        --nodearcs-batch --params-flat-batch --skill

    # granular node/arcs + individual flat params
    python experiment/run_experiment.py --backend http://localhost:8001 \\
        --nodearcs-granular --params-flat --skill

    # granular node/arcs + explicit-row batch params
    python experiment/run_experiment.py --backend http://localhost:8001 \\
        --nodearcs-granular --params-noflat-batch --skill

    # coding only
    python experiment/run_experiment.py --backend http://localhost:8001 \\
        --coding --skill

    # no tools, no skill: default when no capability flags are provided
    python experiment/run_experiment.py --backend http://localhost:8001

Results are appended to experiment/results.json (a JSON array, safe to interrupt).
A plain-text summary is printed to stdout at the end.

Options
-------
--backend           URL of the backend instance (default: http://localhost:8001)
--nodearcs-granular Enable individual node/arc tools (default: false)
--nodearcs-batch    Enable build_graph (default: false)
--params-noflat     Enable explicit-row CPT/utility tools (default: false)
--params-noflat-batch
                    Enable explicit-row batch table tool (default: false)
--params-flat       Enable individual flat CPT/utility tools (default: false)
--params-flat-batch Enable batch-flat table tool (default: false)
--coding            Enable execute_code tool (default: false)
--skill             Include general + active-flag skill guides (default: false)
--problems          Space-separated list of problem IDs to run (default: all)
--repeats           How many times to run each problem (default: 1)
--output            Path to the JSON output file (default: experiment/results.json)
--timeout           Seconds to wait for a full response (default: 3600)
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import pathlib
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

import httpx

# ---------------------------------------------------------------------------
# Problem catalogue
# ---------------------------------------------------------------------------

_PROBLEMS_DIR = pathlib.Path(__file__).parent.parent / "problems"

PROBLEM_CATALOGUE: dict[str, pathlib.Path] = {p.stem: p for p in sorted(_PROBLEMS_DIR.glob("*.md"))}


# ---------------------------------------------------------------------------
# Solution checker
# ---------------------------------------------------------------------------


def _load_solution(problem_path: pathlib.Path) -> dict | None:
    """Load the *_sol.json file next to the problem .md, or None if absent."""
    sol_path = problem_path.parent / (problem_path.stem + "_sol.json")
    if not sol_path.exists():
        return None
    try:
        return json.loads(sol_path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _extract_json_block(text: str) -> dict | None:
    """Return the last ```json … ``` block parsed as dict, or None."""
    matches = re.findall(r"```json\s*(.*?)\s*```", text, re.DOTALL)
    if matches:
        try:
            return json.loads(matches[-1])
        except json.JSONDecodeError:
            pass
    # Fallback: find outermost {...} that contains "meu"
    for candidate in re.findall(r"\{[^{}]*\"meu\"[^{}]*\}", text, re.DOTALL):
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass
    return None


def _entry_matches(entry: dict, parents_include: dict, expected_optimal: str) -> bool:
    """True when entry's parents ⊇ parents_include and optimal == expected_optimal."""
    parents = entry.get("parents", {})
    for k, v in parents_include.items():
        if parents.get(k) != v:
            return False
    return entry.get("optimal") == expected_optimal


def _find_policy_entry(
    optimal_decisions: dict,
    node: str,
    parents_include: dict,
    expected_optimal: str,
) -> bool:
    """Search optimal_decisions for a matching entry. Falls back to all nodes if node name not found."""
    entries = optimal_decisions.get(node)
    if entries is not None:
        return any(_entry_matches(e, parents_include, expected_optimal) for e in entries)
    # Node name not found — search across all nodes (handles renamed variables)
    for node_entries in optimal_decisions.values():
        for e in node_entries:
            if _entry_matches(e, parents_include, expected_optimal):
                return True
    return False


def check_answer(final_answer: str | None, solution: dict) -> dict:
    """Score final_answer against solution.

    Returns a dict with keys:
        score          0.0–1.0  overall (0.5 MEU + 0.5 policy)
        meu_score      0.0 or 1.0
        policy_score   0.0–1.0
        meu_got        float | None
        meu_expected   float
        policy_details list[str]
        error          str | None  (parse failure message)
    """
    out: dict[str, Any] = {
        "score": 0.0,
        "meu_score": 0.0,
        "policy_score": 0.0,
        "meu_got": None,
        "meu_expected": solution["meu"],
        "policy_details": [],
        "error": None,
    }

    if not final_answer:
        out["error"] = "no final_answer"
        return out

    parsed = _extract_json_block(final_answer)
    if parsed is None:
        out["error"] = "no JSON block found in answer"
        return out

    # --- MEU check ---
    meu_tolerance = solution.get("meu_tolerance", 0.5)
    meu_got = parsed.get("meu")
    out["meu_got"] = meu_got
    if meu_got is not None:
        try:
            if abs(float(meu_got) - float(solution["meu"])) <= meu_tolerance:
                out["meu_score"] = 1.0
        except (TypeError, ValueError):
            pass

    # --- Policy check ---
    check_type = solution.get("check_type", "strict")
    required = solution.get("required_policies", [])
    if not required or check_type == "meu_only":
        out["policy_score"] = 1.0
        out["policy_details"] = ["(not checked)"]
    else:
        optimal_decisions = parsed.get("optimal_decisions", {})
        n_correct = 0
        details: list[str] = []
        for req in required:
            node = req["node"]
            parents_include = req.get("parents_include", {})
            expected_optimal = req["optimal"]
            ok = _find_policy_entry(optimal_decisions, node, parents_include, expected_optimal)
            if ok:
                n_correct += 1
            ctx = "|".join(f"{k}={v}" for k, v in parents_include.items()) or "∅"
            symbol = "✓" if ok else "✗"
            details.append(f"{symbol} {node}({ctx})→{expected_optimal}")
        out["policy_score"] = n_correct / len(required)
        out["policy_details"] = details

    out["score"] = 0.5 * out["meu_score"] + 0.5 * out["policy_score"]
    return out


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass
class ToolCallRecord:
    tool: str
    input: Any
    output: Any | None = None
    error: str | None = None


@dataclass
class RunResult:
    problem_id: str
    backend_url: str
    repeat_index: int
    timestamp: str
    latency_s: float
    tool_calls: list[ToolCallRecord]
    final_answer: str | None
    aborted: bool
    abort_info: dict | None = None
    error: str | None = None
    langfuse_trace_id: str | None = None
    score: float | None = None
    score_details: dict | None = None
    flags: dict | None = None

    @property
    def n_tool_calls(self) -> int:
        return len(self.tool_calls)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["n_tool_calls"] = self.n_tool_calls
        return d


# ---------------------------------------------------------------------------
# Core runner
# ---------------------------------------------------------------------------


async def run_one(
    client: httpx.AsyncClient,
    backend_url: str,
    problem_id: str,
    problem_text: str,
    flags: dict,
    repeat_index: int,
    timeout: float,
) -> RunResult:
    """Create a new session with flags, send one problem, return a RunResult."""
    session_id = ""
    try:
        sess_resp = await client.post(
            f"{backend_url}/chat/new-session",
            json=flags,
            timeout=10.0,
        )
        sess_resp.raise_for_status()
        session_payload = sess_resp.json()
        session_id = session_payload.get("session_id", "")
        if warning := session_payload.get("warning"):
            print(f"  [warn] {warning}", file=sys.stderr)
    except Exception as exc:
        print(f"  [warn] could not start new session: {exc}", file=sys.stderr)

    payload = {"message": problem_text, "session_id": session_id, "problem_id": problem_id}
    tool_calls: list[ToolCallRecord] = []
    final_answer: str | None = None
    aborted = False
    abort_info: dict | None = None
    error: str | None = None
    langfuse_trace_id: str | None = None

    t0 = time.perf_counter()
    timestamp = datetime.now(tz=timezone.utc).isoformat()

    try:
        async with client.stream(
            "POST",
            f"{backend_url}/chat/",
            json=payload,
            timeout=timeout,
        ) as resp:
            resp.raise_for_status()

            event_type: str = ""
            async for raw_line in resp.aiter_lines():
                line = raw_line.strip()

                if line.startswith("event:"):
                    event_type = line[len("event:") :].strip()
                    continue

                if not line.startswith("data:"):
                    continue

                data_str = line[len("data:") :].strip()

                if event_type == "trace_id":
                    with contextlib.suppress(json.JSONDecodeError):
                        langfuse_trace_id = json.loads(data_str).get("trace_id")

                elif event_type == "tool_call":
                    try:
                        payload_tc = json.loads(data_str)
                        result = payload_tc.get("result", {})
                        tool_calls.append(
                            ToolCallRecord(
                                tool=payload_tc.get("tool", "unknown"),
                                input=result.get("input"),
                                output=result.get("output"),
                                error=result.get("error"),
                            )
                        )
                    except json.JSONDecodeError:
                        pass

                elif event_type == "message":
                    try:
                        final_answer = json.loads(data_str).get("text")
                    except json.JSONDecodeError:
                        final_answer = data_str

                elif event_type == "mcp_abort":
                    aborted = True
                    try:
                        abort_info = json.loads(data_str)
                    except json.JSONDecodeError:
                        abort_info = {"raw": data_str}

    except Exception as exc:
        error = str(exc)

    latency_s = time.perf_counter() - t0

    return RunResult(
        problem_id=problem_id,
        backend_url=backend_url,
        repeat_index=repeat_index,
        timestamp=timestamp,
        latency_s=round(latency_s, 3),
        tool_calls=tool_calls,
        final_answer=final_answer,
        aborted=aborted,
        abort_info=abort_info,
        error=error,
        langfuse_trace_id=langfuse_trace_id,
        flags={**flags},
    )


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------


async def main(args: argparse.Namespace) -> None:
    problem_ids: list[str] = args.problems or list(PROBLEM_CATALOGUE.keys())
    output_path = pathlib.Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Validate requested problem IDs
    missing = [pid for pid in problem_ids if pid not in PROBLEM_CATALOGUE]
    if missing:
        print(f"Unknown problem IDs: {missing}", file=sys.stderr)
        print(f"Available: {list(PROBLEM_CATALOGUE.keys())}", file=sys.stderr)
        sys.exit(1)

    flags: dict = {
        "nodearcs_granular": args.nodearcs_granular,
        "nodearcs_batch": args.nodearcs_batch,
        "params_noflat": args.params_noflat,
        "params_noflat_batch": args.params_noflat_batch,
        "params_flat": args.params_flat,
        "params_flat_batch": args.params_flat_batch,
        "coding": args.coding,
        "skill": args.skill,
    }

    has_nodearcs = flags["nodearcs_granular"] or flags["nodearcs_batch"]
    has_params = (
        flags["params_noflat"]
        or flags["params_noflat_batch"]
        or flags["params_flat"]
        or flags["params_flat_batch"]
    )
    if not (flags["coding"] or (has_nodearcs and has_params)):
        print(
            "[warn] No coding flag and no complete nodearcs_* + params_* combination were provided; "
            "the backend will run without tools.",
            file=sys.stderr,
        )

    print(f"\n{'=' * 60}")
    print("  Experiment runner")
    print(f"  Backend  : {args.backend}")
    print("  Flags:")
    for k, v in flags.items():
        print(f"    {k}: {v}")
    print(f"  Problems : {problem_ids}")
    print(f"  Repeats  : {args.repeats}")
    print(f"  Output   : {output_path}")
    print(f"{'=' * 60}\n")

    results: list[RunResult] = []

    async with httpx.AsyncClient() as client:
        # Probe the backend
        try:
            probe = await client.get(f"{args.backend}/docs", timeout=5.0)
            probe.raise_for_status()
        except Exception as exc:
            print(f"[error] Cannot reach backend at {args.backend}: {exc}", file=sys.stderr)
            sys.exit(1)

        for repeat in range(1, args.repeats + 1):
            for pid in problem_ids:
                problem_text = PROBLEM_CATALOGUE[pid].read_text(encoding="utf-8")
                label = f"[{pid}  rep={repeat}/{args.repeats}]"
                print(f"  Running {label} ...", end=" ", flush=True)

                result = await run_one(
                    client=client,
                    backend_url=args.backend,
                    problem_id=pid,
                    problem_text=problem_text,
                    flags=flags,
                    repeat_index=repeat,
                    timeout=float(args.timeout),
                )

                # Score the answer if a solution file exists
                solution = _load_solution(PROBLEM_CATALOGUE[pid])
                if solution and not result.error:
                    sd = check_answer(result.final_answer, solution)
                    result.score = sd["score"]
                    result.score_details = sd

                results.append(result)

                status = "ABORT" if result.aborted else ("ERR" if result.error else "OK")
                score_str = f"  score={result.score:.2f}" if result.score is not None else ""
                print(f"{status}  {result.latency_s:.1f}s  {result.n_tool_calls} tool call(s){score_str}")

                # Write incrementally: read existing array, append, rewrite
                existing: list = []
                if output_path.exists():
                    try:
                        existing = json.loads(output_path.read_text(encoding="utf-8"))
                    except (json.JSONDecodeError, ValueError):
                        existing = []
                existing.append(result.as_dict())
                output_path.write_text(
                    json.dumps(existing, indent=2, ensure_ascii=False, default=str),
                    encoding="utf-8",
                )

    # ------------------------------------------------------------------
    # Summary table
    # ------------------------------------------------------------------
    print(f"\n{'=' * 60}")
    print(f"  Summary")
    print(f"{'=' * 60}")
    header = f"  {'problem_id':<20} {'rep':>3}  {'status':>5}  {'latency_s':>10}  {'tool_calls':>10}  {'score':>6}"
    print(header)
    print(f"  {'-' * 65}")
    for r in results:
        status = "ABORT" if r.aborted else ("ERR" if r.error else "OK")
        score_str = f"{r.score:.2f}" if r.score is not None else "  n/a"
        print(
            f"  {r.problem_id:<20} {r.repeat_index:>3}  {status:>5}"
            f"  {r.latency_s:>10.1f}  {r.n_tool_calls:>10}  {score_str:>6}"
        )

    ok = [r for r in results if not r.aborted and not r.error]
    if ok:
        avg_lat = sum(r.latency_s for r in ok) / len(ok)
        avg_tools = sum(r.n_tool_calls for r in ok) / len(ok)
        scored = [r for r in ok if r.score is not None]
        print(f"\n  Average latency   : {avg_lat:.1f}s  (n={len(ok)})")
        print(f"  Average tool calls: {avg_tools:.1f}")
        if scored:
            avg_score = sum(r.score for r in scored) / len(scored)  # type: ignore[arg-type]
            print(f"  Average score     : {avg_score:.2f}  (n={len(scored)})")
    print(f"\n  Results written to: {output_path}\n")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run decision-problem experiment against a backend instance.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--backend",
        default="http://localhost:8001",
        help="Base URL of the backend server (default: http://localhost:8001)",
    )
    parser.add_argument(
        "--problems",
        nargs="+",
        default=None,
        help=(f"Problem IDs to run (default: all). Available: {list(PROBLEM_CATALOGUE.keys())}"),
    )
    parser.add_argument(
        "--repeats",
        type=int,
        default=1,
        help="Number of times to run each problem (default: 1)",
    )
    parser.add_argument(
        "--output",
        default=str(pathlib.Path(__file__).parent / "results.json"),
        help="Path to JSON output file (default: experiment/results.json)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=3600.0,
        help="Max seconds to wait for a full response (default: 3600)",
    )

    # ── Capability flags (sent to backend in POST /chat/new-session) ──────────
    parser.add_argument(
        "--nodearcs-granular", dest="nodearcs_granular",
        action="store_true", default=False,
        help="Enable individual node/arc tools (default: false)",
    )
    parser.add_argument(
        "--nodearcs-batch", dest="nodearcs_batch",
        action="store_true", default=False,
        help="Enable build_graph batch node/arc tool (default: false)",
    )
    parser.add_argument(
        "--params-noflat", dest="params_noflat",
        action="store_true", default=False,
        help="Enable explicit-row CPT/utility tools (default: false)",
    )
    parser.add_argument(
        "--params-noflat-batch", dest="params_noflat_batch",
        action="store_true", default=False,
        help="Enable explicit-row batch table tool set_tables_noflat_batch (default: false)",
    )
    parser.add_argument(
        "--params-flat", dest="params_flat",
        action="store_true", default=False,
        help="Enable individual flat CPT/utility tools (default: false)",
    )
    parser.add_argument(
        "--params-flat-batch", dest="params_flat_batch",
        action="store_true", default=False,
        help="Enable batch-flat table tool set_tables_flat_batch (default: false)",
    )
    parser.add_argument(
        "--coding",
        action="store_true", default=False,
        help="Enable execute_code tool (default: false)",
    )
    parser.add_argument(
        "--skill",
        action="store_true", default=False,
        help="Include general + active-flag skill guides in the system prompt (default: false)",
    )

    return parser.parse_args()


if __name__ == "__main__":
    asyncio.run(main(_parse_args()))
