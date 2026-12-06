import pytest

from engine import EvidenceStatus, ModelValidationError, NodeKind, RuleType, parse_model, validate_model

NODE_REQUIRED = [
    "id", "name", "kind", "nominal_capacity_bp", "initial_capacity_bp", "failure_threshold_bp",
    "operating_threshold_bp", "service_weight", "backup_enabled", "backup_capacity_bp",
    "backup_endurance_steps", "backup_activation_threshold_bp", "repairable", "evidence_status",
]
EDGE_REQUIRED = [
    "id", "source_id", "target_id", "rule_type", "input_group", "weight",
    "propagation_delay_steps", "evidence_status",
]


def issues_of(data):
    with pytest.raises(ModelValidationError) as info:
        validate_model(data)
    return {(issue.path, issue.code) for issue in info.value.issues}


def two_nodes(node, edge, **edge_kwargs):
    return {"nodes": [node("A"), node("B")], "edges": [edge("E1", "A", "B", **edge_kwargs)]}


# --- valid models -----------------------------------------------------------

def test_valid_minimal_model(node):
    graph = validate_model({"nodes": [node("A")], "edges": []})
    assert graph.order == ("A",)
    (parsed,) = graph.model.nodes
    assert parsed.kind is NodeKind.ASSET
    assert parsed.initial_capacity_bp == 10000
    assert parsed.composition_rule is None
    assert graph.groups["A"] == ()


def test_golden_fixture_model_is_valid(golden):
    graph = validate_model(golden)
    assert graph.order == ("GRID", "SUB", "PUMP", "WATER", "HOSP")
    assert [n.id for n in graph.model.nodes] == ["GRID", "HOSP", "PUMP", "SUB", "WATER"]
    assert graph.nodes["PUMP"].backup_endurance_steps == 2


@pytest.mark.parametrize("status", ["SYNTHETIC", "ASSUMED", "VERIFIED"])
def test_evidence_status_is_kept_as_declared(node, edge, status):
    model = parse_model({"nodes": [node("A", evidence_status=status), node("B")],
                         "edges": [edge("E1", "A", "B", evidence_status=status)]})
    assert model.nodes[0].evidence_status is EvidenceStatus(status)
    assert model.edges[0].evidence_status is EvidenceStatus(status)


def test_validation_never_upgrades_evidence(node):
    model = parse_model({"nodes": [node("A", evidence_status="ASSUMED")], "edges": []})
    assert model.nodes[0].evidence_status is EvidenceStatus.ASSUMED


def test_metadata_is_descriptive_and_optional(node, edge):
    model = parse_model({"nodes": [node("A", metadata={"source": "team estimate"}), node("B")],
                         "edges": [edge("E1", "A", "B", metadata={"note": "feeder 3"})]})
    assert dict(model.nodes[0].metadata) == {"source": "team estimate"}
    assert dict(model.nodes[1].metadata) == {}
    assert dict(model.edges[0].metadata) == {"note": "feeder 3"}


def test_threshold_equal_failure_and_operating_is_valid(node):
    validate_model({"nodes": [node("A", failure_threshold_bp=5000, operating_threshold_bp=5000)], "edges": []})


@pytest.mark.parametrize("value", [0, 10000])
def test_capacity_bounds_are_inclusive(node, value):
    validate_model({"nodes": [node("A", nominal_capacity_bp=10000, initial_capacity_bp=value,
                                    failure_threshold_bp=value, operating_threshold_bp=value)], "edges": []})


# --- top level --------------------------------------------------------------

def test_model_must_be_object():
    assert issues_of([]) == {("model", "not_object")}


def test_model_requires_nodes_and_edges():
    assert issues_of({}) == {("model.nodes", "missing_field"), ("model.edges", "missing_field")}


def test_model_lists_must_be_lists(node):
    assert issues_of({"nodes": {"A": node("A")}, "edges": []}) == {("model.nodes", "not_list")}


