"""INTERLOCK simulation engine.

Pure Python, standard library only. The engine must stay independent of the
backend (FastAPI), the frontend, any database and any LLM code: nothing in this
package may import those. The backend imports the engine, never the reverse.

Simulation logic is intentionally not implemented yet; it will follow the
specifications in docs/RULES.md and docs/SEMANTICS.md.
"""

__version__ = "0.0.1"
