# LLM Decision Reasoning Agent

This repository contains an LLM agent augmented with decision reasoning tools. The agent can build, inspect, parameterize, and solve influence diagrams/LIMIDs through PyAgrum tools exposed over MCP.

The main runtime has four parts:

- `mcp_server`: FastAPI + `fastapi-mcp` server exposing PyAgrum influence diagram tools.
- `app/backend`: FastAPI chat backend that runs a LangGraph ReAct agent with OpenRouter models and selected MCP tools.
- `app/frontend/gui`: browser UI for chat, graph visualization, model tables, and MEU computation.
- `app/frontend/tui`: terminal chat client that connects directly to the MCP server.

The `experiment` folder contains scripts for running benchmark problems against the backend and analyzing the results.

## Architecture

```text
User
  |
  | GUI chat / TUI / experiment runner
  v
app/backend or app/frontend/tui
  |
  | LangGraph ReAct agent + LLM MCP tool calls
  v
mcp_server
  |
  | PyAgrum influence diagram state
  v
MEU, posterior queries, graph state, CPTs, utility tables
```

## `mcp_server`

`mcp_server` owns the PyAgrum influence diagram state and exposes both REST endpoints and MCP tools.

It provides tools for:
- creating chance, decision, and utility nodes;
- adding and deleting arcs;
- building a graph in one batch call;
- setting CPTs and utility tables in explicit-row or flat formats;
- computing MEU and posterior probabilities;
- reading or resetting the current graph;
- executing small PyAgrum Python snippets with `execute_code`.

The MCP endpoint is mounted at:

```text
http://127.0.0.1:8000/mcp
```

The GUI also reads graph state directly from the REST API on port `8000`.

