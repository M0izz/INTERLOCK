# INTERLOCK — Development Rules

These rules are mandatory for all work on INTERLOCK.

1. The simulation engine is the single source of truth for all simulation calculations.
2. The engine must remain independent of FastAPI, frontend, databases, and LLMs.
3. Never fabricate simulation results, metrics, test expectations, or data.
4. The frontend and API must only consume and present engine outputs.
5. Identical inputs must always produce identical outputs.
6. Missing required inputs must produce explicit validation errors.
7. Every failure transition must retain causal provenance.
8. Synthetic infrastructure data and results must be clearly labelled.
9. Never modify established engine semantics without explicit authorization.
10. Write tests for every important engine behavior.
11. Keep changes small, modular, and independently verifiable.
12. Do not introduce unnecessary dependencies or abstractions.