def test_unknown_top_level_field(node):
    assert issues_of({"nodes": [node("A")], "edges": [], "events": []}) == {("model.events", "unknown_field")}


# --- IDs and references -----------------------------------------------------

def test_duplicate_node_id(node):
    assert ("nodes[A]", "duplicate_id") in issues_of({"nodes": [node("A"), node("A")], "edges": []})


def test_duplicate_edge_id(node, edge):
    data = {"nodes": [node("A"), node("B"), node("C")],
            "edges": [edge("E1", "A", "B"), edge("E1", "A", "C")]}
    assert issues_of(data) == {("edges[E1]", "duplicate_id")}


@pytest.mark.parametrize("bad_id", ["", "   ", 7, None])
def test_invalid_node_id(node, bad_id):
    assert ("nodes[0].id", "invalid_string") in issues_of({"nodes": [node(bad_id)], "edges": []})


def test_unknown_source_node(node, edge):
    data = {"nodes": [node("B")], "edges": [edge("E1", "A", "B")]}
    assert issues_of(data) == {("edges[E1].source_id", "unknown_reference")}


def test_unknown_target_node(node, edge):
    data = {"nodes": [node("A")], "edges": [edge("E1", "A", "B")]}
    assert issues_of(data) == {("edges[E1].target_id", "unknown_reference")}


def test_self_dependency(node, edge):
    data = {"nodes": [node("A")], "edges": [edge("E1", "A", "A")]}
    assert issues_of(data) == {("edges[E1]", "self_dependency")}


# --- required fields --------------------------------------------------------

@pytest.mark.parametrize("field", NODE_REQUIRED)
def test_missing_required_node_field(node, field):
    data = node("A")
    del data[field]
    path = "nodes[0]" if field == "id" else "nodes[A]"
    assert (f"{path}.{field}", "missing_field") in issues_of({"nodes": [data], "edges": []})


@pytest.mark.parametrize("field", EDGE_REQUIRED)
def test_missing_required_edge_field(node, edge, field):
    data = edge("E1", "A", "B")
    del data[field]
    path = "edges[0]" if field == "id" else "edges[E1]"
    assert (f"{path}.{field}", "missing_field") in issues_of({"nodes": [node("A"), node("B")], "edges": [data]})


def test_unknown_node_field(node):
    assert issues_of({"nodes": [node("A", repair_duration_steps=3)], "edges": []}) == {
        ("nodes[A].repair_duration_steps", "unknown_field")
    }


def test_backup_remaining_steps_is_not_an_input(node):
    assert ("nodes[A].backup_remaining_steps", "unknown_field") in issues_of(
        {"nodes": [node("A", backup_remaining_steps=2)], "edges": []})


# --- capacities and thresholds ----------------------------------------------

@pytest.mark.parametrize("field,value", [
    ("nominal_capacity_bp", 10001), ("nominal_capacity_bp", -1), ("initial_capacity_bp", -1),
    ("failure_threshold_bp", 10001), ("operating_threshold_bp", -1),
    ("backup_capacity_bp", 10001), ("backup_activation_threshold_bp", -1),
])
def test_capacity_out_of_range(node, field, value):
    assert (f"nodes[A].{field}", "out_of_range") in issues_of({"nodes": [node("A", **{field: value})], "edges": []})


@pytest.mark.parametrize("value", [5000.0, "5000", True, None])
def test_capacity_must_be_integer(node, value):
    assert ("nodes[A].initial_capacity_bp", "not_integer") in issues_of(
        {"nodes": [node("A", initial_capacity_bp=value)], "edges": []})


def test_initial_above_nominal(node):
    assert issues_of({"nodes": [node("A", nominal_capacity_bp=8000, initial_capacity_bp=8001)], "edges": []}) == {
        ("nodes[A].initial_capacity_bp", "initial_above_nominal")
    }


