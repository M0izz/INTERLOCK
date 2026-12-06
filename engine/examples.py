"""Bundled synthetic example inputs (SEMANTICS.md §18). Inputs only; no expected results."""

import json
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parent / "examples"
EXAMPLES = ("flood_cascade",)


def load_example(name: str) -> dict[str, Any]:
    if name not in EXAMPLES:
        raise KeyError(f"unknown example {name!r}; available: {', '.join(EXAMPLES)}")
    return json.loads((_DIR / f"{name}.json").read_text(encoding="utf-8"))
