# INTERLOCK - Infrastructure Resilience Intelligence

> **Understand the failure. Predict the cascade. Prevent the collapse.**
>
> INTERLOCK is a computational infrastructure resilience platform designed to model interconnected critical infrastructure, simulate cascading failures, evaluate recovery strategies, and identify interventions that can reduce systemic service disruption. built for hackathon
>
> It transforms infrastructure dependencies into an executable system model — allowing engineers and researchers to investigate how localized disruptions propagate across interconnected services, where systemic vulnerabilities emerge, and which interventions produce the greatest measurable improvement.

<p align="center">
  <img src="https://img.shields.io/badge/Domain-Critical%20Infrastructure-242827?style=flat-square" alt="Domain: Critical Infrastructure" />
  <img src="https://img.shields.io/badge/Engine-Python-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/API-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Frontend-React%20%2F%20TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white" alt="React and TypeScript" />
  <img src="https://img.shields.io/badge/Simulation-Deterministic-00A67D?style=flat-square" alt="Deterministic Simulation" />
  <img src="https://img.shields.io/badge/Model-System%20of%20Systems-101212?style=flat-square" alt="System of Systems" />
</p>

---

## 01. Executive Overview

Critical infrastructure does not operate in isolation.

Electricity supports water treatment. Telecommunications depend on electrical power. Hospitals depend on electricity, water, transportation, and communication networks. Transportation systems depend on power and digital coordination.

A disruption in one infrastructure system can therefore propagate into others, creating cascading failures that are considerably more damaging than the original incident.

Traditional infrastructure assessments often examine individual assets, isolated sectors, or predefined failure scenarios. INTERLOCK approaches the problem as an interconnected system.

It provides a computational environment in which infrastructure components, operational dependencies, disruptions, backup resources, and recovery actions can be represented as a structured model and evaluated through deterministic simulation.

### The central idea

**A failure is not necessarily contained within the infrastructure component where it originates.**

INTERLOCK models the dependencies that allow disruptions to propagate across infrastructure boundaries and measures their consequences at the service level.

The platform is designed around five interconnected capabilities:

1. **Infrastructure Modeling** — Represent infrastructure assets, services, facilities, and their dependencies as a validated directed graph.
2. **Failure Propagation** — Simulate capacity degradation, operational failures, delayed dependencies, backup activation, and cascading disruptions.
3. **Resilience Measurement** — Quantify service loss, failure exposure, recovery behavior, and infrastructure criticality.
4. **Intervention Analysis** — Compare alternative repair and backup-endurance strategies against an unchanged baseline.
5. **Evidence-Aware Assessment** — Preserve the provenance of infrastructure claims, distinguish assumptions from verified evidence, and expose missing information.

INTERLOCK is not intended to be another infrastructure monitoring dashboard. Its central purpose is to provide an executable analytical model for understanding infrastructure interdependence and evaluating possible responses.

---

## 02. The Problem — Infrastructure Interdependence

Modern infrastructure consists of interconnected operational systems.

A disruption affecting one sector can reduce the availability of dependent services in another sector, even when those services have not experienced direct physical damage.

Consider a flood affecting an electricity substation.

The immediate outage may be localized, but the consequences can extend across several infrastructure layers.

### An illustrative cascading-failure scenario

```text
                FLOOD EVENT
                     |
                     v
          ELECTRICITY SUBSTATION
             Capacity degrades
                     |
                     v
             ELECTRICITY LOSS
                     |
          +----------+-----------+
          |                      |
          v                      v
    WATER PUMPING           TELECOM TOWER
      STATION               Backup activated
          |                      |
          v                      v
    WATER PRESSURE          BACKUP ENDURANCE
       DECLINES                DEPLETES
          |                      |
          v                      v
     WATER SERVICE         COMMUNICATION LOSS
       DISRUPTION                |
          |                      |
          +----------+-----------+
                     |
                     v
             DOWNSTREAM SERVICES
                     |
          +----------+-----------+
          |                      |
          v                      v
       HOSPITALS             TRANSPORT
    Service disruption    Coordination loss
```

This example illustrates why infrastructure resilience cannot be evaluated exclusively by examining the condition of individual assets.

The relevant question is not simply:

> Which infrastructure component failed?

