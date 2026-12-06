"""Structural validation and deterministic ordering (SEMANTICS.md §5, §6, §11).

`build_graph` checks references, input groups, node composition and cycles,
then computes the single topological order used for every step. It does not
evaluate any dependency rule.
"""

import heapq
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from engine.errors import CycleError, ModelValidationError, ValidationIssue
from engine.model import SINGLE_EDGE_RULES, Edge, InfrastructureModel, Node, RuleType

WEIGHTED_COMPOSITIONS = frozenset({RuleType.WEIGHTED, RuleType.THRESHOLD, RuleType.CAPACITY_RATIO})


@dataclass(frozen=True)
class InputGroup:
    name: str
    rule_type: RuleType
    edges: tuple[Edge, ...]  # sorted by edge ID


@dataclass(frozen=True)
class DependencyGraph:
    """A validated model plus its evaluation order. Build with `build_graph`."""

    model: InfrastructureModel
    order: tuple[str, ...]
    nodes: Mapping[str, Node]
    groups: Mapping[str, tuple[InputGroup, ...]]  # every node; groups sorted by name

    def governing_rule(self, node_id: str) -> RuleType | None:
        """`composition_rule` for several groups, the group's rule for one, None for none (§12.2)."""
        groups = self.groups[node_id]
        if len(groups) > 1:
            return self.nodes[node_id].composition_rule
        return groups[0].rule_type if groups else None


def topological_order(node_ids: Iterable[str], edges: Iterable[tuple[str, str]]) -> tuple[str, ...]:
    """Kahn's algorithm with a min-heap of ready nodes keyed by node ID
    (Unicode code point order). `edges` are (source, target) pairs whose
    endpoints must be in `node_ids`. Raises CycleError."""
    ids = sorted(set(node_ids))
    in_degree = {node_id: 0 for node_id in ids}
    successors: dict[str, list[str]] = {node_id: [] for node_id in ids}
    predecessors: dict[str, list[str]] = {node_id: [] for node_id in ids}
    for source, target in edges:
        successors[source].append(target)
        predecessors[target].append(source)
        in_degree[target] += 1

    ready = [node_id for node_id in ids if in_degree[node_id] == 0]
    heapq.heapify(ready)
    order: list[str] = []
    while ready:
        node_id = heapq.heappop(ready)
        order.append(node_id)
        for target in successors[node_id]:
            in_degree[target] -= 1
            if in_degree[target] == 0:
                heapq.heappush(ready, target)

    if len(order) != len(ids):
        raise CycleError(_find_cycle(set(ids) - set(order), predecessors))
    return tuple(order)


def _find_cycle(remaining: set[str], predecessors: Mapping[str, list[str]]) -> list[str]:
    # Every node left after Kahn's algorithm has a predecessor that is also left,
    # so walking predecessors from any of them must revisit a node.
    current = min(remaining)
    path: list[str] = []
    position: dict[str, int] = {}
    while current not in position:
        position[current] = len(path)
        path.append(current)
        current = min(p for p in predecessors[current] if p in remaining)
    cycle = list(reversed(path[position[current]:]))  # dependency direction
    start = cycle.index(min(cycle))
    cycle = cycle[start:] + cycle[:start]
    return cycle + [cycle[0]]


def _issue(issues: list[ValidationIssue], path: str, code: str, message: str) -> None:
    issues.append(ValidationIssue(path, code, message))