> In the [Running the Project](#running-the-project) section, you can find the commands to run it.

## `app/backend`

`app/backend` is the HTTP/SSE chat backend used by the GUI and experiments. It:
- loads OpenRouter and LangFuse configuration from `.env`;
- connects to the MCP server through `MCP_URL`;
- creates one LangGraph ReAct agent per chat session;
- filters the available MCP tools according to session capability flags;
- optionally injects workflow skill guides into the system prompt;
- streams model messages, tool calls, errors, graph updates, and trace IDs over SSE.

Important endpoints:
- `POST /chat/new-session`: creates a session and receives capability flags.
- `POST /chat/`: sends a message for an existing session and streams the response.
- `DELETE /chat/history`: clears session history.

> In the [Running the Project](#running-the-project) section, you can find the commands to run it.

## Capability Flags

The backend and experiment runner use capability flags to control which MCP tools are available in a given session. Diagram tools are only activated when at least one `nodearcs_*` flag and one `params_*` flag are both enabled. `--coding` can be used independently.

Node and arc tools:

- `--nodearcs-granular`: enables individual node and arc tools such as `add_chance_node`, `add_decision_node`, `add_utility_node`, `add_arc`, and their corresponding delete operations.
- `--nodearcs-batch`: enables a single-call tool to define a full set of nodes and arcs at once, significantly reducing the total number of tool calls required.

Parameter tools:

- `--params-noflat`: enables individual explicit-row CPT and utility setters.
- `--params-noflat-batch`: enables a batch setter for explicit-row tables.
- `--params-flat`: enables individual flat CPT and utility setters, which are substantially more token-efficient than their `noflat` counterparts.
- `--params-flat-batch`: enables a batch setter for flat tables.

Other tools and prompt options:

- `--coding`: enables code execution via a constrained PyAgrum Python environment.
- `--skill`: injects the general workflow guide into the agent system prompt, along with any tool-specific guides that match the active flags.

Shared read/solve tools such as `get_graph`, `reset_graph`, `compute_meu`, `compute_posterior`, `get_cpt`, and `get_utility_table` are available whenever a complete diagram tool combination is active.

## `app/frontend/gui`

`app/frontend/gui` is a TypeScript browser interface. It has:
- a chat panel for interacting with the agent;
- a central Cytoscape graph visualization;
- a model data panel for CPTs, utilities, and inference results;
- live rendering of tool calls and graph updates from backend SSE events.

By default it expects:
- MCP/graph API: `http://localhost:8000`
- chat backend API: `http://localhost:8001`

It uses `--nodearcs-batch`, `--params-noflat-batch` and `--skill`.
You can manually change it in `app/frontend/gui/ts/chat.ts`.

> In the [Running the Project](#running-the-project) section, you can find the commands to run it.


## `app/frontend/tui`

`app/frontend/tui` is an interactive terminal chat client. It connects to the MCP server and backend, and runs a LangGraph ReAct loop from the terminal.

Built-in commands:
- `exit`: quit the session.
- `clear`: open a new backend session (resets history and tools).
- `history`: print local conversation history.
- `json`: show JSON debug output for tool calls.
- `!json`: hide JSON debug output.
- `multiline`: switch to multiline mode. Paste freely and press `Esc`→`Enter` (or `Alt+Enter`) to send.
- `!multiline`: switch back to single-line mode.

> In the [Running the Project](#running-the-project) section, you can find the commands to run it.

## Setup

Requirements:

- Python `>=3.11,<3.13`
- [`uv`](https://docs.astral.sh/uv/)
- Node.js and npm for the GUI

Create a local environment file:

```bash
cp .env.template .env
```

Fill in at least:

```bash
OPENROUTER_API_KEY=...
OPENROUTER_MODEL=...
LANGFUSE_SECRET_KEY=...
LANGFUSE_PUBLIC_KEY=...
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

Useful defaults:

```bash
MCP_URL=http://127.0.0.1:8000/mcp
MCP_TRANSPORT=streamable_http
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
CHAT_TEMPERATURE=0
```

## Running The Project

Run the MCP server:

```bash
cd mcp_server
uv sync
uv run uvicorn --app-dir .. mcp_server.main:app --reload --host 127.0.0.1 --port 8000
```

Run the chat backend:

```bash
cd app/backend
uv sync
uv run uvicorn main:app --reload --host 127.0.0.1 --port 8001
```

Build the GUI:

```bash
cd app/frontend/gui
npm install
npm run build
```

During development, rebuild TypeScript on changes:

```bash
cd app/frontend/gui
npm run watch
```

Then open `app/frontend/gui/index.html` in a browser.

Run the terminal UI:

```bash
cd app/frontend/tui
uv sync
uv run python main.py [flags]
```

Capability flags are passed directly to `main.py` (same names as the experiment runner):

```bash
uv run python main.py --nodearcs-batch --params-flat-batch --skill
```

Run `uv run python main.py --help` for the full flag list.

## Running Experiments

Start the MCP server and backend first, then run:

```bash
# Batch graph construction + batch flat parameters
python experiment/run_experiment.py --backend http://localhost:8001 \
  --nodearcs-batch --params-flat-batch --skill
```

Other common configurations:

```bash
# Granular node/arcs + individual flat parameters
python experiment/run_experiment.py --backend http://localhost:8001 \
  --nodearcs-granular --params-flat --skill

# Granular node/arcs + explicit-row batch parameters
python experiment/run_experiment.py --backend http://localhost:8001 \
  --nodearcs-granular --params-noflat-batch --skill

# Coding only
python experiment/run_experiment.py --backend http://localhost:8001 \
  --coding --skill

# No tools and no skill guides
python experiment/run_experiment.py --backend http://localhost:8001
```

Experiment options:

- `--backend`: backend base URL. Default: `http://localhost:8001`.
- `--problems`: space-separated problem IDs from `problems/*.md`. Default: all.
- `--repeats`: number of runs per problem. Default: `1`.
- `--output`: JSON result path. Default: `experiment/results.json`.
- `--timeout`: maximum seconds to wait for a full response. Default: `3600`.

Results are appended to the output JSON file, so interrupted runs keep completed entries.

> **Note:** `results.json` only contains partial information (scores, latency, tool calls). Token usage, cost, and per-turn timing are fetched from Langfuse.

### Enriching results with Langfuse

After running the experiment, enrich the results with Langfuse data:

```bash
python3 experiment/enrich_results.py \
  --input experiment/results.json \
  --output experiment/results_enriched.json
```

### Generating plots

Pass one or more enriched result files to compare models:

```bash
python3 experiment/generate_plot.py \
  experiment/qwen3.6-plus/results_enriched_qwen3.6-plus.json \
  experiment/ClaudeSonnet45/results_enriched_ClaudeSonnet45.json \
  experiment/gemini-3-flash-preview/results_enriched_gemini-3-flash-preview.json \
  experiment/gpt-oss-120b.nitro/results_enriched_gpt-oss-120b.nitro.json \
  experiment/minimax-m2.5.nitro/results_enriched_minimax-m2.5.nitro.json
```

![Logistics L1 Plot](experiment/generated_plots/plot_logistics_L1.png)

Interpretation of the scores:
- `1.0`: Correct MEU and all decisions/policies are correct.
- `0.9`: Correct MEU, but fails 1 out of 5 policies.
- `0.75`: Correct MEU, but only gets half of the policies right.
- `0.6`: Correct MEU, but only gets 1 out of 5 policies right.
- `0.0`: Incorrect MEU.
