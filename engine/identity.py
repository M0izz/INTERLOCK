"""Stable identities (SEMANTICS.md §17.2, §17.3).

- model_id: SHA-256 of the canonical model. Every SimulationResult carries the
  model_id of the exact model that produced it.
- run_id: SHA-256 of {semantics_version, model, scenario, configuration,
  interventions}. configuration is {"horizon_steps": T}, the only v1
  simulation setting; interventions is the declared list of changes applied to
  a baseline (counterfactual modifications or optimizer selections), [] for a
  plain run.
- result_hash: SHA-256 of the canonical SimulationResult.
All hashes use §17.2 canonical JSON, UTF-8. No timestamps or request metadata
are ever included.
"""

import hashlib
import weakref
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from enum import Enum
from typing import Any

from engine.graph import DependencyGraph
from engine.scenario import Scenario
from engine.simulation import SimulationResult, canonical_json

SEMANTICS_VERSION = "1.2"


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


_MODEL_IDS: dict[int, tuple[weakref.ref, str]] = {}


def model_id(graph: DependencyGraph) -> str:
    """Cached per graph object (graphs are never mutated); the cache entry dies with the graph."""
    hit = _MODEL_IDS.get(id(graph))
    if hit is not None and hit[0]() is graph:
        return hit[1]
    value = "MODEL-" + _sha256(canonical_model(graph))
    _MODEL_IDS[id(graph)] = (weakref.ref(graph, lambda _, key=id(graph): _MODEL_IDS.pop(key, None)), value)
    return value


def run_id(graph: DependencyGraph, scenario: Scenario, interventions: Any = ()) -> str:
    return "RUN-" + _sha256({
        "semantics_version": SEMANTICS_VERSION,
        "model": canonical_model(graph),
        "scenario": canonical_scenario(scenario),
        "configuration": {"horizon_steps": scenario.horizon_steps},
        "interventions": _plain(list(interventions)),
    })


def result_hash(result: SimulationResult) -> str:
    return _sha256(result.to_canonical())