It is:

> How did that failure affect the wider system, which services became unavailable, how long did the disruption persist, and which interventions could have reduced its consequences?

INTERLOCK is designed to investigate these questions computationally.

*The scenario above is illustrative and represents a synthetic infrastructure model, not a claim about a real-world incident.*

---

## 03. Core System Capabilities

### 3.1 Infrastructure Dependency Modeling

INTERLOCK represents infrastructure as a directed dependency graph.

Each node represents an infrastructure entity, while directed edges describe the dependencies between entities.

The model supports infrastructure across multiple sectors:

| Sector             | Example infrastructure entities                            |
| ------------------ | ---------------------------------------------------------- |
| Electricity        | Substations, power plants, distribution systems            |
| Water              | Pumping stations, treatment facilities, reservoirs         |
| Telecommunications | Towers, exchanges, communication services                  |
| Transportation     | Rail systems, traffic infrastructure, transport facilities |
| Healthcare         | Hospitals, emergency facilities, medical services          |

Dependencies are explicitly modeled rather than inferred from visual relationships.

The engine supports multiple dependency aggregation rules:

- **AND** — All required dependency inputs constrain availability.
- **OR** — The strongest available dependency input determines availability.
- **WEIGHTED** — Dependency inputs are combined using declared weights.
- **THRESHOLD** — Availability depends on whether an aggregate meets a required threshold.
- **CAPACITY_RATIO** — Effective capacity is calculated relative to an explicitly declared requirement.

Delayed dependencies are modeled independently from aggregation rules.

Invalid dependency graphs, unresolved references, and unsupported configurations are rejected during validation.

### 3.2 Cascading Failure Simulation

The simulation engine evaluates infrastructure states over a discrete sequence of time steps.

It accounts for:

- Initial infrastructure capacity.
- Dependency-driven capacity reduction.
- Direct infrastructure damage.
- Temporary and persistent disruptions.
- Delayed dependency propagation.
- Backup activation and depletion.
- Repair completion and restoration.
- Downstream operational-state changes.

A failure affecting one infrastructure component can therefore influence dependent infrastructure during the same simulation step or subsequent steps, depending on the declared dependency delay.

### 3.3 Backup and Recovery Modeling

Infrastructure may have backup capabilities that provide resilience against dependency failures.

INTERLOCK models backup behavior explicitly, including:

- Backup activation conditions.
- Backup capacity.
- Backup endurance.
- Active and standby states.
- Endurance depletion.
- Backup exhaustion.
- Recovery of primary dependency supply.

Backup systems do not automatically eliminate every disruption. Their effectiveness depends on the declared capacity, activation conditions, and remaining endurance.

Repairs are modeled as explicit interventions with defined start steps, durations, restoration levels, and costs.

The engine preserves the distinction between physical damage, dependency-driven degradation, backup behavior, and repair activity.

### 3.4 Resilience and Service-Loss Metrics

Infrastructure asset failure is not itself a sufficient measure of societal or operational impact.

INTERLOCK therefore evaluates designated service and facility nodes to quantify service disruption.

Its metrics include:

- Per-step service loss.
- Cumulative service loss.
- Failed-service counts.
- Failed-service steps.
- First recovery step.
- Full recovery step.
- Comparative service outcomes.

The cumulative service-loss calculation is:

[
L\_{\text{total}} =
\sum\_{t=1}^{T}
\sum\_{i \in S}
w_i(10000-C_i(t))
]

Where:

- (T) is the simulation horizon.
- (S) is the set of designated service and facility nodes.
- (w_i) is the declared service weight.
- (C_i(t)) is the effective service capacity at time (t), expressed in basis points.

Only designated service and facility nodes contribute to this metric. Upstream infrastructure assets are not independently added to the service-loss total, avoiding double counting.

### 3.5 Keystone Infrastructure Discovery

Not every infrastructure component contributes equally to systemic resilience.

INTERLOCK evaluates infrastructure criticality through controlled outage counterfactuals.

For each evaluated infrastructure node, the engine compares the baseline outcome against a scenario in which that node experiences a defined outage.

The resulting keystone impact is:

[
K_i = L_i - L\_{\text{baseline}}
]

Where:

