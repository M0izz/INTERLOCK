"""M8 keystone discovery (SEMANTICS.md §16). Expected scores are calculated by hand in the comments.

Outage of node i: TEMPORARY 0 bp effect on i for steps 1..T (C_i(t) = 0), step 0 unchanged.
"""

import json
from pathlib import Path

import pytest

from engine import (
    AnalysisInputError,
    canonical_json,
    canonical_scenario,
    keystone_analysis,
    outage_scenario,
    parse_scenario,
    simulate,
    validate_model,
)
from factories import make_edge, make_event, make_model, make_node, make_repair, make_scenario

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "flood_expected.json"


def setup(nodes, edges=(), horizon=2, events=(), repairs=()):
    graph = validate_model(make_model(nodes, edges))
    return graph, parse_scenario(make_scenario(horizon, events, repairs), graph)


def ranking(report):
    return [(e.rank, e.node_id, e.impact_score) for e in report.entries]


def two_services():
    # S1 (w=2) needs K (AND); S2 (w=3) needs A or B (OR). Horizon 2, no events: baseline L = 0.
    nodes = [make_node("K"), make_node("A"), make_node("B"),
             make_node("S1", kind="SERVICE", service_weight=2), make_node("S2", kind="SERVICE", service_weight=3)]
    edges = [make_edge("E1", "K", "S1"), make_edge("E2", "A", "S2", rule="OR"), make_edge("E3", "B", "S2", rule="OR")]
    return setup(nodes, edges)


def test_golden_flood_ranking():
    # Baseline L_total = 60000 (§18.6). Outages, T = 4:
    #  PUMP: PUMP = 0 at 1-4 (backup cannot mask own damage) -> WATER = HOSP = 0: 4 * 30000 = 120000, K = 60000
    #  WATER: WATER = 0, HOSP = 0 (ratio 10000): 120000, K = 60000
    #  HOSP: L = 20000, 20000, 30000, 30000 = 100000, K = 40000
    #  GRID, SUB: SUB already 0 from step 1, nothing changes: K = 0
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    graph = validate_model(data["model"])
    report = keystone_analysis(graph, parse_scenario(data["scenario"], graph))
    assert report.baseline_total_service_loss == 60000
    assert ranking(report) == [(1, "PUMP", 60000), (2, "WATER", 60000), (3, "HOSP", 40000), (4, "GRID", 0), (5, "SUB", 0)]
    assert [e.comparison_total_service_loss for e in report.entries] == [120000, 120000, 100000, 60000, 60000]
    assert [e.impact_class for e in report.entries] == ["POSITIVE", "POSITIVE", "POSITIVE", "ZERO", "ZERO"]


def test_critical_redundant_and_tie_breaking():
    # K out: S1 = 0 -> 2 * 10000 * 2 = 40000. S1 out: 40000 (tie with K; "K" < "S1").
    # S2 out: 3 * 10000 * 2 = 60000. A or B out: the other OR input keeps S2 at 10000 -> 0.
    report = keystone_analysis(*two_services())
    assert ranking(report) == [(1, "S2", 60000), (2, "K", 40000), (3, "S1", 40000), (4, "A", 0), (5, "B", 0)]
    assert len({e.node_id for e in report.entries}) == len(report.entries) == 5
    assert all(e.baseline_total_service_loss == 0 for e in report.entries)


def test_outage_cannot_be_undone_by_scenario_repairs():
    # X damaged to 0 at step 1, repaired at step 2 (start 1, duration 1). Baseline S: 0, 10000, 10000 -> L = 10000.
    # Outage of X: S = 0 at steps 1-3 -> 30000, K = 20000.
    graph, scenario = setup([make_node("X"), make_node("S", kind="SERVICE", service_weight=1)], [make_edge("E1", "X", "S")],
                            horizon=3, events=[make_event("F", ["X"], 1, 1, 0)], repairs=[make_repair("R", "X", 1, 1, 10000)])
    report = keystone_analysis(graph, scenario, ["X"])
    assert report.baseline_total_service_loss == 10000
    assert ranking(report) == [(1, "X", 20000)]


def test_backup_and_delay_in_outage_propagation():
    # G -> X (backup 10000, endurance 1, threshold 10000) -> S (w=1); G -> D -> T (w=1) with a 1-step delay on G->D.
    # Outage G: X backup covers step 1 then exhausts -> S = 0 at 2, 3 (20000).
    #           D reads C_G(t-1): full at 1, 0 at 2, 3 -> T = 0 at 2, 3 (20000). K_G = 40000.
    # Outage X: own damage is not masked: S = 0 at 1-3 -> 30000. Outage D: T = 0 at 1-3 -> 30000.
    nodes = [make_node("G", kind="SOURCE"), make_node("D"),
             make_node("X", backup_enabled=True, backup_capacity_bp=10000, backup_endurance_steps=1,
                       backup_activation_threshold_bp=10000),
             make_node("S", kind="SERVICE", service_weight=1), make_node("T", kind="SERVICE", service_weight=1)]
    edges = [make_edge("E1", "G", "X"), make_edge("E2", "X", "S"), make_edge("E3", "G", "D", delay=1), make_edge("E4", "D", "T")]
    report = keystone_analysis(*setup(nodes, edges, horizon=3))
    assert ranking(report) == [(1, "G", 40000), (2, "D", 30000), (3, "S", 30000), (4, "T", 30000), (5, "X", 30000)]


