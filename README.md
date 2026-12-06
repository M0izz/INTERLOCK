# INTERLOCK

Infrastructure Resilience Intelligence Platform, built around an independent
simulation engine with a FastAPI backend and a React frontend.

Status: backend foundation, engine simulation core (model validation, dependency
evaluation, events and damage, backup, repairs, operating states, causal records),
service-loss metrics, keystone discovery and counterfactual comparison in place.
Not yet: intervention optimization (M10), evidence and uncertainty analysis (M11),
run hashes beyond run/result IDs, `scripts/verify`.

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

## Engine input decisions (v1)

Owner decisions applied where SEMANTICS.md leaves details open:

- Scenario: `{"horizon_steps": int >= 1, "events": [...], "repairs": [...]}`, all three required.
- Event: `id`, `event_type` (any non-empty string), `start_step` (>= 1), `duration_steps` (>= 1),
  `target_ids` (non-empty, unique, known nodes), `damage_effect: {"remaining_capacity_bp": 0..10000}`
  (the only v1 effect field), `damage_mode` (`TEMPORARY` | `PERSISTENT`).
- Repair: `id`, `target_id`, `start_step` (>= 1), `duration_steps` (>= 1), `restoration_capacity_bp`
  (0..target nominal), `cost` (integer >= 0, minor units). `cost` is required by §10 but used by no v1
  calculation. Events and repairs reaching beyond the horizon are accepted and have no effect there.
- Repairs completing on the same node and step are processed in ascending repair ID; each one that
  raises the persistent level gets its own REPAIR_COMPLETED record (sequential levels), and the final
  level is the largest restoration [CONFIRM-1].
- The declared step-0 state must be consistent: a node's `initial_capacity_bp` must equal
  floor(B(0) * D(0) / 10000), with D(0) computed from the declared capacities. Otherwise its capacity
  would change at step 1 with no cause, and the run raises `UnexplainedTransitionError`.

## Analyses (engine)

- Metrics (§13): `L(t) = Σ_{i in SERVICE ∪ FACILITY} w_i (10000 - C_i(t))`, `L_total = Σ_{t=1..T} L(t)`,
  `F(t)` = FAILED services, `first_recovery_step` per service and `full_recovery_step`. Integers only.
- Keystone (§16): `K_i = L_i - L_baseline`, where the outage of node i is a TEMPORARY 0 bp effect
  for steps 1..T (repairs cannot undo it; step 0 unchanged). Ranked by K descending, then node ID.
  `K_i >= 0` under v1 rules; a negative value raises `KeystoneInvariantError`. Scenario-specific.
- Counterfactuals (§15): explicit modifications (remove/change event, add/remove/change repair,
  change backup endurance) applied to copies of the inputs. `avoided_service_loss = L_b - L_c`;
  positive means the counterfactual did better. Different horizons, graphs, initial conditions or
  service definitions are rejected. Model-based only.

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
