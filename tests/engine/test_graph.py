import itertools

import pytest

from engine import CycleError, ModelValidationError, topological_order, validate_model


def test_chain_order():
    assert topological_order(["D", "C", "B", "A"], [("A", "B"), ("B", "C"), ("C", "D")]) == ("A", "B", "C", "D")


def test_order_follows_dependencies_not_names():
    assert topological_order(["A", "B", "C"], [("C", "B"), ("B", "A")]) == ("C", "B", "A")


def test_ties_broken_by_smallest_ready_id():
    # Ready at start: B, X. B first, then X, which frees A.
    assert topological_order(["X", "A", "B"], [("X", "A")]) == ("B", "X", "A")


def test_diamond():
    edges = [("S", "B"), ("S", "A"), ("A", "T"), ("B", "T")]
    assert topological_order(["T", "B", "A", "S"], edges) == ("S", "A", "B", "T")


def test_unicode_code_point_order():
    # Uppercase letters (U+0041..) sort before lowercase (U+0061..).
    assert topological_order(["b", "a", "B", "A"], []) == ("A", "B", "a", "b")


def test_disconnected_nodes_are_included():
    assert topological_order(["Z", "M", "A", "Q"], [("Q", "M")]) == ("A", "Q", "M", "Z")


def test_parallel_edges_between_same_nodes():
    assert topological_order(["A", "B"], [("A", "B"), ("A", "B")]) == ("A", "B")


@pytest.mark.parametrize("edges", list(itertools.permutations([("S", "B"), ("S", "A"), ("A", "T"), ("B", "T")])))
def test_input_order_does_not_change_order(edges):
    assert topological_order(["T", "A", "S", "B"], edges) == ("S", "A", "B", "T")


def test_two_node_cycle():
    with pytest.raises(CycleError) as info:
        topological_order(["A", "B"], [("A", "B"), ("B", "A")])
    assert info.value.cycle == ("A", "B", "A")


def test_longer_cycle_with_tail():
    edges = [("E", "A"), ("A", "B"), ("B", "C"), ("C", "D"), ("D", "A"), ("D", "F")]
    with pytest.raises(CycleError) as info:
        topological_order(["A", "B", "C", "D", "E", "F"], edges)
    assert info.value.cycle == ("A", "B", "C", "D", "A")
    assert str(info.value) == "dependency cycle: A -> B -> C -> D -> A"


def test_cycle_reported_from_smallest_id():
    with pytest.raises(CycleError) as info:
        topological_order(["X", "M", "K"], [("X", "M"), ("M", "K"), ("K", "X")])
    assert info.value.cycle == ("K", "X", "M", "K")


def test_model_cycle_error_message(node, edge):
    data = {"nodes": [node("N1"), node("N2"), node("N3")],
            "edges": [edge("E1", "N1", "N2"), edge("E2", "N2", "N3"), edge("E3", "N3", "N1", delay=1)]}
    with pytest.raises(ModelValidationError) as info:
        validate_model(data)
    (issue,) = info.value.issues
    assert (issue.path, issue.code) == ("edges", "cycle")
    assert issue.message == "dependency cycle: N1 -> N2 -> N3 -> N1"


def test_graph_groups_are_sorted_and_independent_of_input_order(node, edge):
    edges = [
        edge("E3", "C", "T", group="G2", rule="OR"),
        edge("E1", "A", "T", group="G1"),
        edge("E2", "B", "T", group="G1"),
        edge("E4", "D", "T", group="G2", rule="OR"),
    ]
    nodes = [node("A"), node("B"), node("C"), node("D"), node("T", composition_rule="AND")]
    graphs = [validate_model({"nodes": list(reversed(nodes)) if flip else nodes, "edges": order})
              for flip in (False, True) for order in itertools.permutations(edges)]
    first = graphs[0]
    assert [g.name for g in first.groups["T"]] == ["G1", "G2"]
    assert [e.id for e in first.groups["T"][0].edges] == ["E1", "E2"]
    assert [e.id for e in first.groups["T"][1].edges] == ["E3", "E4"]
    assert first.order == ("A", "B", "C", "D", "T")
    assert all(graph == first for graph in graphs)


def test_graph_order_for_golden_model(golden):
    shuffled = {"nodes": list(reversed(golden["nodes"])), "edges": list(reversed(golden["edges"]))}
    assert validate_model(shuffled).order == ("GRID", "SUB", "PUMP", "WATER", "HOSP")
