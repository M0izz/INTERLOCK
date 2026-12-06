"""INTERLOCK HTTP API.

Thin layer over the `engine` package. It may call the engine but must never
reproduce engine calculations, and the engine must never import from here.
"""

__version__ = "0.1.0"
