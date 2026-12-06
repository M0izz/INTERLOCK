"""Dependency rules (SEMANTICS.md §5.2–§5.6, §6). Integer arithmetic only;
every division is floor division on non-negative integers."""

from collections.abc import Mapping, Sequence

from engine.model import BP_MAX, Node, RuleType


def rule_and(capacities: Sequence[int]) -> int:
    if not capacities:
        raise ValueError("AND needs at least one input")
    return min(capacities)


def rule_or(capacities: Sequence[int]) -> int:
    if not capacities:
        raise ValueError("OR needs at least one input")
    return max(capacities)


def rule_weighted(weighted_capacities: Sequence[tuple[int, int]]) -> int:
    """floor(sum(w * c) / sum(w)) over (weight, capacity) pairs."""
    total_weight = sum(weight for weight, _ in weighted_capacities)
    if total_weight <= 0:
        raise ValueError("WEIGHTED needs weights summing to more than 0")
    return sum(weight * capacity for weight, capacity in weighted_capacities) // total_weight


def rule_threshold(capacity: int, threshold_bp: int) -> int:
    """10000 if capacity >= threshold (inclusive), otherwise 0."""
    return BP_MAX if capacity >= threshold_bp else 0


def rule_capacity_ratio(capacity: int, required_bp: int) -> int:
    """min(10000, floor(capacity * 10000 / required))."""
    if required_bp <= 0:
        raise ValueError("CAPACITY_RATIO needs required capacity greater than 0")
    return min(BP_MAX, capacity * BP_MAX // required_bp)


def compose_groups(node: Node, group_capacities: Mapping[str, int]) -> int:
    """Combine several group results with the node's composition_rule (§6)."""
    rule = node.composition_rule
    values = [group_capacities[name] for name in sorted(group_capacities)]
    if rule is RuleType.AND:
        return rule_and(values)
    if rule is RuleType.OR:
        return rule_or(values)
    if node.group_weights is None:
        raise ValueError(f"composition_rule {rule} needs group_weights")
    # [CONFIRM-2] provisional: THRESHOLD and CAPACITY_RATIO aggregate with the group-weighted average.
    aggregate = rule_weighted([(node.group_weights[name], group_capacities[name]) for name in sorted(group_capacities)])
    if rule is RuleType.WEIGHTED:
        return aggregate
    if rule is RuleType.THRESHOLD and node.composition_threshold_bp is not None:
        return rule_threshold(aggregate, node.composition_threshold_bp)
    if rule is RuleType.CAPACITY_RATIO and node.composition_required_bp is not None:
        return rule_capacity_ratio(aggregate, node.composition_required_bp)
    raise ValueError(f"node {node.id} has an incomplete composition declaration")
