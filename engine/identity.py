"""Stable run identity for analysis outputs (SEMANTICS.md §17.2, §17.3).

`run_id` identifies the inputs of a simulation run: the canonical model, the
canonical scenario (which carries the horizon, the only v1 simulation
configuration) and the semantics version. `result_hash` identifies the
canonical output of the run. Both are SHA-256 over the §17.2 canonical JSON,
UTF-8 encoded; no timestamps or other run metadata are included.
"""

import hashlib
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from enum import Enum
from typing import Any

from engine.graph import DependencyGraph
from engine.scenario import Scenario
from engine.simulation import SimulationResult, canonical_json

SEMANTICS_VERSION = "1.1"


def _plain(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value) and not isinstance(value, type):
        return {item.name: _plain(getattr(value, item.name)) for item in fields(value)}
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def canonical_model(graph: DependencyGraph) -> dict[str, Any]:
    """The validated model as plain data, nodes and edges sorted by ID (§17.1)."""
    model = graph.model
    return {
        "nodes": [_plain(node) for node in sorted(model.nodes, key=lambda node: node.id)],
        "edges": [_plain(edge) for edge in sorted(model.edges, key=lambda edge: edge.id)],
    }


def canonical_scenario(scenario: Scenario) -> dict[str, Any]:
    """The validated scenario as plain data; events and repairs keep the §17.1 (start_step, ID) order."""
    return _plain(scenario)


def _sha256(data: Any) -> str:
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()


def run_id(graph: DependencyGraph, scenario: Scenario) -> str:
    return "RUN-" + _sha256({
        "semantics_version": SEMANTICS_VERSION,
        "model": canonical_model(graph),
        "scenario": canonical_scenario(scenario),
    })


def result_hash(result: SimulationResult) -> str:
    return _sha256(result.to_canonical())