def build_graph(model: InfrastructureModel) -> DependencyGraph:
    """Validate graph structure and compute the evaluation order. Raises ModelValidationError."""
    issues: list[ValidationIssue] = []
    nodes = {node.id: node for node in model.nodes}

    reference_ok = True
    grouped: dict[str, dict[str, list[Edge]]] = defaultdict(lambda: defaultdict(list))
    for edge in model.edges:
        for key, ref in (("source_id", edge.source_id), ("target_id", edge.target_id)):
            if ref not in nodes:
                _issue(issues, f"edges[{edge.id}].{key}", "unknown_reference", f"no node with ID {ref!r}")
                reference_ok = False
        if edge.source_id == edge.target_id:
            _issue(issues, f"edges[{edge.id}]", "self_dependency", "an edge must not connect a node to itself")
            reference_ok = False
        if edge.target_id in nodes:
            grouped[edge.target_id][edge.input_group].append(edge)

    groups: dict[str, tuple[InputGroup, ...]] = {}
    for node_id in sorted(nodes):
        node = nodes[node_id]
        node_groups = []
        for name in sorted(grouped[node_id]):
            edges = sorted(grouped[node_id][name], key=lambda edge: edge.id)
            path = f"nodes[{node_id}].groups[{name}]"
            rules = sorted({edge.rule_type.value for edge in edges})
            if len(rules) > 1:
                _issue(issues, path, "mixed_rule_types",
                       f"all edges in a group must share one rule_type, got {', '.join(rules)}")
                continue
            rule = edges[0].rule_type
            if rule in SINGLE_EDGE_RULES and len(edges) != 1:
                _issue(issues, path, "group_size",
                       f"a {rule.value} group must contain exactly one edge, got {len(edges)}")
            if rule is RuleType.WEIGHTED and sum(edge.weight for edge in edges) == 0:
                _issue(issues, path, "zero_weight_total", "WEIGHTED group weights must sum to more than 0")
            node_groups.append(InputGroup(name, rule, tuple(edges)))
        groups[node_id] = tuple(node_groups)
        _check_composition(node, sorted(grouped[node_id]), issues)

    order: tuple[str, ...] = ()
    if reference_ok:
        try:
            order = topological_order(nodes, ((edge.source_id, edge.target_id) for edge in model.edges))
        except CycleError as exc:
            _issue(issues, "edges", "cycle", str(exc))

    if issues:
        raise ModelValidationError(issues)
    return DependencyGraph(
        model=model,
        order=order,
        nodes=MappingProxyType(dict(sorted(nodes.items()))),
        groups=MappingProxyType(groups),
    )


def _check_composition(node: Node, group_names: list[str], issues: list[ValidationIssue]) -> None:
    path = f"nodes[{node.id}]"
    several = len(group_names) > 1
    rule = node.composition_rule
    if several and rule is None:
        _issue(issues, f"{path}.composition_rule", "missing_field",
               f"required because the node has {len(group_names)} input groups")
    if not several and rule is not None:
        _issue(issues, f"{path}.composition_rule", "forbidden_field",
               "only permitted on nodes with more than one input group")
    effective = rule if several else None

    # [CONFIRM-2] provisional: node-level THRESHOLD and CAPACITY_RATIO also use group_weights.
    needs_weights = effective in WEIGHTED_COMPOSITIONS
    weights = node.group_weights
    if needs_weights and weights is None:
        _issue(issues, f"{path}.group_weights", "missing_field", f"required for composition_rule {effective.value}")
    if not needs_weights and weights is not None:
        _issue(issues, f"{path}.group_weights", "forbidden_field", "only permitted with a WEIGHTED, THRESHOLD or CAPACITY_RATIO composition_rule")
    if needs_weights and weights is not None:
        missing = sorted(set(group_names) - set(weights))
        extra = sorted(set(weights) - set(group_names))
        if missing or extra:
            parts = ([f"missing {', '.join(missing)}"] if missing else []) + ([f"unknown {', '.join(extra)}"] if extra else [])
            _issue(issues, f"{path}.group_weights", "group_weights_mismatch",
                   f"must have exactly one weight per input group ({'; '.join(parts)})")
        elif sum(weights.values()) == 0:
            _issue(issues, f"{path}.group_weights", "zero_weight_total", "group weights must sum to more than 0")

    for key, wanted in (("composition_threshold_bp", RuleType.THRESHOLD), ("composition_required_bp", RuleType.CAPACITY_RATIO)):
        present = getattr(node, key) is not None
        if effective is wanted and not present:
            _issue(issues, f"{path}.{key}", "missing_field", f"required for composition_rule {wanted.value}")
        if effective is not wanted and present:
            _issue(issues, f"{path}.{key}", "forbidden_field", f"only permitted with composition_rule {wanted.value}")
