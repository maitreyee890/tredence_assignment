# Workflow Engine

Backend assignment implementation delivering a minimal workflow/graph engine with FastAPI endpoints and a sample code-review workflow.

## Features
- Node execution over shared dictionary state with conditional edges and loop support.
- Tool registry to plug in Python callables as node actions (sync or async).
- In-memory graph store with create/run/state APIs; default code-review graph preloaded as `code_review`.
- Execution logging with per-step state snapshots; run guard via `max_steps`.

## Getting Started
1. Create and activate a virtual environment.
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   ```
2. Install dependencies.
   ```bash
   pip install -r requirements.txt
   ```
3. Run the API.
   ```bash
   uvicorn app.main:app --reload
   ```
4. Load environment variables via a `.env` file if needed; `load_dotenv()` is invoked on startup.

## API Sketch
- `POST /graph/create`: supply `start_node`, node list, edges (with optional conditions), and `max_steps`; returns `graph_id`.
- `POST /graph/run`: provide `graph_id` and `initial_state`; returns `run_id`, final state, log, completion flag.
- `GET /graph/state/{run_id}`: inspect current state for ongoing runs plus accumulated log.

### Default Code Review Workflow
Graph ID: `code_review` (auto-registered at startup). Example request:
```bash
curl -X POST http://localhost:8000/graph/run \
  -H "Content-Type: application/json" \
  -d '{
    "graph_id": "code_review",
    "initial_state": {
      "code": "def sample(x):\\n    if x: return x\\n"
    }
  }'
```

## Engine Notes
- Conditions support operators `==`, `!=`, `>`, `>=`, `<`, `<=`, `contains`; values can be static or callables.
- Looping is achieved by edges that route back based on condition outcomes; `max_steps` prevents runaway execution.
- Tools are registered on startup; extend by calling `registry.register("name", func)` in `app/main.py` or a dedicated module.