def test_failure_threshold_above_operating(node):
    assert issues_of({"nodes": [node("A", failure_threshold_bp=8001, operating_threshold_bp=8000)], "edges": []}) == {
        ("nodes[A].failure_threshold_bp", "threshold_order")
    }


@pytest.mark.parametrize("value", [-1, 1.5])
def test_service_weight_invalid(node, value):
    assert issues_of({"nodes": [node("A", service_weight=value)], "edges": []}) != set()


def test_unknown_kind(node):
    assert issues_of({"nodes": [node("A", kind="PLANT")], "edges": []}) == {("nodes[A].kind", "invalid_choice")}


@pytest.mark.parametrize("status", ["UNKNOWN", "verified", "", None])
def test_unknown_evidence_status(node, status):
    assert issues_of({"nodes": [node("A", evidence_status=status)], "edges": []}) == {
        ("nodes[A].evidence_status", "invalid_choice")
    }


def test_unknown_edge_evidence_status(node, edge):
    assert issues_of(two_nodes(node, edge, evidence_status="OBSERVED")) == {("edges[E1].evidence_status", "invalid_choice")}


@pytest.mark.parametrize("field,value", [("backup_enabled", "false"), ("repairable", 1)])
def test_booleans_must_be_booleans(node, field, value):
    assert issues_of({"nodes": [node("A", **{field: value})], "edges": []}) == {(f"nodes[A].{field}", "not_boolean")}


# --- backup declaration (data only; backup behaviour is a later milestone) ---

def test_backup_enabled_with_zero_endurance(node):
    data = node("A", backup_enabled=True, backup_capacity_bp=10000, backup_endurance_steps=0,
                backup_activation_threshold_bp=10000)
    assert issues_of({"nodes": [data], "edges": []}) == {("nodes[A].backup_endurance_steps", "backup_without_endurance")}


@pytest.mark.parametrize("field", ["backup_capacity_bp", "backup_endurance_steps", "backup_activation_threshold_bp"])
def test_backup_disabled_must_declare_zero(node, field):
    assert issues_of({"nodes": [node("A", **{field: 1})], "edges": []}) == {(f"nodes[A].{field}", "backup_disabled_nonzero")}


# --- edges ------------------------------------------------------------------

def test_negative_weight(node, edge):
    assert issues_of(two_nodes(node, edge, weight=-1)) == {("edges[E1].weight", "out_of_range")}


@pytest.mark.parametrize("value", [1.5, 1.0, "1", True])
def test_non_integer_weight(node, edge, value):
    assert issues_of(two_nodes(node, edge, weight=value)) == {("edges[E1].weight", "not_integer")}


def test_negative_delay(node, edge):
    assert issues_of(two_nodes(node, edge, delay=-1)) == {("edges[E1].propagation_delay_steps", "out_of_range")}


@pytest.mark.parametrize("value", [1.0, "2", False])
def test_non_integer_delay(node, edge, value):
    assert issues_of(two_nodes(node, edge, delay=value)) == {("edges[E1].propagation_delay_steps", "not_integer")}


@pytest.mark.parametrize("rule", ["DELAYED", "and", "MAX", ""])
def test_unsupported_rule_type(node, edge, rule):
    assert issues_of(two_nodes(node, edge, rule=rule)) == {("edges[E1].rule_type", "invalid_choice")}


@pytest.mark.parametrize("rule", ["THRESHOLD", "CAPACITY_RATIO"])
def test_required_capacity_missing(node, edge, rule):
    assert issues_of(two_nodes(node, edge, rule=rule)) == {("edges[E1].required_capacity_bp", "missing_field")}


@pytest.mark.parametrize("value", [0, 10001, -5])
def test_required_capacity_out_of_range(node, edge, value):
    assert issues_of(two_nodes(node, edge, rule="CAPACITY_RATIO", required=value)) == {
        ("edges[E1].required_capacity_bp", "out_of_range")
    }


