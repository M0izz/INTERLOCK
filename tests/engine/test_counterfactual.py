"""M9 counterfactual analysis (SEMANTICS.md §15). Expected values are calculated by hand in the comments.

Golden flood baseline (§18.6): L = 0, 0, 30000, 30000 (L_total = 60000), F = 0, 0, 2, 2.
"""

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from engine import (
    AnalysisInputError,
    IncompatibleComparisonError,
    analyze_run,
    canonical_json,
    compare_runs,
    parse_scenario,
    run_counterfactuals,
    validate_model,
)
from factories import make_event, make_model, make_node, make_repair, make_scenario

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "flood_expected.json"


@pytest.fixture()
def flood():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return data["model"], data["scenario"]


def one(model, scenario, *mods, cf_id="CF"):
    (comparison,) = run_counterfactuals(model, scenario, [{"id": cf_id, "modifications": list(mods)}]).comparisons
    return comparison


SUB_REPAIR = {"id": "REP-SUB", "target_id": "SUB", "start_step": 1, "duration_steps": 2,
              "restoration_capacity_bp": 10000, "cost": 0}


def test_event_removal(flood):
    c = one(*flood, {"op": "remove_event", "event_id": "FLOOD-01"})
    assert (c.baseline_total_service_loss, c.counterfactual_total_service_loss) == (60000, 0)
    assert (c.avoided_service_loss, c.absolute_service_loss_difference, c.outcome) == (60000, 60000, "IMPROVED")
    assert [s.avoided_service_loss for s in c.steps] == [0, 0, 30000, 30000]
    assert [s.avoided_failed_services for s in c.steps] == [0, 0, 2, 2]
    assert (c.baseline_failed_service_steps, c.counterfactual_failed_service_steps, c.avoided_failed_service_steps) == (4, 0, 4)
    assert c.baseline_final_failed_service_ids == ("HOSP", "WATER") and c.counterfactual_final_failed_service_ids == ()


def test_event_severity_change(flood):
    # SUB keeps 5000: PUMP D = 5000 < 10000 -> backup covers steps 1-2; step 3 exhausted: PUMP = WATER = HOSP = 5000
    # (DEGRADED, not FAILED). L(3) = L(4) = 1 * 5000 + 2 * 5000 = 15000 -> 30000.
    c = one(*flood, {"op": "change_event", "event_id": "FLOOD-01", "changes": {"remaining_capacity_bp": 5000}})
    assert [s.counterfactual_service_loss for s in c.steps] == [0, 0, 15000, 15000]
    assert c.counterfactual_total_service_loss == 30000 and c.avoided_service_loss == 30000
    assert [s.counterfactual_failed_service_count for s in c.steps] == [0, 0, 0, 0]


def test_backup_endurance_change(flood):
    # Endurance 4 covers steps 1-4 -> L = 0. Endurance 3 covers 1-3, exhausted at 4 -> L(4) = 30000.
    report = run_counterfactuals(*flood, [
        {"id": "END-4", "modifications": [{"op": "change_backup_endurance", "node_id": "PUMP", "backup_endurance_steps": 4}]},
        {"id": "END-3", "modifications": [{"op": "change_backup_endurance", "node_id": "PUMP", "backup_endurance_steps": 3}]},
    ])
    assert [(c.counterfactual_id, c.counterfactual_total_service_loss) for c in report.comparisons] == [
        ("END-3", 30000), ("END-4", 0)]