def test_outage_definition_and_step_zero_unchanged():
    graph, scenario = setup([make_node("A"), make_node("S", kind="SERVICE", service_weight=1)], [make_edge("E1", "A", "S")], horizon=3)
    changed = outage_scenario(scenario, "A")
    (event,) = changed.events
    assert (event.id, event.event_type, event.start_step, event.duration_steps, event.target_ids,
            event.remaining_capacity_bp, event.damage_mode.value) == (
        "KEYSTONE-OUTAGE-A", "KEYSTONE_OUTAGE", 1, 3, ("A",), 0, "TEMPORARY")
    result = simulate(graph, changed)
    assert [s.node("A").capacity_bp for s in result.steps] == [10000, 0, 0, 0]
    assert [s.node("S").capacity_bp for s in result.steps] == [10000, 0, 0, 0]
    assert scenario.events == ()  # baseline scenario untouched


def backup_negative_case(horizon=2):
    # U -> X (backup 10000 bp, endurance 3, threshold 9000) -> S (SERVICE, w=1). U damaged to 9200 at step 1.
    nodes = [make_node("U"), make_node("X", backup_enabled=True, backup_capacity_bp=10000, backup_endurance_steps=3,
                                       backup_activation_threshold_bp=9000),
             make_node("S", kind="SERVICE", service_weight=1)]
    return setup(nodes, [make_edge("E1", "U", "X"), make_edge("E2", "X", "S")], horizon=horizon,
                 events=[make_event("F", ["U"], 1, 1, 9200)])


def test_backup_triggered_outage_gives_negative_score():
    # Baseline: D_X = 9200 >= 9000 -> backup STANDBY, C_X = 9200, C_S = 9200 -> L = 800 per step = 1600.
    # Outage U: D_X = 0 < 9000, E = 3 -> backup ACTIVE, supplied max(0, 10000) = 10000 -> S = 10000, L = 0.
    #   K_U = 0 - 1600 = -1600 (NEGATIVE, valid, not clamped).
    # Outage X: S = 0 for 2 steps = 20000, K = 18400. Outage S: 20000, K = 18400 ("S" < "X").
    report = keystone_analysis(*backup_negative_case())
    assert report.baseline_total_service_loss == 1600
    assert ranking(report) == [(1, "S", 18400), (2, "X", 18400), (3, "U", -1600)]
    assert [e.impact_class for e in report.entries] == ["POSITIVE", "POSITIVE", "NEGATIVE"]
    assert report.entries[2].comparison_total_service_loss == 0


def test_negative_score_reverses_when_backup_runs_out():
    # Horizon 5, endurance 3: outage of U is covered at steps 1-3 then exhausted at 4-5 -> L_U = 20000.
    # Baseline 5 * 800 = 4000 -> K_U = 16000 (positive).
    report = keystone_analysis(*backup_negative_case(horizon=5), ["U"])
    assert ranking(report) == [(1, "U", 16000)]


def test_impact_class_matches_sign():
    for graph, scenario in [two_services(), backup_negative_case()]:
        for e in keystone_analysis(graph, scenario).entries:
            assert e.impact_class == ("POSITIVE" if e.impact_score > 0 else "NEGATIVE" if e.impact_score < 0 else "ZERO")


def test_baseline_scenario_and_results_unchanged():
    graph, scenario = setup([make_node("A"), make_node("S", kind="SERVICE", service_weight=1)], [make_edge("E1", "A", "S")],
                            horizon=3, events=[make_event("F", ["A"], 2, 1, 0)])
    scenario_before = canonical_json(canonical_scenario(scenario))
    result_before = canonical_json(simulate(graph, scenario))
    report = keystone_analysis(graph, scenario)
    assert canonical_json(canonical_scenario(scenario)) == scenario_before
    assert canonical_json(simulate(graph, scenario)) == result_before
    assert report.baseline_total_service_loss == 20000  # S = 0 at steps 2-3


def test_candidate_validation():
    graph, scenario = two_services()
    assert [e.node_id for e in keystone_analysis(graph, scenario, ["S2", "A"]).entries] == ["S2", "A"]
    for bad, code in [(["NOPE"], "unknown_reference"), (["A", "A"], "duplicate_id"), ([], "invalid_candidates"),
                      ("A", "invalid_candidates")]:
        with pytest.raises(AnalysisInputError) as error:
            keystone_analysis(graph, scenario, bad)
        assert error.value.issues[0].code == code


def test_reserved_outage_event_id_rejected():
    graph, scenario = setup([make_node("A")], events=[make_event("KEYSTONE-OUTAGE-A", ["A"], 1, 1, 5000)])
    with pytest.raises(AnalysisInputError) as error:
        keystone_analysis(graph, scenario)
    assert error.value.issues[0].code == "reserved_id"


def test_report_is_deterministic_and_scoped():
    first = canonical_json(keystone_analysis(*two_services()).to_canonical())
    second = canonical_json(keystone_analysis(*two_services()).to_canonical())
    assert first == second
    report = json.loads(first)
    assert "scenario-specific" in report["scope_note"].lower() and "not a universal" in report["scope_note"]
    assert report["outage_definition"]["duration_steps"] == 2
    assert all(e["comparison_run_id"].startswith("RUN-") for e in report["entries"])