- (L_i) is cumulative service loss under the outage scenario.
- (L\_{\text{baseline}}) is cumulative service loss under the original scenario.

Scores are signed:

- **POSITIVE** — The outage increases measured service loss.
- **ZERO** — The outage produces no change in measured service loss.
- **NEGATIVE** — The outage produces lower measured service loss under the modeled conditions.

Negative scores are preserved rather than artificially clamped. For example, an outage can trigger a downstream backup that improves the measured service outcome relative to an already degraded baseline.

Results are scenario-specific and must be interpreted in the context of the modeled backup and dependency semantics.

### 3.6 Counterfactual Analysis

Counterfactual analysis allows alternative scenarios to be evaluated against an unchanged baseline.

Supported modifications include:

- Adding, removing, or modifying disruption events.
- Adding, removing, or modifying repair interventions.
- Extending backup endurance on an existing backup-enabled node.

Counterfactuals operate on copies of the original inputs.

The comparison reports the difference between baseline and alternative outcomes, including service-loss changes and relevant recovery metrics.

Arbitrary modifications to infrastructure topology, dependencies, initial capacities, or service definitions are not permitted through the constrained counterfactual interface.

### 3.7 Intervention Optimization

INTERLOCK includes an exhaustive-search optimizer for selecting interventions under a declared budget.

The optimizer evaluates two candidate types:

1. **Repairs** — Existing repair interventions using their declared costs.
2. **Backup Endurance Extensions** — Explicit endurance extensions for existing backup-enabled infrastructure, each with its own declared cost.

The optimizer supports a maximum of 12 candidates, allowing at most 4,096 candidate subsets.

Its objective follows a strict lexicographic priority:

1. Minimize cumulative service loss.
2. Minimize the number of distinct designated services that fail.
3. Minimize cumulative failed-service steps.
4. Minimize total intervention cost.
5. Minimize the number of selected interventions.
6. Break remaining ties using sorted intervention IDs.

The optimizer does not combine these objectives into an opaque weighted score.

Every candidate combination is evaluated using the actual simulation engine. Results are deterministic, and infeasible or oversized requests are rejected rather than silently approximated.

### 3.8 Evidence-Aware Assessment

Infrastructure models are only as trustworthy as the information used to construct them.

INTERLOCK supports an optional evidence register containing claims associated with infrastructure nodes, edges, events, and repairs.

Evidence statuses include:

| Status      | Meaning                                                        |
| ----------- | -------------------------------------------------------------- |
| `VERIFIED`  | A claim is supported by identifiable documented evidence.      |
| `ASSUMED`   | A claim is used as an explicitly disclosed assumption.         |
| `SYNTHETIC` | A claim belongs to a deliberately constructed synthetic model. |

A VERIFIED claim without a documented reference is rejected during validation.

Evidence gaps distinguish between:

- `NO_RECORD`
- `COLLECTION_FAILED`
- `OUT_OF_SCOPE`
- `OUTSIDE_OBSERVATION_WINDOW`
- `UNKNOWN`

Missing evidence is not interpreted as proof that an infrastructure dependency or capability does not exist.

The platform reports evidence coverage and preserves claim references and provenance through supported analyses.

Unquantified uncertainty is explicitly reported as unquantified. INTERLOCK does not manufacture confidence percentages or statistical probabilities from incomplete evidence.

---

## 04. System Architecture

INTERLOCK follows a layered architecture designed to keep simulation calculations independent from the HTTP interface and frontend.

The computational engine is the authoritative source of simulation behavior.

```text
                       INTERLOCK PLATFORM
                               |
                +--------------+--------------+
                |                             |
                v                             v
        REACT FRONTEND                  FASTAPI BACKEND
        TypeScript / Vite               Versioned REST API
                |                             |
                |       JSON Requests         |
                +---------------------------->|
                                              |
                                              v
                                    ENGINE INTEGRATION LAYER
                                              |
                                              v
                                  +-----------------------+
                                  |   INTERLOCK ENGINE    |
                                  |                       |
                                  |  Model Validation     |
                                  |  Dependency Graph     |
                                  |  Capacity Evaluation  |
                                  |  Failure Propagation  |
                                  |  Backup & Repairs     |
                                  |  Provenance Records   |
                                  |  Service Metrics      |
                                  |  Keystone Analysis    |
                                  |  Counterfactuals      |
                                  |  Optimization         |
                                  |  Evidence Assessment  |
                                  +-----------------------+
                                              |
                                              v
                                    STRUCTURED RESULTS
                                              |
                          +-------------------+------------------+
                          |                                      |
                          v                                      v
                   API RESPONSE                         DETERMINISTIC
                                                       RESULT IDENTITY
                          |
                          v
                   REACT WORKSPACE
```

