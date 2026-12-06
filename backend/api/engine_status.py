"""Reports whether the engine package can be imported. Never runs engine logic."""

import importlib

from api.schemas import EngineStatus


def get_engine_status() -> EngineStatus:
    try:
        module = importlib.import_module("engine")
    except Exception as exc:  # any import failure means the engine is unavailable
        return EngineStatus(available=False, version=None, error=f"{type(exc).__name__}: {exc}")
    version = getattr(module, "__version__", None)
    return EngineStatus(available=True, version=str(version) if version is not None else None, error=None)
