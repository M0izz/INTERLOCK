"""INTERLOCK simulation engine.

Pure Python, standard library only. The engine must stay independent of the
backend (FastAPI), the frontend, any database and any LLM code: nothing in this
package may import those. The backend imports the engine, never the reverse.

Implemented so far (see SEMANTICS.md): the validated infrastructure model,
graph validation with deterministic topological ordering, and dependency
evaluation D_i(t). Damage, backup, repairs, operating states, provenance and
metrics are not implemented yet.

Public interface:
    validate_model(data) -> DependencyGraph      parse_model + build_graph
    parse_model(data) -> InfrastructureModel     field-level validation
    build_graph(model) -> DependencyGraph        references, groups, composition, cycles, order
    topological_order(node_ids, edges)           Kahn's algorithm, min-heap by node ID
    evaluate_dependencies(graph, step, current, history) -> DependencyEvaluation
    evaluate_node(graph, node_id, step, current, history) -> NodeDependencyResult
    rule_and / rule_or / rule_weighted / rule_threshold / rule_capacity_ratio / compose_groups
Errors: ModelValidationError and EvaluationInputError (both carry `.issues`), CycleError.
"""

from typing import Any

from engine.errors import CycleError, EvaluationInputError, ModelValidationError, ValidationIssue
from engine.evaluation import (
    DependencyEvaluation,
    EdgeInput,
    GroupResult,
    NodeDependencyResult,
    evaluate_dependencies,
    evaluate_node,
)
from engine.graph import DependencyGraph, InputGroup, build_graph, topological_order
from engine.model import BP_MAX, Edge, EvidenceStatus, InfrastructureModel, Node, NodeKind, RuleType, parse_model
from engine.rules import compose_groups, rule_and, rule_capacity_ratio, rule_or, rule_threshold, rule_weighted

__version__ = "0.0.1"


def validate_model(data: Any) -> DependencyGraph:
    """Validate plain model data and return the ordered dependency graph."""
    return build_graph(parse_model(data))


__all__ = [
    "BP_MAX", "CycleError", "DependencyEvaluation", "DependencyGraph", "Edge", "EdgeInput",
    "EvaluationInputError", "EvidenceStatus", "GroupResult", "InfrastructureModel", "InputGroup",
    "ModelValidationError", "Node", "NodeDependencyResult", "NodeKind", "RuleType", "ValidationIssue",
    "build_graph", "compose_groups", "evaluate_dependencies", "evaluate_node", "parse_model",
    "rule_and", "rule_capacity_ratio", "rule_or", "rule_threshold", "rule_weighted",
    "topological_order", "validate_model",
]