### Architectural boundaries

| Layer             | Responsibility                                                                  |
| ----------------- | ------------------------------------------------------------------------------- |
| Frontend          | Model input, scenario configuration, visualization, result presentation         |
| FastAPI backend   | HTTP requests, validation boundaries, routing, serialization and error handling |
| Simulation engine | All authoritative infrastructure calculations and analysis                      |
| Evidence register | Claim references, evidence status and gap provenance                            |

The dependency direction is intentional:

```text
Frontend  →  Backend  →  Engine
```

The engine does not import backend, frontend, database, or LLM code.

This separation allows the computational engine to be tested independently of the application interface.

### Deterministic execution

INTERLOCK uses explicit numerical and execution rules:

- Integer capacity values expressed in basis points.
- Deterministic graph traversal and ordering.
- Explicit dependency aggregation semantics.
- Stable event and repair ordering.
- Deterministic causal record identifiers.
- Canonical JSON serialization.
- SHA-256-based model, run, and result identities.
- Explicit tie-breaking rules.

Identical canonical inputs must produce identical results.

---

## 05. Simulation Lifecycle

An INTERLOCK analysis follows a structured execution lifecycle.

```text
01. DEFINE INFRASTRUCTURE
          |
          v
02. DECLARE DEPENDENCIES
          |
          v
03. VALIDATE THE MODEL
          |
          v
04. DEFINE DISRUPTION SCENARIO
          |
          v
05. EXECUTE SIMULATION
          |
          v
06. RECORD CAUSAL TRANSITIONS
          |
          v
07. CALCULATE SERVICE METRICS
          |
          v
08. IDENTIFY KEYSTONE INFRASTRUCTURE
          |
          v
09. EVALUATE COUNTERFACTUALS
          |
          v
10. OPTIMIZE INTERVENTIONS
          |
          v
11. ASSESS EVIDENCE COVERAGE
          |
          v
12. PRESENT RESULTS
```

Each stage consumes validated structured inputs and produces explicit outputs.

The frontend is responsible for presenting these outputs, not reproducing the calculations.

---

## 06. Technical Implementation

### Simulation engine

The engine is implemented in Python and organized as an independent package.

Its responsibilities include:

- Model and scenario validation.
- Dependency graph construction.
- Topological ordering.
- Capacity evaluation.
- Failure propagation.
- Event and damage processing.
- Backup lifecycle management.
- Repair and recovery evaluation.
- Causal provenance generation.
- Service-loss metrics.
- Keystone infrastructure ranking.
- Counterfactual comparison.
- Intervention optimization.
- Evidence coverage assessment.
- Canonical identities and result hashing.

### Backend

The backend uses FastAPI to expose engine functionality through a versioned REST interface.

It provides:

- Request and response validation.
- Engine readiness checks.
- Model validation endpoints.
- Simulation execution endpoints.
- Analysis endpoints.
- Consistent structured errors.
- Interactive OpenAPI documentation.

The backend does not duplicate simulation calculations.

### Frontend

The frontend uses React, TypeScript, and Vite.

Users provide infrastructure models and scenarios through editable JSON inputs, with the hand-authored synthetic flood example available as a starting point.

The workspace presents the results returned by the backend, including:

- Infrastructure dependency graph.
- Simulation timeline and outcomes.
- Service-loss metrics.
- Keystone infrastructure rankings.
- Counterfactual comparisons.
- Intervention optimization results.
- Evidence and provenance summaries.

The frontend does not calculate authoritative simulation results independently.

---

## 07. API Reference

The REST API is versioned under `/api/v1`.