@pytest.mark.parametrize("rule", ["AND", "OR", "WEIGHTED"])
def test_required_capacity_forbidden_on_other_rules(node, edge, rule):  # [CONFIRM-3]
    assert issues_of(two_nodes(node, edge, rule=rule, required=5000)) == {("edges[E1].required_capacity_bp", "forbidden_field")}


@pytest.mark.parametrize("group", ["", "  ", 3])
def test_invalid_input_group(node, edge, group):
    assert issues_of(two_nodes(node, edge, group=group)) == {("edges[E1].input_group", "invalid_string")}


# --- input groups -----------------------------------------------------------

def test_mixed_rule_types_in_group(node, edge):
    data = {"nodes": [node("A"), node("B"), node("T")],
            "edges": [edge("E1", "A", "T", rule="AND"), edge("E2", "B", "T", rule="OR")]}
    assert issues_of(data) == {("nodes[T].groups[G1]", "mixed_rule_types")}


@pytest.mark.parametrize("rule", ["THRESHOLD", "CAPACITY_RATIO"])
def test_single_edge_rule_group_with_two_edges(node, edge, rule):
    data = {"nodes": [node("A"), node("B"), node("T")],
            "edges": [edge("E1", "A", "T", rule=rule, required=5000), edge("E2", "B", "T", rule=rule, required=5000)]}
    assert issues_of(data) == {("nodes[T].groups[G1]", "group_size")}


def test_weighted_group_zero_total_weight(node, edge):
    data = {"nodes": [node("A"), node("B"), node("T")],
            "edges": [edge("E1", "A", "T", rule="WEIGHTED", weight=0), edge("E2", "B", "T", rule="WEIGHTED", weight=0)]}
    assert issues_of(data) == {("nodes[T].groups[G1]", "zero_weight_total")}


def test_weighted_group_with_some_zero_weights_is_valid(node, edge):
    validate_model({"nodes": [node("A"), node("B"), node("T")],
                    "edges": [edge("E1", "A", "T", rule="WEIGHTED", weight=0),
                              edge("E2", "B", "T", rule="WEIGHTED", weight=2)]})


def two_groups(node, edge, **target):
    return {"nodes": [node("A"), node("B"), node("T", **target)],
            "edges": [edge("E1", "A", "T", group="G1"), edge("E2", "B", "T", group="G2")]}


def test_several_groups_without_composition_rule(node, edge):
    assert issues_of(two_groups(node, edge)) == {("nodes[T].composition_rule", "missing_field")}


def test_composition_rule_with_one_group(node, edge):
    data = {"nodes": [node("A"), node("T", composition_rule="AND")], "edges": [edge("E1", "A", "T")]}
    assert issues_of(data) == {("nodes[T].composition_rule", "forbidden_field")}


def test_composition_rule_without_inbound_edges(node):
    assert issues_of({"nodes": [node("A", composition_rule="OR")], "edges": []}) == {
        ("nodes[A].composition_rule", "forbidden_field")
    }


def test_unknown_composition_rule(node, edge):
    assert ("nodes[T].composition_rule", "invalid_choice") in issues_of(two_groups(node, edge, composition_rule="MIN"))


@pytest.mark.parametrize("rule", ["AND", "OR"])
def test_valid_unweighted_composition(node, edge, rule):
    graph = validate_model(two_groups(node, edge, composition_rule=rule))
    assert graph.governing_rule("T") is RuleType(rule)
    assert [g.name for g in graph.groups["T"]] == ["G1", "G2"]


def test_weighted_composition_requires_group_weights(node, edge):
    assert issues_of(two_groups(node, edge, composition_rule="WEIGHTED")) == {("nodes[T].group_weights", "missing_field")}


def test_group_weights_forbidden_for_and(node, edge):
    data = two_groups(node, edge, composition_rule="AND", group_weights={"G1": 1, "G2": 1})
    assert issues_of(data) == {("nodes[T].group_weights", "forbidden_field")}