def test_repair_addition_and_schedule_change(flood):
    # Repair SUB completing at 3 (start 1 + 2): PUMP backup carries steps 1-2, SUB back at 3 -> L = 0.
    added = one(*flood, {"op": "add_repair", "repair": dict(SUB_REPAIR)})
    assert added.counterfactual_total_service_loss == 0 and added.avoided_service_loss == 60000
    # Baseline now includes that repair (L = 0). Moving its start to 2 completes at 4:
    # step 3 PUMP exhausted -> L(3) = 30000; step 4 SUB restored, PUMP D = 10000 -> L(4) = 0.
    model, scenario = flood
    scenario = dict(scenario, repairs=[dict(SUB_REPAIR)])
    later = one(model, scenario, {"op": "change_repair", "repair_id": "REP-SUB", "changes": {"start_step": 2}})
    assert (later.baseline_total_service_loss, later.counterfactual_total_service_loss) == (0, 30000)
    assert (later.avoided_service_loss, later.absolute_service_loss_difference, later.outcome) == (-30000, 30000, "WORSENED")
    assert [s.avoided_service_loss for s in later.steps] == [0, 0, -30000, 0]
    assert (later.baseline_full_recovery_step, later.counterfactual_full_recovery_step) == (None, 4)
    longer = one(model, scenario, {"op": "change_repair", "repair_id": "REP-SUB", "changes": {"duration_steps": 3}})
    assert longer.counterfactual_total_service_loss == 30000  # also completes at 4
    removed = one(model, scenario, {"op": "remove_repair", "repair_id": "REP-SUB"})
    assert removed.counterfactual_total_service_loss == 60000


def test_event_addition():
    # Adding a TEMPORARY 0 bp effect on HOSP at step 1 (1 step) on top of the flood: L(1) = 2 * 10000 = 20000.
    event = {"id": "EXTRA", "event_type": "OUTAGE", "start_step": 1, "duration_steps": 1, "target_ids": ["HOSP"],
             "damage_effect": {"remaining_capacity_bp": 0}, "damage_mode": "TEMPORARY"}
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    c = one(data["model"], data["scenario"], {"op": "add_event", "event": event})
    assert [s.counterfactual_service_loss for s in c.steps] == [20000, 0, 30000, 30000]
    assert (c.avoided_service_loss, c.outcome) == (-20000, "WORSENED")


@pytest.mark.parametrize("mod", [
    {"op": "change_node", "node_id": "PUMP", "changes": {"backup_capacity_bp": 5000}},
    {"op": "change_backup_capacity", "node_id": "PUMP", "backup_capacity_bp": 5000},
    {"op": "add_edge", "edge": {}},
    {"op": "change_service_weight", "node_id": "HOSP", "service_weight": 0},
    {"op": "change_backup_endurance", "node_id": "PUMP", "backup_endurance_steps": 3, "backup_capacity_bp": 1},
])
def test_prohibited_model_changes_rejected(flood, mod):
    with pytest.raises(AnalysisInputError) as error:
        run_counterfactuals(*flood, [{"id": "CF", "modifications": [mod]}])
    assert error.value.issues[0].code in ("unknown_modification", "invalid_fields")


def test_event_duration_and_start_changes():
    # S (w=1) with a TEMPORARY 0 bp effect at steps 1-2, horizon 4: baseline L = 10000, 10000, 0, 0.
    model = make_model([make_node("S", kind="SERVICE", service_weight=1)])
    scenario = make_scenario(4, [make_event("T", ["S"], 1, 2, 0, "TEMPORARY")])
    shorter = one(model, scenario, {"op": "change_event", "event_id": "T", "changes": {"duration_steps": 1}})
    assert (shorter.counterfactual_total_service_loss, shorter.avoided_service_loss) == (10000, 10000)
    # Start at 3: same total, different steps (L = 0, 0, 10000, 10000).
    moved = one(model, scenario, {"op": "change_event", "event_id": "T", "changes": {"start_step": 3}})
    assert (moved.avoided_service_loss, moved.outcome) == (0, "UNCHANGED")
    assert [s.avoided_service_loss for s in moved.steps] == [10000, 10000, -10000, -10000]