| Method | Endpoint                         | Description                                 |
| ------ | -------------------------------- | ------------------------------------------- |
| `GET`  | `/api/health`                    | API health and engine import status         |
| `GET`  | `/api/v1`                        | API information                             |
| `GET`  | `/api/v1/engine`                 | Engine readiness verification               |
| `GET`  | `/api/v1/examples/flood-cascade` | Synthetic flood-cascade example inputs      |
| `POST` | `/api/v1/models/validate`        | Validate an infrastructure model            |
| `POST` | `/api/v1/simulations`            | Execute an infrastructure simulation        |
| `POST` | `/api/v1/metrics`                | Calculate service-loss and recovery metrics |
| `POST` | `/api/v1/keystone`               | Evaluate infrastructure criticality         |
| `POST` | `/api/v1/counterfactuals`        | Compare alternative scenarios               |
| `POST` | `/api/v1/optimizations`          | Optimize intervention selections            |
| `POST` | `/api/v1/evidence`               | Evaluate evidence coverage and sensitivity  |

### Interactive API documentation

Once the backend is running:

- Swagger UI: `http://localhost:8001/api/docs`
- OpenAPI specification: `http://localhost:8001/api/openapi.json`

### Error handling

API errors use a consistent structured response:

```json
{
  "error": {
    "code": "validation_error",
    "message": "The supplied request is invalid.",
    "details": []
  }
}
```

Validation errors, incompatible comparisons, unavailable engine states, and unexpected server failures are reported explicitly.

A failed simulation must never be presented as a successful result.

---

## 08. Getting Started

### Prerequisites

| Requirement | Version        |
| ----------- | -------------- |
| Python      | 3.11+          |
| Node.js     | 20+            |
| Yarn        | 1.x            |
| Git         | Recent version |

### 1. Clone the repository

```bash
git clone https://github.com/M0izz/INTERLOCK.git

cd INTERLOCK
```

### 2. Set up the Python environment

Create and activate a virtual environment.

**Linux / macOS**

```bash
python -m venv .venv

source .venv/bin/activate
```

**Windows PowerShell**

```powershell
python -m venv .venv

.venv\Scripts\Activate.ps1
```

Install the development dependencies and the engine package:

```bash
pip install -r requirements-dev.txt

pip install -e .
```

Configure the backend environment:

```bash
cp backend/.env.example backend/.env
```

On Windows PowerShell:

```powershell
Copy-Item backend/.env.example backend/.env
```

Adjust environment variables only when required by your local configuration.

### 3. Set up the frontend

```bash
cd frontend

yarn install
```

### 4. Start the backend

Open a terminal from the repository root:

```bash
cd backend

uvicorn server:app --reload --port 8001
```

The backend should be accessible at:

```text
http://localhost:8001
```

Verify the health endpoint:

```text
http://localhost:8001/api/health
```

Verify engine readiness:

```text
http://localhost:8001/api/v1/engine
```

### 5. Start the frontend

Open a second terminal:

```bash
cd frontend

yarn dev
```

The frontend development server is available at:

```text
http://localhost:3000
```

The Vite development configuration proxies `/api` requests to the backend.

### 6. Open the application

Visit:

```text
http://localhost:3000
```

Load the synthetic flood-cascade example, inspect its infrastructure model, modify the JSON inputs, and submit a simulation through the backend.

---

## 09. Testing & Verification

INTERLOCK treats correctness and reproducibility as engineering requirements.

Tests are organized so that the computational engine can be evaluated independently of the HTTP application.

### Run the complete Python test suite

From the repository root:

```bash
pytest
```

### Run engine tests independently

```bash
pytest tests/engine
```

### Run backend tests

```bash
pytest tests/backend
```

### Frontend type checking

```bash
cd frontend

yarn typecheck
```

### Frontend production build

```bash
yarn build
```

### Verification principles

The test strategy covers:

- Model and schema validation.
- Dependency aggregation.
- Graph ordering and cycle rejection.
- Capacity and failure propagation.
- Delayed dependencies.
- Temporary and persistent damage.
- Simultaneous events and repairs.
- Backup activation and depletion.
- Repair restoration behavior.
- Causal provenance.
- Service-loss calculations.
- Keystone score classification.
- Counterfactual restrictions.
- Optimization constraints and tie-breaking.
- Evidence validation and coverage.
- Canonical identity and hashing.
- Deterministic execution.
- Backend request and error handling.
- Engine isolation.

