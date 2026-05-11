# mcp_server

FastAPI service that owns the **PyAgrum influence diagram state** and exposes it as both a REST API and an MCP server.

The app backends connect to it to call diagram tools; the GUI reads graph state directly from its REST endpoints.

**MCP endpoint:** `http://127.0.0.1:8000/mcp`  
**REST base:** `http://127.0.0.1:8000`

## Prerequisites

| Requirement | Version | Notes |
|-------------|---------|-------|
| Python | `>=3.11, <3.13` | |
| [uv](https://docs.astral.sh/uv/) | latest | Python package manager. Manages the isolated virtualenv from `pyproject.toml` + `uv.lock`. |

Install `uv` if you don't have it:
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

`uv sync` installs all Python dependencies into a local `.venv` inside this directory. You never need to activate it manually — `uv run` uses it automatically.

```
mcp_server/
├── main.py           # FastAPI app assembly, MCP mount, skill serving, error middleware
├── session.py        # IDSession: wraps pyagrum InfluenceDiagram, shared state
├── schemas.py        # Pydantic request/response models for all tool inputs
├── tools/            # FastAPI routers — one file per tool group
│   ├── nodes.py      # Add / remove chance, decision, utility nodes
│   ├── arcs.py       # Add / remove arcs
│   ├── graph.py      # Get / reset graph
│   ├── graph_batch.py# Batch graph construction in a single call
│   ├── params.py     # Set CPTs and utility tables (explicit-row format)
│   ├── params_flat.py# Set CPTs and utility tables (flat format — more token-efficient)
│   ├── inference.py  # Compute MEU, posterior probabilities, read CPT/utility tables
│   └── execute.py    # Sandboxed PyAgrum Python execution
└── skills/           # Markdown workflow guides served at /workflow/*
    ├── skill_general.md
    ├── skill_nodearcs_granular.md
    ├── skill_nodearcs_batch.md
    ├── skill_params_noflat.md
    ├── skill_params_noflat_batch.md
    ├── skill_params_flat.md
    ├── skill_params_flat_batch.md
    └── skill_coding.md
```

## Run

```bash
cd mcp_server
uv sync                    # install / sync dependencies (first time or after pyproject.toml changes)
uv run uvicorn --app-dir .. mcp_server.main:app --reload --host 127.0.0.1 --port 8000
```

> `--app-dir ..` sets the project root as the working directory so that `mcp_server` is importable as a package.

Inspect tools interactively with MCP Jam:

```bash
npx @mcpjam/inspector@latest
# Add server URL: http://127.0.0.1:8000/mcp
```

## Tools

Tools are grouped by capability flag. The backend and TUI filter which groups are active per session.

### Node and arc tools

Enabled by `--nodearcs-granular`:

| Tool | Description |
|------|-------------|
| `add_chance_node` | Add a chance node with its states. |
| `add_decision_node` | Add a decision node with its states. |
| `add_utility_node` | Add a utility node. |
| `delete_node` | Remove a node and all connected arcs. |
| `add_arc` | Add a directed arc between two nodes. |
| `delete_arc` | Remove an arc. |

Enabled by `--nodearcs-batch`:

| Tool | Description |
|------|-------------|
| `build_graph` | Define all nodes and arcs in a single call. |

### Parameter tools

Enabled by `--params-noflat` / `--params-noflat-batch`:

| Tool | Description |
|------|-------------|
| `set_cpt` | Set a CPT using explicit row format (`{parents: ..., values: ...}`). |
| `set_utility_table` | Set a utility table in explicit row format. |
| `set_params_batch` | Set multiple CPTs and utility tables in one call (explicit row). |

Enabled by `--params-flat` / `--params-flat-batch`:

| Tool | Description |
|------|-------------|
| `set_cpt_flat` | Set a CPT as a flat list of values (column-major ordering). More token-efficient. |
| `set_utility_table_flat` | Set a utility table as a flat list. |
| `set_params_flat_batch` | Set multiple flat tables in one call. |

### Read / solve tools

Always available when at least one diagram tool group is active:

| Tool | Description |
|------|-------------|
| `get_graph` | Return the full current graph state (nodes, arcs, CPTs). |
| `reset_graph` | Clear the diagram and start fresh. |
| `compute_meu` | Solve the LIMID: returns MEU and optimal decision policies. |
| `compute_posterior` | Query posterior probabilities given evidence. |
| `get_cpt` | Read the CPT for a specific node. |
| `get_utility_table` | Read the utility table for a utility node. |

### Code execution

Enabled by `--coding`:

| Tool | Description |
|------|-------------|
| `execute_code` | Run a Python snippet in a restricted subprocess with `pyagrum`, `numpy`, and `json` available. |

## Skills

Skill guides are Markdown files in `skills/` served at `/workflow/<name>`. The backends fetch the relevant ones at startup and inject them into the agent's system prompt based on active flags.

| File | Injected when |
|------|---------------|
| `skill_general.md` | `--skill` |
| `skill_nodearcs_granular.md` | `--nodearcs-granular --skill` |
| `skill_nodearcs_batch.md` | `--nodearcs-batch --skill` |
| `skill_params_noflat.md` | `--params-noflat --skill` |
| `skill_params_noflat_batch.md` | `--params-noflat-batch --skill` |
| `skill_params_flat.md` | `--params-flat --skill` |
| `skill_params_flat_batch.md` | `--params-flat-batch --skill` |
| `skill_coding.md` | `--coding --skill` |

## Session state

`session.py` provides `IDSession`, a singleton that wraps a `pyagrum.InfluenceDiagram` instance and a name→node-id mapping. All tool calls read from and write to this shared session. `reset_graph` clears it entirely.
