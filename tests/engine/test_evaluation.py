"""Dependency evaluation D_i(t) against hand-calculated values."""

import itertools

import pytest

from engine import EvaluationInputError, RuleType, evaluate_dependencies, evaluate_node, validate_model


def codes(excinfo):
    return {(issue.path, issue.code) for issue in excinfo.value.issues}


# --- golden fixture model, values from SEMANTICS.md §18.6 -------------------

def test_golden_step_1_dependencies(golden):
    graph = validate_model(golden)
    # C(1) from §18.6: GRID 10000, SUB 0, PUMP 10000, WATER 10000.
    current = {"GRID": 10000, "SUB": 0, "PUMP": 10000, "WATER": 10000}
    result = evaluate_dependencies(graph, 1, current, {})
    assert {r.node_id: r.dependency_bp for r in result.nodes} == {
        "GRID": 10000, "SUB": 10000, "PUMP": 0, "WATER": 10000, "HOSP": 10000,
    }


def test_golden_step_3_dependencies(golden):
    graph = validate_model(golden)
    # C(3) from §18.6: GRID 10000, SUB 0, PUMP 0, WATER 0.
    current = {"GRID": 10000, "SUB": 0, "PUMP": 0, "WATER": 0}
    result = evaluate_dependencies(graph, 3, current, {})
    assert {r.node_id: r.dependency_bp for r in result.nodes} == {
        "GRID": 10000, "SUB": 10000, "PUMP": 0, "WATER": 0, "HOSP": 0,
    }
    pump = next(r for r in result.nodes if r.node_id == "PUMP")
    assert pump.rule_type is RuleType.CAPACITY_RATIO
    (group,) = pump.groups
    assert (group.input_group, group.capacity_bp) == ("G1", 0)
    assert [(i.edge_id, i.source_id, i.read_step, i.capacity_bp) for i in group.inputs] == [("E2", "SUB", 3, 0)]


def test_results_sorted_by_node_id(golden):
    result = evaluate_dependencies(validate_model(golden), 1,
                                   {"GRID": 10000, "SUB": 10000, "PUMP": 10000, "WATER": 10000}, {})
    assert [r.node_id for r in result.nodes] == ["GRID", "HOSP", "PUMP", "SUB", "WATER"]
    assert result.step == 1


# --- single-group rules -----------------------------------------------------

def fan_in(node, edge, rule, weights=(1, 1)):
    return validate_model({
        "nodes": [node("A"), node("B"), node("T")],
        "edges": [edge("E1", "A", "T", rule=rule, weight=weights[0]), edge("E2", "B", "T", rule=rule, weight=weights[1])],
    })


@pytest.mark.parametrize("a,b,expected", [(9000, 6000, 6000), (0, 10000, 0), (1, 9999, 1), (10000, 10000, 10000)])
def test_and_group(node, edge, a, b, expected):
    result = evaluate_node(fan_in(node, edge, "AND"), "T", 1, {"A": a, "B": b}, {})
    assert result.dependency_bp == expected
    assert result.rule_type is RuleType.AND


@pytest.mark.parametrize("a,b,expected", [(0, 8000, 8000), (1, 9999, 9999), (0, 0, 0), (6000, 6000, 6000)])
def test_or_group(node, edge, a, b, expected):
    assert evaluate_node(fan_in(node, edge, "OR"), "T", 1, {"A": a, "B": b}, {}).dependency_bp == expected


@pytest.mark.parametrize("weights,a,b,expected", [
    ((3, 1), 8000, 4000, 7000),     # 28000 / 4
    ((1, 2), 10000, 0, 3333),       # 10000 / 3
    ((1, 1), 1, 0, 0),              # 1 / 2
    ((1, 1), 9999, 10000, 9999),    # 19999 / 2
    ((0, 1), 10000, 1, 1),          # zero weight ignored
])
def test_weighted_group(node, edge, weights, a, b, expected):
    graph = fan_in(node, edge, "WEIGHTED", weights)
    assert evaluate_node(graph, "T", 1, {"A": a, "B": b}, {}).dependency_bp == expected


def single(node, edge, rule, required, delay=0, initial=10000):
    return validate_model({
        "nodes": [node("A", initial_capacity_bp=initial), node("T")],
        "edges": [edge("E1", "A", "T", rule=rule, required=required, delay=delay)],
    })


@pytest.mark.parametrize("capacity,required,expected", [
    (7500, 7000, 10000), (7000, 7000, 10000), (6999, 7000, 0), (0, 1, 0), (1, 1, 10000),
    (9999, 10000, 0), (10000, 10000, 10000),
])
def test_threshold_group(node, edge, capacity, required, expected):
    graph = single(node, edge, "THRESHOLD", required)
    assert evaluate_node(graph, "T", 1, {"A": capacity}, {}).dependency_bp == expected


@pytest.mark.parametrize("capacity,required,expected", [
    (6000, 8000, 7500), (0, 10000, 0), (1, 10000, 1), (9999, 10000, 9999), (10000, 10000, 10000),
    (9000, 8000, 10000), (1, 3, 3333), (2, 3, 6666),
])
def test_capacity_ratio_group(node, edge, capacity, required, expected):
    graph = single(node, edge, "CAPACITY_RATIO", required)
    assert evaluate_node(graph, "T", 1, {"A": capacity}, {}).dependency_bp == expected


