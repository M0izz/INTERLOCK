"""Rule functions against hand-calculated values (SEMANTICS.md §5.2–§5.6, §6)."""

import pytest

from engine import compose_groups, parse_model, rule_and, rule_capacity_ratio, rule_or, rule_threshold, rule_weighted


@pytest.mark.parametrize("values,expected", [
    ([9000, 6000], 6000),          # §5.2 example
    ([0, 10000], 0),
    ([1, 9999], 1),
    ([9999, 10000], 9999),
    ([10000], 10000),
    ([10000, 10000, 1], 1),
])
def test_and_returns_minimum(values, expected):
    assert rule_and(values) == expected


@pytest.mark.parametrize("values,expected", [
    ([0, 8000], 8000),             # §5.3 example
    ([1, 9999], 9999),
    ([0, 0], 0),
    ([0, 1], 1),
    ([10000, 9999], 10000),
])
def test_or_returns_maximum_not_sum(values, expected):
    assert rule_or(values) == expected


@pytest.mark.parametrize("pairs,expected", [
    ([(3, 8000), (1, 4000)], 7000),    # §5.4 example: 28000 / 4
    ([(1, 10000), (2, 0)], 3333),      # 10000 / 3 = 3333.33 -> 3333
    ([(1, 1), (1, 0)], 0),             # 1 / 2 = 0.5 -> 0
    ([(2, 9999), (1, 10000)], 9999),   # 29998 / 3 = 9999.33 -> 9999
    ([(1, 9999), (1, 10000)], 9999),   # 19999 / 2 = 9999.5 -> 9999
    ([(0, 10000), (1, 5000)], 5000),   # zero weight contributes nothing
    ([(5, 10000)], 10000),
    ([(7, 0)], 0),
])
def test_weighted_floors(pairs, expected):
    assert rule_weighted(pairs) == expected


def test_weighted_zero_total_rejected():
    with pytest.raises(ValueError):
        rule_weighted([(0, 5000), (0, 6000)])


@pytest.mark.parametrize("capacity,threshold,expected", [
    (7500, 7000, 10000),           # §5.5 example
    (6999, 7000, 0),               # §5.5 example
    (7000, 7000, 10000),           # inclusive
    (0, 1, 0),
    (1, 1, 10000),
    (9999, 10000, 0),
    (10000, 10000, 10000),
    (0, 0, 10000),                 # node-level threshold may be 0
])
def test_threshold_is_inclusive(capacity, threshold, expected):
    assert rule_threshold(capacity, threshold) == expected


@pytest.mark.parametrize("capacity,required,expected", [
    (6000, 8000, 7500),            # §5.6 example
    (10000, 10000, 10000),
    (9999, 10000, 9999),
    (1, 10000, 1),
    (0, 5000, 0),
    (9000, 8000, 10000),           # 11250 clamped to 10000
    (10000, 1, 10000),             # 100000000 clamped
    (1, 3, 3333),                  # 10000 / 3 -> 3333
    (2, 3, 6666),                  # 20000 / 3 = 6666.67 -> 6666
])
def test_capacity_ratio_floors_and_clamps(capacity, required, expected):
    assert rule_capacity_ratio(capacity, required) == expected


def test_capacity_ratio_zero_required_rejected():
    with pytest.raises(ValueError):
        rule_capacity_ratio(5000, 0)


def composed_node(node, **fields):
    return parse_model({"nodes": [node("T", **fields)], "edges": []}).nodes[0]


def test_compose_and_or(node):
    assert compose_groups(composed_node(node, composition_rule="AND"), {"G1": 8000, "G2": 6000}) == 6000
    assert compose_groups(composed_node(node, composition_rule="OR"), {"G1": 8000, "G2": 6000}) == 8000


def test_compose_weighted(node):
    target = composed_node(node, composition_rule="WEIGHTED", group_weights={"G1": 3, "G2": 1})
    assert compose_groups(target, {"G1": 8000, "G2": 4000}) == 7000


def test_compose_threshold_uses_weighted_aggregate(node):  # [CONFIRM-2]
    at = composed_node(node, composition_rule="THRESHOLD", group_weights={"G1": 1, "G2": 1}, composition_threshold_bp=7000)
    above = composed_node(node, composition_rule="THRESHOLD", group_weights={"G1": 1, "G2": 1}, composition_threshold_bp=7001)
    assert compose_groups(at, {"G1": 8000, "G2": 6000}) == 10000     # A = 14000 / 2 = 7000 >= 7000
    assert compose_groups(above, {"G1": 8000, "G2": 6000}) == 0      # 7000 < 7001


def test_compose_capacity_ratio_uses_weighted_aggregate(node):  # [CONFIRM-2]
    target = composed_node(node, composition_rule="CAPACITY_RATIO", group_weights={"G1": 1, "G2": 1},
                           composition_required_bp=8000)
    assert compose_groups(target, {"G1": 8000, "G2": 6000}) == 8750  # 7000 * 10000 / 8000
    assert compose_groups(target, {"G1": 10000, "G2": 9000}) == 10000  # 9500 -> 11875 clamped