Adversarial tests should verify that deliberately introduced semantic faults are detected.

The hand-authored flood fixture provides an independent expected result against which simulation output can be checked.

### Runtime verification

Unit tests alone are not sufficient to establish that the application works end to end.

Runtime verification must additionally confirm:

1. The backend starts successfully.
2. The engine imports successfully.
3. Health and readiness endpoints report actual status.
4. A valid simulation request succeeds over HTTP.
5. Invalid requests return structured errors.
6. Counterfactual and optimization requests execute the actual engine.
7. The frontend can communicate with the backend.
8. Results shown in the frontend originate from actual API responses.

---

## 10. Repository Structure

```text
INTERLOCK/
│
├── engine/
│   ├── __init__.py
│   ├── models.py
│   ├── graph.py
│   ├── evaluation.py
│   ├── scenario.py
│   ├── simulation.py
│   ├── provenance.py
│   ├── metrics.py
│   ├── keystone.py
│   ├── counterfactual.py
│   ├── identity.py
│   ├── optimization.py
│   └── SEMANTICS.md
│
├── backend/
│   ├── server.py
│   ├── api/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── schemas.py
│   │   ├── errors.py
│   │   └── routes/
│   │       ├── health.py
│   │       └── v1.py
│   └── .env.example
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── vite.config.ts
│
├── tests/
│   ├── engine/
│   ├── backend/
│   └── fixtures/
│
├── docs/
│
├── RULES.md
├── README.md
├── pyproject.toml
└── requirements-dev.txt
```

*The tree above describes the logical architecture; consult the repository for the exact current filenames and implementation layout.*

---

## 11. Engineering Principles & System Invariants

INTERLOCK is developed around a set of explicit engineering constraints.

### Deterministic simulation

Given identical canonical inputs and semantics, the engine must produce identical simulation outcomes.

### Separation of responsibilities

The engine owns all authoritative simulation and analytical calculations. The API exposes those calculations, while the frontend presents their outputs.

### Explicit assumptions

Missing or ambiguous model information must not be silently replaced with invented values.

### Evidence integrity

Evidence statuses and references must preserve the distinction between verified facts, assumptions, and synthetic data.

### Causal traceability

Simulation transitions must retain structured records that make it possible to trace how infrastructure states changed.

### Reproducibility

Model, run, and result identities use canonical representations and deterministic hashing.

### No fabricated operational intelligence

INTERLOCK must not represent synthetic infrastructure scenarios as live infrastructure observations.

### Bounded claims

Simulation outcomes are conditional on the supplied model, declared semantics, and evidence. They are not automatically predictions of real-world infrastructure behavior.

For the complete authoritative engineering constraints, see [`RULES.md`](./RULES.md) and [`engine/SEMANTICS.md`](./engine/SEMANTICS.md).

---

## 12. Synthetic Data & Interpretation

INTERLOCK supports synthetic infrastructure scenarios for controlled experimentation, testing, and demonstration.

Synthetic data is intentionally constructed to exercise specific infrastructure behaviors, such as:

- Cross-sector dependency propagation.
- Backup activation and exhaustion.
- Repair scheduling.
- Persistent infrastructure damage.
- Alternative recovery strategies.
- Service-level consequences.

All synthetic scenarios and their outputs must be visibly identified:

> **SIMULATED — SYNTHETIC INFRASTRUCTURE MODEL**

A simulation result should be interpreted as:

> Given the supplied infrastructure model, initial conditions, event schedule, and simulation semantics, the engine calculated the following system behavior.

It should not be interpreted as an independently verified statement about the state of real infrastructure.

---

## 13. Current Project Status

INTERLOCK is being developed as a deterministic infrastructure simulation and resilience-analysis platform.

The current repository documents implementation through the following capabilities:

| Capability               | Scope                                           |
| ------------------------ | ----------------------------------------------- |
| Infrastructure modeling  | Structured nodes, edges and validation          |
| Dependency evaluation    | Deterministic graph evaluation                  |
| Failure simulation       | Capacity, damage and propagation                |
| Backup systems           | Activation, endurance and exhaustion            |
| Recovery                 | Repair scheduling and restoration               |
| Causal records           | Structured simulation provenance                |
| Service metrics          | Service loss and recovery analysis              |
| Keystone analysis        | Scenario-specific infrastructure impact         |
| Counterfactuals          | Constrained alternative scenarios               |
| Optimization             | Budget-constrained intervention search          |
| Evidence                 | Evidence register and coverage assessment       |
| Integration verification | Final end-to-end acceptance and reproducibility |

