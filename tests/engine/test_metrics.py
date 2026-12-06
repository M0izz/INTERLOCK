"""M7 service-loss metrics (SEMANTICS.md §13). Every expected value is calculated by hand in the comments."""

import pytest

from engine import (
    AnalysisInputError,
    analyze_run,
    canonical_json,
    compute_service_metrics,
    parse_scenario,
    simulate,
    validate_model,
)
from factories import make_edge, make_event, make_model, make_node, make_scenario


def metrics(nodes, edges=(), horizon=4, events=()):
    graph = validate_model(make_model(nodes, edges))
    return compute_service_metrics(graph, simulate(graph, parse_scenario(make_scenario(horizon, events), graph)))


def losses(m):
    return [s.service_loss for s in m.steps]


def failed(m):
    return [s.failed_service_count for s in m.steps]


def test_full_capacity_has_zero_loss():
    m = metrics([make_node("S", kind="SERVICE", service_weight=5)], horizon=3)
    assert losses(m) == [0, 0, 0] and m.total_service_loss == 0 and failed(m) == [0, 0, 0]
    assert m.services[0].first_recovery_step is None and m.full_recovery_step is None
    assert [s.step for s in m.steps] == [1, 2, 3]  # t = 0 is not a metric step


def test_partial_degradation():
    # C_S = 10000, 6000, 6000 at t = 1..3; L = 3 * (10000 - 6000) = 12000 from t = 2.
    m = metrics([make_node("S", kind="SERVICE", service_weight=3)], horizon=3, events=[make_event("E", ["S"], 2, 1, 6000)])
    assert losses(m) == [0, 12000, 12000]
    assert [s.cumulative_service_loss for s in m.steps] == [0, 12000, 24000]
    assert m.total_service_loss == 24000
    assert failed(m) == [0, 0, 0]  # 6000 >= failure threshold 1000: DEGRADED, not FAILED


def test_complete_failure():
    # L = 2 * 10000 = 20000 per step; F = 1.
    m = metrics([make_node("S", kind="FACILITY", service_weight=2)], horizon=2, events=[make_event("E", ["S"], 1, 1, 0)])
    assert losses(m) == [20000, 20000] and m.total_service_loss == 40000
    assert failed(m) == [1, 1] and m.steps[0].failed_service_ids == ("S",)


def test_failure_threshold_boundary():
    # C = 1000 = failure threshold -> DEGRADED (C < F is FAILED); C = 999 -> FAILED, L = 10000 - 999 = 9001.
    at = metrics([make_node("S", kind="SERVICE", service_weight=1)], horizon=1, events=[make_event("E", ["S"], 1, 1, 1000)])
    below = metrics([make_node("S", kind="SERVICE", service_weight=1)], horizon=1, events=[make_event("E", ["S"], 1, 1, 999)])
    assert (losses(at), failed(at)) == ([9000], [0])
    assert (losses(below), failed(below)) == ([9001], [1])


def test_recovery_after_temporary_outage():
    # Temporary 0 bp effect on steps 2-3: L = 0, 10000, 10000, 0, 0; recovered (OPERATIONAL again) at 4.
    m = metrics([make_node("S", kind="SERVICE", service_weight=1)], horizon=5,
                events=[make_event("E", ["S"], 2, 2, 0, "TEMPORARY")])
    assert losses(m) == [0, 10000, 10000, 0, 0] and m.total_service_loss == 20000
    assert failed(m) == [0, 1, 1, 0, 0]
    assert m.services[0].first_recovery_step == 4 and m.full_recovery_step == 4


def test_degraded_counts_as_not_recovered():
    # 8000 is the operating threshold: 7999 is DEGRADED (non-OPERATIONAL) though not FAILED.
    m = metrics([make_node("S", kind="SERVICE", service_weight=1)], horizon=3,
                events=[make_event("E", ["S"], 1, 1, 7999, "TEMPORARY")])
    assert failed(m) == [0, 0, 0] and m.services[0].first_recovery_step == 2 and m.full_recovery_step == 2


def test_multiple_services_recover_at_different_steps():
    # W (w=1) out at step 1; H (w=2) out at steps 1-3.
    # L(1) = 10000 + 20000, L(2) = L(3) = 20000, L(4) = 0 -> 70000. F = 2, 1, 1, 0.
    m = metrics([make_node("W", kind="SERVICE", service_weight=1), make_node("H", kind="FACILITY", service_weight=2)],
                horizon=4, events=[make_event("EW", ["W"], 1, 1, 0, "TEMPORARY"), make_event("EH", ["H"], 1, 3, 0, "TEMPORARY")])
    assert losses(m) == [30000, 20000, 20000, 0] and m.total_service_loss == 70000
    assert failed(m) == [2, 1, 1, 0]
    assert [(s.node_id, s.first_recovery_step) for s in m.services] == [("H", 4), ("W", 2)]
    assert m.full_recovery_step == 4


def test_assets_excluded_and_services_not_double_counted():
    # A (ASSET, w=7) -> W (SERVICE, w=1) -> H (FACILITY, w=2); A damaged to 4000 so W = H = 4000.
    # L = 1 * 6000 + 2 * 6000 = 18000 per step. Counting A would add 7 * 6000 = 42000 (§19.7).
    nodes = [make_node("A", service_weight=7), make_node("W", kind="SERVICE", service_weight=1),
             make_node("H", kind="FACILITY", service_weight=2)]
    m = metrics(nodes, [make_edge("E1", "A", "W"), make_edge("E2", "W", "H")], horizon=2,
                events=[make_event("E", ["A"], 1, 1, 4000)])
    assert m.service_node_ids == ("H", "W")
    assert losses(m) == [18000, 18000] and m.total_service_loss == 36000