def test_unchanged_counterfactual_is_identical(flood):
    report = run_counterfactuals(*flood, [
        {"id": "SAME", "modifications": []},
        {"id": "SAME-VALUE", "modifications": [
            {"op": "change_event", "event_id": "FLOOD-01", "changes": {"remaining_capacity_bp": 0}}]},
    ])
    same, same_value = report.comparisons
    # No declared interventions: identical run identity. A declared (no-op) change is an intervention and
    # enters the run_id (§17.3), but the simulated output is identical.
    assert same.counterfactual_run_id == same.baseline_run_id == report.baseline_run_id
    assert same_value.counterfactual_run_id != report.baseline_run_id
    for c in report.comparisons:
        assert c.counterfactual_result_hash == c.baseline_result_hash
        assert (c.avoided_service_loss, c.absolute_service_loss_difference, c.outcome) == (0, 0, "UNCHANGED")
        assert c.avoided_failed_service_steps == 0
        assert all(s.avoided_service_loss == 0 and s.avoided_failed_services == 0 for s in c.steps)


def test_multiple_counterfactuals_sorted_and_order_independent(flood):
    cfs = [{"id": "B-REMOVE", "modifications": [{"op": "remove_event", "event_id": "FLOOD-01"}]},
           {"id": "A-SAME", "modifications": []},
           {"id": "C-END", "modifications": [{"op": "change_backup_endurance", "node_id": "PUMP", "backup_endurance_steps": 3}]}]
    forward = run_counterfactuals(*flood, cfs)
    backward = run_counterfactuals(*flood, list(reversed(cfs)))
    assert [c.counterfactual_id for c in forward.comparisons] == ["A-SAME", "B-REMOVE", "C-END"]
    assert canonical_json(forward.to_canonical()) == canonical_json(backward.to_canonical())


def test_provenance_links(flood):
    model, scenario = flood
    c = one(model, scenario, {"op": "remove_event", "event_id": "FLOOD-01"}, cf_id="NO-FLOOD")
    graph = validate_model(model)
    baseline = analyze_run(graph, parse_scenario(scenario, graph))
    manual = analyze_run(graph, parse_scenario(dict(scenario, events=[]), graph),
                         [{"op": "remove_event", "event_id": "FLOOD-01"}])
    assert (c.baseline_run_id, c.baseline_result_hash) == (baseline.run_id, baseline.result_hash)
    assert (c.counterfactual_run_id, c.counterfactual_result_hash) == (manual.run_id, manual.result_hash)
    out = c.to_canonical()
    assert out["counterfactual_id"] == "NO-FLOOD"
    assert out["modifications"] == [{"op": "remove_event", "event_id": "FLOOD-01"}]


def test_baseline_inputs_never_mutated(flood):
    model, scenario = flood
    model_before, scenario_before = copy.deepcopy(model), copy.deepcopy(scenario)
    mods = [{"op": "change_event", "event_id": "FLOOD-01", "changes": {"remaining_capacity_bp": 5000}},
            {"op": "add_repair", "repair": dict(SUB_REPAIR)},
            {"op": "change_backup_endurance", "node_id": "PUMP", "backup_endurance_steps": 4}]
    mods_before = copy.deepcopy(mods)
    graph = validate_model(model)
    baseline = analyze_run(graph, parse_scenario(scenario, graph))
    baseline_before = canonical_json(baseline.result)
    report = run_counterfactuals(model, scenario, [{"id": "CF", "modifications": mods}])
    assert (model, scenario, mods) == (model_before, scenario_before, mods_before)
    assert canonical_json(baseline.result) == baseline_before
    assert report.baseline_run_id == baseline.run_id and report.baseline_total_service_loss == 60000


def test_incompatible_comparisons_rejected():
    def analyzed(weight=1, horizon=2, kind="SERVICE", initial=10000):
        graph = validate_model(make_model([make_node("S", kind=kind, service_weight=weight, initial_capacity_bp=initial)]))
        return analyze_run(graph, parse_scenario(make_scenario(horizon), graph))

    base = analyzed()
    for other, code, path in [(analyzed(horizon=3), "horizon_mismatch", "scenario.horizon_steps"),
                              (analyzed(weight=2), "service_definition_mismatch", "model.nodes[S].service_weight"),
                              (analyzed(kind="FACILITY"), "service_definition_mismatch", "model.nodes[S].kind"),
                              (analyzed(initial=9000), "model_mismatch", "model.nodes[S].initial_capacity_bp")]:
        with pytest.raises(IncompatibleComparisonError) as error:
            compare_runs(base, other, "X")
        assert [(i.path, i.code) for i in error.value.issues] == [(path, code)]
    assert compare_runs(base, analyzed(), "OK").avoided_service_loss == 0


