"""Dependency evaluation D_i(t) (SEMANTICS.md §5.1, §5.7, §6).

Computes dependency availability only, from explicitly supplied effective
capacities. It does not compute effective capacity, damage, backup, repairs,
operating states, provenance or metrics.

Inputs for step t (t >= 1):
- `current`: effective capacities C_u(t) already computed in this step, keyed by
  node ID. Required for the source of every zero-delay edge that is read.
- `history`: committed snapshots {step: {node ID: C_u(step)}} for steps
  1..t-1. A delayed edge with delay d reads C_u(max(0, t - d)); step 0 is the
  declared initial capacity from the model and must not be supplied.
A required value that is not supplied raises EvaluationInputError. There is no
fallback value.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from engine.errors import EvaluationInputError, ValidationIssue
from engine.graph import DependencyGraph, InputGroup
from engine.model import BP_MAX, RuleType
from engine.rules import (
    compose_groups,
    rule_and,
    rule_capacity_ratio,
    rule_or,
    rule_threshold,
    rule_weighted,
)


@dataclass(frozen=True)
class EdgeInput:
    edge_id: str
    source_id: str
    propagation_delay_steps: int
    read_step: int
    capacity_bp: int


@dataclass(frozen=True)
class GroupResult:
    input_group: str
    rule_type: RuleType
    capacity_bp: int
    inputs: tuple[EdgeInput, ...]  # sorted by edge ID


@dataclass(frozen=True)
class NodeDependencyResult:
    node_id: str
    rule_type: RuleType | None  # governing rule; None for nodes without inbound edges
    dependency_bp: int
    groups: tuple[GroupResult, ...]  # sorted by group name


@dataclass(frozen=True)
class DependencyEvaluation:
    step: int
    nodes: tuple[NodeDependencyResult, ...]  # sorted by node ID (§17.1)

    def dependency_bp(self, node_id: str) -> int:
        for result in self.nodes:
            if result.node_id == node_id:
                return result.dependency_bp
        raise KeyError(node_id)


def _check_capacities(values: Any, path: str, graph: DependencyGraph, issues: list[ValidationIssue]) -> dict[str, int]:
    if not isinstance(values, Mapping):
        issues.append(ValidationIssue(path, "not_object", f"must be a mapping of node ID to capacity, got {type(values).__name__}"))
        return {}
    checked: dict[str, int] = {}
    for node_id, capacity in values.items():
        entry = f"{path}[{node_id}]"
        if node_id not in graph.nodes:
            issues.append(ValidationIssue(entry, "unknown_reference", f"no node with ID {node_id!r}"))
        elif isinstance(capacity, bool) or not isinstance(capacity, int):
            issues.append(ValidationIssue(entry, "not_integer", f"must be an integer, got {type(capacity).__name__}"))
        elif not 0 <= capacity <= BP_MAX:
            issues.append(ValidationIssue(entry, "out_of_range", f"must be between 0 and {BP_MAX}, got {capacity}"))
        else:
            checked[node_id] = capacity
    return checked


def _check_inputs(graph: DependencyGraph, step: Any, current: Any, history: Any) -> tuple[dict[str, int], dict[int, dict[str, int]]]:
    issues: list[ValidationIssue] = []
    if isinstance(step, bool) or not isinstance(step, int) or step < 1:
        raise EvaluationInputError([ValidationIssue("step", "invalid_step", f"must be an integer >= 1, got {step!r}")])
    checked_current = _check_capacities(current, "current", graph, issues)
    checked_history: dict[int, dict[str, int]] = {}
    if not isinstance(history, Mapping):
        issues.append(ValidationIssue("history", "not_object", f"must be a mapping of step to snapshot, got {type(history).__name__}"))
    else:
        for past_step, snapshot in history.items():
            if isinstance(past_step, bool) or not isinstance(past_step, int) or not 1 <= past_step < step:
                issues.append(ValidationIssue(f"history[{past_step}]", "invalid_step",
                                              f"history steps must be integers from 1 to {step - 1}; step 0 comes from the model"))
                continue
            checked_history[past_step] = _check_capacities(snapshot, f"history[{past_step}]", graph, issues)
    if issues:
        raise EvaluationInputError(issues)
    return checked_current, checked_history


def _read_input(graph, edge, step, current, history, issues) -> EdgeInput | None:
    delay = edge.propagation_delay_steps
    source = edge.source_id
    if delay == 0:
        read_step = step
        if source not in current:
            issues.append(ValidationIssue(f"current[{source}]", "missing_current",
                                          f"edge {edge.id} has delay 0 and needs C_{source}({step})"))
            return None
        capacity = current[source]
    else:
        read_step = max(0, step - delay)
        if read_step == 0:
            capacity = graph.nodes[source].initial_capacity_bp
        elif read_step not in history:
            issues.append(ValidationIssue(f"history[{read_step}]", "missing_history",
                                          f"edge {edge.id} has delay {delay} and needs the committed snapshot of step {read_step}"))
            return None
        elif source not in history[read_step]:
            issues.append(ValidationIssue(f"history[{read_step}][{source}]", "missing_history",
                                          f"edge {edge.id} has delay {delay} and needs C_{source}({read_step})"))
            return None
        else:
            capacity = history[read_step][source]
    return EdgeInput(edge.id, source, delay, read_step, capacity)


def _evaluate_group(group: InputGroup, inputs: list[EdgeInput]) -> int:
    capacities = [item.capacity_bp for item in inputs]
    if group.rule_type is RuleType.AND:
        return rule_and(capacities)
    if group.rule_type is RuleType.OR:
        return rule_or(capacities)
    if group.rule_type is RuleType.WEIGHTED:
        return rule_weighted([(edge.weight, item.capacity_bp) for edge, item in zip(group.edges, inputs)])
    (edge,), (capacity,) = group.edges, capacities  # validated: exactly one edge
    if edge.required_capacity_bp is None:
        raise ValueError(f"edge {edge.id} has no required_capacity_bp")
    if group.rule_type is RuleType.THRESHOLD:
        return rule_threshold(capacity, edge.required_capacity_bp)
    return rule_capacity_ratio(capacity, edge.required_capacity_bp)


def _evaluate(graph, node_id, step, current, history, issues) -> NodeDependencyResult | None:
    group_results: list[GroupResult] = []
    complete = True
    for group in graph.groups[node_id]:
        inputs = [_read_input(graph, edge, step, current, history, issues) for edge in group.edges]
        if any(item is None for item in inputs):
            complete = False
            continue
        group_results.append(GroupResult(group.name, group.rule_type, _evaluate_group(group, inputs), tuple(inputs)))
    if not complete:
        return None
    if not group_results:
        dependency = BP_MAX  # no inbound edges (§6)
    elif len(group_results) == 1:
        dependency = group_results[0].capacity_bp
    else:
        dependency = compose_groups(graph.nodes[node_id], {g.input_group: g.capacity_bp for g in group_results})
    return NodeDependencyResult(node_id, graph.governing_rule(node_id), dependency, tuple(group_results))


def evaluate_node(
    graph: DependencyGraph,
    node_id: str,
    step: int,
    current: Mapping[str, int],
    history: Mapping[int, Mapping[str, int]],
) -> NodeDependencyResult:
    """D_i(t) for one node. Raises EvaluationInputError for missing or invalid inputs."""
    if node_id not in graph.nodes:
        raise EvaluationInputError([ValidationIssue("node_id", "unknown_reference", f"no node with ID {node_id!r}")])
    checked_current, checked_history = _check_inputs(graph, step, current, history)
    issues: list[ValidationIssue] = []
    result = _evaluate(graph, node_id, step, checked_current, checked_history, issues)
    if result is None:
        raise EvaluationInputError(issues)
    return result


def evaluate_dependencies(
    graph: DependencyGraph,
    step: int,
    current: Mapping[str, int],
    history: Mapping[int, Mapping[str, int]],
) -> DependencyEvaluation:
    """D_i(t) for every node, evaluated in the graph's topological order.
    Raises EvaluationInputError listing every missing or invalid input."""
    checked_current, checked_history = _check_inputs(graph, step, current, history)
    issues: list[ValidationIssue] = []
    results = [_evaluate(graph, node_id, step, checked_current, checked_history, issues) for node_id in graph.order]
    if issues:
        raise EvaluationInputError(issues)
    return DependencyEvaluation(step, tuple(sorted((r for r in results if r is not None), key=lambda r: r.node_id)))