def test_node_without_inbound_edges(node, edge):
    graph = validate_model({"nodes": [node("A"), node("B"), node("LONE")], "edges": [edge("E1", "A", "B")]})
    result = evaluate_dependencies(graph, 1, {"A": 4000}, {})
    lone = next(r for r in result.nodes if r.node_id == "LONE")
    assert (lone.dependency_bp, lone.rule_type, lone.groups) == (10000, None, ())
    assert result.dependency_bp("A") == 10000
    assert result.dependency_bp("B") == 4000


# --- several input groups ---------------------------------------------------

def multi_group(node, edge, **target):
    return validate_model({
        "nodes": [node("A"), node("B"), node("C"), node("D"), node("T", **target)],
        "edges": [
            edge("E1", "A", "T", group="G1", rule="AND"),
            edge("E2", "B", "T", group="G1", rule="AND"),
            edge("E3", "C", "T", group="G2", rule="OR"),
            edge("E4", "D", "T", group="G2", rule="OR"),
        ],
    })


CURRENT = {"A": 8000, "B": 9000, "C": 0, "D": 4000}  # G1 = min(8000, 9000) = 8000; G2 = max(0, 4000) = 4000


@pytest.mark.parametrize("target,expected", [
    ({"composition_rule": "AND"}, 4000),
    ({"composition_rule": "OR"}, 8000),
    ({"composition_rule": "WEIGHTED", "group_weights": {"G1": 3, "G2": 1}}, 7000),        # 28000 / 4
    ({"composition_rule": "WEIGHTED", "group_weights": {"G1": 1, "G2": 2}}, 5333),        # 16000 / 3
    ({"composition_rule": "THRESHOLD", "group_weights": {"G1": 1, "G2": 1}, "composition_threshold_bp": 6000}, 10000),
    ({"composition_rule": "THRESHOLD", "group_weights": {"G1": 1, "G2": 1}, "composition_threshold_bp": 6001}, 0),
    ({"composition_rule": "CAPACITY_RATIO", "group_weights": {"G1": 1, "G2": 1}, "composition_required_bp": 8000}, 7500),
])
def test_multiple_groups_use_declared_composition(node, edge, target, expected):
    result = evaluate_node(multi_group(node, edge, **target), "T", 1, CURRENT, {})
    assert [(g.input_group, g.rule_type, g.capacity_bp) for g in result.groups] == [
        ("G1", RuleType.AND, 8000), ("G2", RuleType.OR, 4000),
    ]
    assert result.dependency_bp == expected
    assert result.rule_type is RuleType(target["composition_rule"])


# --- propagation delay ------------------------------------------------------

@pytest.mark.parametrize("step,expected_read_step,expected", [
    (1, 0, 6000),   # max(0, 1 - 2) = 0 -> declared initial capacity
    (2, 0, 6000),   # 2 - 2 = 0 -> declared initial capacity (boundary)
    (3, 1, 4000),   # 3 - 2 = 1 -> history[1] (boundary)
    (4, 2, 0),      # history[2]
    (5, 3, 9999),   # history[3]
])
def test_delayed_edge_reads_history(node, edge, step, expected_read_step, expected):
    graph = single(node, edge, "CAPACITY_RATIO", 10000, delay=2, initial=6000)
    history = {1: {"A": 4000}, 2: {"A": 0}, 3: {"A": 9999}, 4: {"A": 10000}}
    history = {s: snap for s, snap in history.items() if s < step}
    result = evaluate_node(graph, "T", step, {"A": 1}, history)  # current value of A must not be used
    (item,) = result.groups[0].inputs
    assert (item.read_step, item.capacity_bp, item.propagation_delay_steps) == (expected_read_step, expected, 2)
    assert result.dependency_bp == expected


def test_delay_one_reads_previous_step(node, edge):
    graph = single(node, edge, "AND", None, delay=1, initial=10000)
    assert evaluate_node(graph, "T", 1, {}, {}).dependency_bp == 10000
    assert evaluate_node(graph, "T", 2, {}, {1: {"A": 2500}}).dependency_bp == 2500


def test_zero_delay_reads_current_step(node, edge):
    graph = single(node, edge, "AND", None, delay=0, initial=10000)
    result = evaluate_node(graph, "T", 3, {"A": 3750}, {1: {"A": 1}, 2: {"A": 2}})
    assert result.dependency_bp == 3750
    assert result.groups[0].inputs[0].read_step == 3


def test_mixed_delays_in_one_group(node, edge):
    graph = validate_model({
        "nodes": [node("A"), node("B"), node("T")],
        "edges": [edge("E1", "A", "T", rule="AND", delay=0), edge("E2", "B", "T", rule="AND", delay=1)],
    })
    result = evaluate_node(graph, "T", 2, {"A": 7000}, {1: {"B": 5000}})
    assert result.dependency_bp == 5000  # min(C_A(2)=7000, C_B(1)=5000)