def test_source_weight_ignored():
    m = metrics([make_node("G", kind="SOURCE", service_weight=9)], horizon=2, events=[make_event("E", ["G"], 1, 1, 0)])
    assert m.service_node_ids == () and losses(m) == [0, 0]


def test_zero_weight_service_counts_in_failures_not_loss():
    m = metrics([make_node("S", kind="SERVICE", service_weight=0)], horizon=3,
                events=[make_event("E", ["S"], 1, 2, 0, "TEMPORARY")])
    assert losses(m) == [0, 0, 0] and m.total_service_loss == 0
    assert failed(m) == [1, 1, 0] and m.services[0].first_recovery_step == 3 and m.full_recovery_step == 3


def test_no_designated_services():
    m = metrics([make_node("A", service_weight=5), make_node("B", service_weight=5)], [make_edge("E1", "A", "B")],
                horizon=2, events=[make_event("E", ["A"], 1, 1, 0)])
    assert m.service_node_ids == () and losses(m) == [0, 0] and failed(m) == [0, 0]
    assert m.services == () and m.full_recovery_step is None


def test_step_zero_is_not_counted():
    # Declared C(0) = 5000 (consistent: no inbound edges). L(t) = 5000 for t = 1, 2 -> 10000, not 15000.
    m = metrics([make_node("S", kind="SERVICE", service_weight=1, initial_capacity_bp=5000)], horizon=2)
    assert losses(m) == [5000, 5000] and m.total_service_loss == 10000
    assert m.services[0].first_recovery_step is None  # never OPERATIONAL after being down


def test_integer_only():
    m = metrics([make_node("S", kind="SERVICE", service_weight=3)], horizon=2, events=[make_event("E", ["S"], 1, 1, 3333)])
    for value in [m.total_service_loss] + [v for s in m.steps for v in (s.service_loss, s.cumulative_service_loss)]:
        assert type(value) is int
    assert losses(m) == [20001, 20001]  # 3 * 6667
    canonical_json(m.to_canonical())  # no floats


def test_metrics_do_not_change_the_result():
    graph = validate_model(make_model([make_node("S", kind="SERVICE", service_weight=1)]))
    result = simulate(graph, parse_scenario(make_scenario(2, [make_event("E", ["S"], 1, 1, 0)]), graph))
    before = canonical_json(result)
    compute_service_metrics(graph, result)
    assert canonical_json(result) == before


def test_result_from_another_model_is_rejected():
    graph = validate_model(make_model([make_node("S", kind="SERVICE", service_weight=1)]))
    other = validate_model(make_model([make_node("T", kind="SERVICE", service_weight=1)]))
    result = simulate(other, parse_scenario(make_scenario(1), other))
    with pytest.raises(AnalysisInputError) as error:
        compute_service_metrics(graph, result)
    assert error.value.issues[0].code == "model_mismatch"


def test_analyzed_run_identity_is_stable_and_input_sensitive():
    graph = validate_model(make_model([make_node("S", kind="SERVICE", service_weight=1)]))
    a = analyze_run(graph, parse_scenario(make_scenario(2), graph))
    b = analyze_run(graph, parse_scenario(make_scenario(2), graph))
    c = analyze_run(graph, parse_scenario(make_scenario(3), graph))
    assert a.run_id == b.run_id and a.result_hash == b.result_hash and a.run_id.startswith("RUN-")
    assert c.run_id != a.run_id and c.result_hash != a.result_hash
    assert canonical_json(a.to_canonical()) == canonical_json(b.to_canonical())


def test_same_node_ids_but_different_model_is_rejected():
    # Identical node IDs, one threshold differs: a result is tied to the exact model, not to matching IDs.
    graph = validate_model(make_model([make_node("S", kind="SERVICE", service_weight=1)]))
    other = validate_model(make_model([make_node("S", kind="SERVICE", service_weight=1, failure_threshold_bp=2000)]))
    result = simulate(other, parse_scenario(make_scenario(1), other))
    with pytest.raises(AnalysisInputError) as error:
        compute_service_metrics(graph, result)
    assert (error.value.issues[0].path, error.value.issues[0].code) == ("result.model_id", "model_mismatch")
    assert compute_service_metrics(other, result).total_service_loss == 0


def test_run_identity_covers_documented_inputs():
    from engine import model_id, result_hash, run_id

    graph = validate_model(make_model([make_node("S", kind="SERVICE", service_weight=1)]))
    heavier = validate_model(make_model([make_node("S", kind="SERVICE", service_weight=2)]))
    scenario = parse_scenario(make_scenario(2), graph)
    base = run_id(graph, scenario)
    assert run_id(heavier, scenario) != base  # model
    assert run_id(graph, parse_scenario(make_scenario(2, [make_event("E", ["S"], 1, 1, 0)]), graph)) != base  # scenario
    assert run_id(graph, parse_scenario(make_scenario(3), graph)) != base  # configuration (horizon)
    assert run_id(graph, scenario, [{"op": "remove_event", "event_id": "X"}]) != base  # interventions
    assert run_id(graph, scenario) == base and run_id(graph, scenario, []) == base
    result = simulate(graph, scenario)
    assert result.model_id == model_id(graph) != model_id(heavier)
    assert result_hash(result) == result_hash(simulate(graph, scenario))
    assert canonical_json(result).count('"model_id"') == 1