**Verification status matters:** implementation, passing tests, successful HTTP verification, and a continuously running deployment are separate acceptance conditions. Do not interpret an implemented feature as independently verified or production-deployed without corresponding evidence.

The final verification stage includes end-to-end runtime checks, reproducibility verification, and the repository's prescribed verification tooling.

---

## 14. Documentation

The repository's engineering documentation is organized around the following references:

| Document                                       | Purpose                                           |
| ---------------------------------------------- | ------------------------------------------------- |
| [`README.md`](./README.md)                     | Project overview, architecture and setup          |
| [`RULES.md`](./RULES.md)                       | Mandatory engineering and development constraints |
| [`engine/SEMANTICS.md`](./engine/SEMANTICS.md) | Authoritative simulation and analytical semantics |
| [`docs/`](./docs/)                             | Supporting technical documentation                |

The semantics document is the authoritative reference for simulation behavior, numerical conventions, state transitions, counterfactual restrictions, and analytical definitions.

---

## 15. Technology Stack

| Layer                        | Technology                                |
| ---------------------------- | ----------------------------------------- |
| Simulation engine            | Python                                    |
| API framework                | FastAPI                                   |
| Data validation              | Pydantic                                  |
| Graph processing             | NetworkX / deterministic graph algorithms |
| Frontend framework           | React                                     |
| Frontend language            | TypeScript                                |
| Build tooling                | Vite                                      |
| API communication            | REST / JSON                               |
| Testing                      | Pytest                                    |
| Identity and reproducibility | SHA-256 / canonical JSON                  |

The architecture intentionally keeps the simulation engine independent of the web application.

---

## 16. Project Scope & Limitations

INTERLOCK is a computational simulation platform, not a live infrastructure control system.

Its current analytical scope is bounded by the model and semantics supplied to the engine.

The following distinctions are important:

- A valid simulation does not establish that its input model accurately represents a real infrastructure network.
- A verified evidence reference does not automatically establish the completeness of the infrastructure model.
- Deterministic results do not imply statistically calibrated predictions.
- A keystone ranking is scenario-dependent, not a universal ranking of infrastructure importance.
- Intervention optimization is bounded by the candidate types, costs, objective hierarchy, and search limit supplied to the optimizer.
- Counterfactual results are conditional comparisons, not guarantees that an intervention will produce the same outcome in reality.

Future extensions should preserve the project's deterministic execution, explicit semantics, evidence integrity, and reproducibility requirements.

---

## 17. Contributing

Contributions should preserve INTERLOCK's architectural boundaries and documented simulation semantics.

Before proposing a change:

1. Read [`RULES.md`](./RULES.md).
2. Read the relevant sections of [`engine/SEMANTICS.md`](./engine/SEMANTICS.md).
3. Identify the affected engine, backend, frontend, and test interfaces.
4. Add independently reasoned expected outcomes for new simulation behavior.
5. Include regression and adversarial tests where appropriate.
6. Update the authoritative documentation when semantics change.
7. Verify that the engine remains independently testable.

Changes to simulation semantics should be explicit, documented, and accompanied by tests.

---

## 18. Core Principle

> **Infrastructure resilience is not determined by the strength of individual assets alone. It is determined by how the entire interconnected system responds when those assets fail.**

INTERLOCK aims to make those relationships computationally observable, their consequences measurable, and alternative interventions objectively comparable.

**Model the infrastructure. Simulate the cascade. Measure the disruption. Evaluate the intervention.**

---

<p align="center">
  <strong>INTERLOCK</strong>
  <br />
  Infrastructure Resilience Intelligence
  <br />
  <em>Understand the failure. Predict the cascade. Prevent the collapse.</em>
</p>

<p align="center">
  <a href="https://github.com/M0izz/INTERLOCK">GitHub Repository</a>
   · 
  <a href="https://github.com/M0izz/INTERLOCK/issues">Issues</a>
</p>
