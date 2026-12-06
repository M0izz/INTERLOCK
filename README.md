# INTERLOCK

Infrastructure Resilience Intelligence Platform, built around an independent
simulation engine with a FastAPI backend and a React frontend.

Status: backend foundation and engine simulation core (model validation, dependency
evaluation, events and damage, backup, repairs, operating states, causal records) in place.
No service-loss metrics or later analyses yet.

## Structure

```
engine/     Simulation engine. Pure Python, no dependencies. Never imports backend, frontend, database or LLM code.
backend/    FastAPI HTTP layer. May import engine, never the other way round.
              server.py        ASGI entry point (uvicorn server:app)
              api/main.py      application factory (CORS, error handlers, routers)
              api/config.py    environment-based settings (see backend/.env.example)
              api/routes/      health.py (/api/health), v1.py (/api/v1)
frontend/   React + TypeScript + Vite.
tests/      Python tests: tests/engine (no API needed), tests/backend.
docs/       Documentation index. Specs: RULES.md (root), engine/SEMANTICS.md.
```

## Setup

Requirements: Python 3.11+, Node 20+, Yarn 1.x.

```bash
# Python (from the repo root)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pip install -e .                       # makes `engine` importable from the backend
cp backend/.env.example backend/.env

# Frontend
cd frontend && yarn install
```

## Run

```bash
# Backend, http://localhost:8001 (health check: /api/health)
cd backend && uvicorn server:app --reload --port 8001

# Frontend, http://localhost:3000 (proxies /api to the backend)
cd frontend && yarn dev
```

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | API status and version, plus whether the `engine` package imports (`status` is `degraded` if it does not) |
| GET | `/api/v1` | API name and version; v1 resources are mounted under `/api/v1/` |
| GET | `/api/docs` | Interactive OpenAPI docs (`/api/openapi.json`) |

Errors always use `{"error": {"code", "message", "details"}}`; validation errors return 422 with per-field `details`.

## Test

```bash
pytest                                 # all Python tests, from the repo root
pytest tests/engine                    # engine only, no API or database
cd frontend && yarn typecheck
```
