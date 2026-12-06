# INTERLOCK

Infrastructure Resilience Intelligence Platform, built around an independent
simulation engine with a FastAPI backend and a React frontend.

Status: project structure only. No simulation logic or features yet.

## Structure

```
engine/     Simulation engine. Pure Python, no dependencies. Never imports backend, frontend, database or LLM code.
backend/    FastAPI HTTP layer. May import engine, never the other way round.
frontend/   React + TypeScript + Vite.
tests/      Python tests: tests/engine (no API needed), tests/backend.
docs/       Specifications (RULES.md and SEMANTICS.md, to come).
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

## Test

```bash
pytest                                 # all Python tests, from the repo root
pytest tests/engine                    # engine only, no API or database
cd frontend && yarn typecheck
```