def test_group_weights_must_match_groups(node, edge):
    data = two_groups(node, edge, composition_rule="WEIGHTED", group_weights={"G1": 1, "G3": 1})
    assert issues_of(data) == {("nodes[T].group_weights", "group_weights_mismatch")}


def test_group_weights_zero_total(node, edge):
    data = two_groups(node, edge, composition_rule="WEIGHTED", group_weights={"G1": 0, "G2": 0})
    assert issues_of(data) == {("nodes[T].group_weights", "zero_weight_total")}


@pytest.mark.parametrize("weights,code", [({"G1": -1, "G2": 1}, "out_of_range"), ({"G1": 1.5, "G2": 1}, "not_integer")])
def test_group_weight_values(node, edge, weights, code):
    data = two_groups(node, edge, composition_rule="WEIGHTED", group_weights=weights)
    assert ("nodes[T].group_weights[G1]", code) in issues_of(data)


def test_threshold_composition_requires_threshold(node, edge):  # [CONFIRM-2] also requires group_weights
    data = two_groups(node, edge, composition_rule="THRESHOLD", group_weights={"G1": 1, "G2": 1})
    assert issues_of(data) == {("nodes[T].composition_threshold_bp", "missing_field")}


def test_capacity_ratio_composition_requires_required(node, edge):
    data = two_groups(node, edge, composition_rule="CAPACITY_RATIO", group_weights={"G1": 1, "G2": 1})
    assert issues_of(data) == {("nodes[T].composition_required_bp", "missing_field")}


def test_capacity_ratio_composition_required_must_be_positive(node, edge):
    data = two_groups(node, edge, composition_rule="CAPACITY_RATIO", group_weights={"G1": 1, "G2": 1},
                      composition_required_bp=0)
    assert ("nodes[T].composition_required_bp", "out_of_range") in issues_of(data)


def test_composition_threshold_forbidden_for_weighted(node, edge):
    data = two_groups(node, edge, composition_rule="WEIGHTED", group_weights={"G1": 1, "G2": 1},
                      composition_threshold_bp=5000)
    assert issues_of(data) == {("nodes[T].composition_threshold_bp", "forbidden_field")}


def test_conditional_fields_forbidden_on_single_group_node(node):
    data = {"nodes": [node("A", group_weights={"G1": 1}, composition_required_bp=5000)], "edges": []}
    assert issues_of(data) == {("nodes[A].group_weights", "forbidden_field"),
                               ("nodes[A].composition_required_bp", "forbidden_field")}


# --- cycles and error reporting ---------------------------------------------

def test_cycle_rejected(node, edge):
    data = {"nodes": [node("A"), node("B")], "edges": [edge("E1", "A", "B"), edge("E2", "B", "A")]}
    assert issues_of(data) == {("edges", "cycle")}


def test_cycle_through_delayed_edge_rejected(node, edge):
    data = {"nodes": [node("A"), node("B")], "edges": [edge("E1", "A", "B"), edge("E2", "B", "A", delay=3)]}
    assert issues_of(data) == {("edges", "cycle")}


def test_every_problem_is_reported_together(node, edge):
    data = {"nodes": [node("A", initial_capacity_bp=20000), node("A"), node("B", kind="X")],
            "edges": [edge("E1", "A", "B", weight=-2)]}
    assert issues_of(data) == {
        ("nodes[A]", "duplicate_id"),
        ("nodes[A].initial_capacity_bp", "out_of_range"),
        ("nodes[B].kind", "invalid_choice"),
        ("edges[E1].weight", "out_of_range"),
    }


def test_issue_messages_name_the_problem(node):
    with pytest.raises(ModelValidationError) as info:
        validate_model({"nodes": [node("A", nominal_capacity_bp=8000, initial_capacity_bp=9000)], "edges": []})
    (issue,) = info.value.issues
    assert issue.message == "must not exceed nominal_capacity_bp (8000), got 9000"
    assert "nodes[A].initial_capacity_bp" in str(info.value)
