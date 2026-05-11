# app

This directory contains the chat backends and frontends for the LLM decision reasoning agent.

## Prerequisites

| Requirement | Version | Notes |
|-------------|---------|-------|
| Python | `>=3.11, <3.13` | Required by all Python components. |
| [uv](https://docs.astral.sh/uv/) | latest | Python package manager used by all subprojects. Each subfolder has its own `pyproject.toml` + `uv.lock`. |
| Node.js + npm | any LTS | Required only for the browser GUI. |

Install `uv` if you don't have it:
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Each Python component (`backend`, `tui`) manages its own isolated virtualenv via `uv`. Run `uv sync` inside the component directory to install dependencies, then prefix commands with `uv run` to execute inside that env.

> The backends also require a `.env` file at the project root with API keys and configuration. See the root [README](../README.md#setup) for the full setup.

```
app/
├── backend/          # Default FastAPI + SSE chat API (OpenRouter via LangGraph)
└── frontend/
    ├── gui/          # Browser UI (TypeScript + Cytoscape)
    └── tui/          # Terminal chat client (prompt_toolkit)
```

## `backend`

FastAPI service that exposes a streaming chat API used by the GUI and the experiment runner.

**What it does:**
- Creates one **LangGraph ReAct agent** per chat session.
- Connects to the MCP server at `MCP_URL` and discovers available tools.
- Filters tools based on **capability flags** sent at session creation.
- Optionally injects **workflow skill guides** into the system prompt.
- Streams model tokens, tool calls, graph update events, and Langfuse trace IDs over **SSE**.

**Key files:**

| File | Role |
|------|------|
| `main.py` | FastAPI app: loads `.env`, fetches MCP tool list and skill text, session + `/chat` SSE endpoints, CORS. |
| `agent.py` | Builds the `create_react_agent` graph with filtered tools and composed system prompt. |
| `config.py` | Env discovery, `MultiServerMCPClient`, `ChatOpenAI` setup, Langfuse callback wiring. |
| `streaming.py` | `stream_chat`: runs the agent loop, emits SSE events, attaches Langfuse trace context. |
| `capabilities.py` | Session flags — controls which MCP tools are exposed and which skill texts are composed. |

**Endpoints:**

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/chat/new-session` | Create a session. Body includes capability flags. Returns `session_id`. |
| `POST` | `/chat/` | Send a message. Streams response as SSE. |
| `DELETE` | `/chat/history` | Clear session history. |

**Run:**
```bash
cd app/backend
uv sync
uv run uvicorn main:app --reload --host 127.0.0.1 --port 8001
```

## `frontend/gui`

Browser UI written in **TypeScript**.

**Panels:**
- **Chat**: sends messages to `backend` and renders streaming SSE responses.
- **Graph**: live Cytoscape visualization of the influence diagram, updated on `graph_update` events.
- **Numerical**: CPT tables, utility tables, and inference results fetched directly from the MCP server REST API.

**Source files:**

| File | Role |
|------|------|
| `ts/chat.ts` | Chat panel: SSE streaming, session creation, capability flags. |
| `ts/visual.ts` | Cytoscape graph rendering and layout. |
| `ts/numerical.ts` | CPT/utility table and inference result display. |
| `index.html` | Shell page that loads all compiled JS/CSS. |

**Expected URLs (configurable in `ts/chat.ts`):**
- MCP / graph REST API: `http://localhost:8000`
- Chat backend API: `http://localhost:8001`

**Default flags:** `--nodearcs-batch --params-noflat-batch --skill`

**Build** (requires Node.js + npm):
```bash
cd app/frontend/gui
npm install          # install dependencies (first time or after package.json changes)
npm run build        # compile TypeScript → js/ once
npm run watch        # recompile on every save (development)
```

Open `app/frontend/gui/index.html` in a browser after building. No dev server needed — it's a static page.

## `frontend/tui`

Interactive terminal client built with **prompt_toolkit**. Connects to the backend over HTTP/SSE and runs entirely in the terminal — no browser required.

**Built-in commands:**

| Command | Description |
|---------|-------------|
| `exit` | Quit. |
| `clear` | Open a new backend session (resets history and tools). |
| `history` | Print local conversation history. |
| `json` | Show raw JSON for tool calls. |
| `!json` | Hide JSON output. |
| `multiline` | Switch to multiline mode — paste freely, press `Esc`→`Enter` to send. |
| `!multiline` | Switch back to single-line mode. |

**Run:**
```bash
cd app/frontend/tui
uv sync
uv run python main.py [flags]
```

Pass capability flags directly (same names as the experiment runner):
```bash
uv run python main.py --nodearcs-batch --params-flat-batch --skill
uv run python main.py --help   # full flag list
```