@pytest.mark.parametrize("mods, path, code", [
    ([{"op": "change_horizon", "horizon_steps": 5}], "counterfactuals[CF].modifications[0]", "unknown_modification"),
    ([{"op": "remove_event", "event_id": "NOPE"}], "counterfactuals[CF].modifications[0].event_id", "unknown_reference"),
    ([{"op": "change_event", "event_id": "FLOOD-01", "changes": {"event_type": "X"}}],
     "counterfactuals[CF].modifications[0].changes", "invalid_changes"),
    ([{"op": "change_event", "event_id": "FLOOD-01", "changes": {}}], "counterfactuals[CF].modifications[0].changes", "invalid_changes"),
    ([{"op": "remove_event", "event_id": "FLOOD-01", "extra": 1}], "counterfactuals[CF].modifications[0]", "invalid_fields"),
    ([{"op": "change_backup_endurance", "node_id": "SUB", "backup_endurance_steps": 3}],
     "counterfactuals[CF].modifications[0].node_id", "backup_not_enabled"),
    ([{"op": "change_event", "event_id": "FLOOD-01", "changes": {"duration_steps": 0}}],
     "counterfactuals[CF].scenario.events[FLOOD-01].duration_steps", "out_of_range"),
    ([{"op": "add_repair", "repair": dict(SUB_REPAIR, restoration_capacity_bp=10001)}],
     "counterfactuals[CF].scenario.repairs[REP-SUB].restoration_capacity_bp", "out_of_range"),
    ([{"op": "remove_event", "event_id": "FLOOD-01"}, {"op": "remove_event", "event_id": "FLOOD-01"}],
     "counterfactuals[CF].modifications[1].event_id", "unknown_reference"),
])
def test_invalid_modifications_rejected(flood, mods, path, code):
    with pytest.raises(AnalysisInputError) as error:
        run_counterfactuals(*flood, [{"id": "CF", "modifications": mods}])
    assert (path, code) in [(i.path, i.code) for i in error.value.issues]


@pytest.mark.parametrize("cfs, code", [
    ([], "invalid_counterfactuals"),
    ([{"id": "A", "modifications": []}, {"id": "A", "modifications": []}], "duplicate_id"),
    ([{"id": "", "modifications": []}], "invalid_id"),
    ([{"id": "A"}], "invalid_fields"),
])
def test_invalid_counterfactual_definitions(flood, cfs, code):
    with pytest.raises(AnalysisInputError) as error:
        run_counterfactuals(*flood, cfs)
    assert error.value.issues[0].code == code


SCRIPT = r"""
import json, sys
sys.path.insert(0, "tests/engine")
from engine import canonical_json, keystone_analysis, parse_scenario, run_counterfactuals, validate_model
data = json.load(open("tests/fixtures/flood_expected.json", encoding="utf-8"))
graph = validate_model(data["model"])
ks = keystone_analysis(graph, parse_scenario(data["scenario"], graph))
cf = run_counterfactuals(data["model"], data["scenario"], [
    {"id": "R", "modifications": [{"op": "remove_event", "event_id": "FLOOD-01"}]},
    {"id": "E", "modifications": [{"op": "change_backup_endurance", "node_id": "PUMP", "backup_endurance_steps": 3}]}])
sys.stdout.write(canonical_json({"k": ks.to_canonical(), "c": cf.to_canonical()}))
"""


def test_byte_identical_across_processes():
    outputs = {subprocess.run([sys.executable, "-c", SCRIPT], cwd=REPO_ROOT, capture_output=True, text=True,
                              timeout=60, check=True).stdout for _ in range(2)}
    assert len(outputs) == 1 and next(iter(outputs))