# --- missing or invalid inputs ----------------------------------------------

def test_missing_history_snapshot_is_an_error(node, edge):
    graph = single(node, edge, "AND", None, delay=2)
    with pytest.raises(EvaluationInputError) as info:
        evaluate_node(graph, "T", 3, {}, {})
    assert codes(info) == {("history[1]", "missing_history")}


def test_missing_node_in_history_snapshot_is_an_error(node, edge):
    graph = single(node, edge, "AND", None, delay=1)
    with pytest.raises(EvaluationInputError) as info:
        evaluate_node(graph, "T", 2, {}, {1: {"T": 10000}})
    assert codes(info) == {("history[1][A]", "missing_history")}


def test_missing_current_capacity_is_an_error(node, edge):
    graph = single(node, edge, "AND", None, delay=0)
    with pytest.raises(EvaluationInputError) as info:
        evaluate_node(graph, "T", 1, {}, {})
    assert codes(info) == {("current[A]", "missing_current")}


def test_all_missing_inputs_reported(golden):
    with pytest.raises(EvaluationInputError) as info:
        evaluate_dependencies(validate_model(golden), 1, {"GRID": 10000}, {})
    assert codes(info) == {("current[SUB]", "missing_current"), ("current[PUMP]", "missing_current"),
                           ("current[WATER]", "missing_current")}


@pytest.mark.parametrize("history,path", [
    ({0: {"A": 10000}}, "history[0]"),   # step 0 is declared by the model
    ({2: {"A": 10000}}, "history[2]"),   # not yet committed at step 2
    ({5: {"A": 10000}}, "history[5]"),
])
def test_history_steps_must_precede_current_step(node, edge, history, path):
    graph = single(node, edge, "AND", None, delay=1)
    with pytest.raises(EvaluationInputError) as info:
        evaluate_node(graph, "T", 2, {}, {1: {"A": 1}, **history})
    assert codes(info) == {(path, "invalid_step")}


@pytest.mark.parametrize("value,code", [(10001, "out_of_range"), (-1, "out_of_range"), (5000.0, "not_integer"), (True, "not_integer")])
def test_invalid_capacity_input(node, edge, value, code):
    graph = single(node, edge, "AND", None)
    with pytest.raises(EvaluationInputError) as info:
        evaluate_node(graph, "T", 1, {"A": value}, {})
    assert codes(info) == {("current[A]", code)}


def test_invalid_history_capacity(node, edge):
    graph = single(node, edge, "AND", None, delay=1)
    with pytest.raises(EvaluationInputError) as info:
        evaluate_node(graph, "T", 2, {}, {1: {"A": 0.5}})
    assert codes(info) == {("history[1][A]", "not_integer")}


def test_unknown_node_in_inputs(node, edge):
    graph = single(node, edge, "AND", None)
    with pytest.raises(EvaluationInputError) as info:
        evaluate_node(graph, "T", 1, {"A": 1, "GHOST": 1}, {})
    assert codes(info) == {("current[GHOST]", "unknown_reference")}


@pytest.mark.parametrize("step", [0, -1, 1.0, True, "1"])
def test_invalid_step(node, edge, step):
    graph = single(node, edge, "AND", None)
    with pytest.raises(EvaluationInputError) as info:
        evaluate_node(graph, "T", step, {"A": 1}, {})
    assert codes(info) == {("step", "invalid_step")}


def test_unknown_node_id(node, edge):
    with pytest.raises(EvaluationInputError) as info:
        evaluate_node(single(node, edge, "AND", None), "NOPE", 1, {}, {})
    assert codes(info) == {("node_id", "unknown_reference")}


# --- determinism --------------------------------------------------------------

def test_repeated_runs_identical(golden):
    graph = validate_model(golden)
    current = {"GRID": 10000, "SUB": 0, "PUMP": 0, "WATER": 0}
    runs = [evaluate_dependencies(graph, 3, dict(current), {}) for _ in range(5)]
    assert all(run == runs[0] for run in runs)
    assert repr(runs[0]) == repr(evaluate_dependencies(validate_model(golden), 3, current, {}))


def test_input_ordering_does_not_change_results(node, edge):
    nodes = [node("A"), node("B"), node("C"), node("T")]
    edges = [edge("E1", "A", "T", rule="WEIGHTED", weight=3), edge("E2", "B", "T", rule="WEIGHTED", weight=1),
             edge("E3", "C", "T", rule="WEIGHTED", weight=2)]
    current = {"A": 9000, "B": 1, "C": 4999}
    expected = (3 * 9000 + 1 * 1 + 2 * 4999) // 6  # 36999 // 6 = 6166
    assert expected == 6166
    results = set()
    for node_order in itertools.permutations(nodes):
        for edge_order in itertools.permutations(edges):
            graph = validate_model({"nodes": list(node_order), "edges": list(edge_order)})
            results.add(evaluate_dependencies(graph, 1, dict(reversed(list(current.items()))), {}))
    assert len(results) == 1
    assert results.pop().dependency_bp("T") == 6166
