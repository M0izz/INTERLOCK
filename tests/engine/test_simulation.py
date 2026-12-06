"""Simulation behaviour against hand-calculated values (SEMANTICS.md §4.3, §5.7, §7–§12)."""

import itertools
import re

import pytest

from engine import (
    BackupState,
    OperatingState,
    ScenarioValidationError,
    TransitionType,
    UnexplainedTransitionError,
    canonical_json,
    run_simulation,
)
from engine.provenance import CausalRecord

from factories import make_edge, make_event, make_node, make_repair


def run(nodes, edges=(), horizon=4, events=(), repairs=()):
    return run_simulation(
        {"nodes": list(nodes), "edges": list(edges)},
        {"horizon_steps": horizon, "events": list(events), "repairs": list(repairs)},
    )


def series(result, node_id, attr):
    return [getattr(snapshot.node(node_id), attr) for snapshot in result.steps]


def records(result, node_id=None, step=None):
    return [r for r in result.records if (node_id is None or r.node_id == node_id) and (step is None or r.step == step)]


def types(result, node_id, step):
    return [r.transition_type.value for r in records(result, node_id, step)]


# --- M4: capacity, propagation, operating states -----------------------------

def test_step_zero_is_declared():
    result = run([make_node("A", nominal_capacity_bp=10000, initial_capacity_bp=7000)], horizon=1)
    zero = result.steps[0].node("A")
    assert (zero.capacity_bp, zero.damage_level_bp, zero.base_capacity_bp, zero.dependency_bp) == (7000, 7000, 7000, 10000)
    assert zero.operating_state is OperatingState.DEGRADED
    assert result.steps[0].records == ()
    assert result.steps[1].node("A").capacity_bp == 7000  # no event: stays at initial


def test_capacity_is_base_times_dependency_floored():
    nodes = [make_node("A"), make_node("T")]
    events = [make_event("EA", ["A"], 1, 1, 7500, "TEMPORARY"), make_event("ET", ["T"], 1, 1, 5000, "TEMPORARY")]
    result = run(nodes, [make_edge("E1", "A", "T")], horizon=2, events=events)
    t1 = result.steps[1].node("T")
    assert (t1.dependency_bp, t1.base_capacity_bp, t1.capacity_bp) == (7500, 5000, 3750)  # 5000*7500//10000
    assert series(result, "T", "capacity_bp") == [10000, 3750, 10000]


def test_capacity_flooring():
    nodes = [make_node("A"), make_node("T")]
    events = [make_event("EA", ["A"], 1, 1, 6667, "TEMPORARY"), make_event("ET", ["T"], 1, 1, 3333, "TEMPORARY")]
    result = run(nodes, [make_edge("E1", "A", "T")], horizon=1, events=events)
    assert result.steps[1].node("T").capacity_bp == 2222  # 3333*6667 = 22221111 -> 2222


@pytest.mark.parametrize("failure,operating,levels,expected", [
    (2000, 8000, [1999, 2000, 7999, 8000], ["FAILED", "DEGRADED", "DEGRADED", "OPERATIONAL"]),
    (5000, 5000, [4999, 5000, 0, 10000], ["FAILED", "OPERATIONAL", "FAILED", "OPERATIONAL"]),
    (0, 10000, [0, 1, 9999, 10000], ["DEGRADED", "DEGRADED", "DEGRADED", "OPERATIONAL"]),
])
def test_threshold_boundaries(failure, operating, levels, expected):
    node = make_node("A", failure_threshold_bp=failure, operating_threshold_bp=operating)
    events = [make_event(f"EV{i}", ["A"], i + 1, 1, level, "TEMPORARY") for i, level in enumerate(levels) if level < 10000]
    result = run([node], horizon=4, events=events)
    assert series(result, "A", "capacity_bp")[1:] == levels
    assert [s.value for s in series(result, "A", "operating_state")[1:]] == expected


def test_state_change_records_for_threshold_steps():
    node = make_node("A", failure_threshold_bp=2000, operating_threshold_bp=8000)
    events = [make_event("EV1", ["A"], 1, 1, 1999, "TEMPORARY"), make_event("EV2", ["A"], 2, 1, 2000, "TEMPORARY")]
    result = run([node], horizon=2, events=events)
    assert types(result, "A", 2) == ["EVENT_DAMAGE", "EVENT_EFFECT_REMOVED", "CAPACITY_STATE_CHANGE"]
    change = records(result, "A", 2)[2]
    assert (change.previous_capacity_bp, change.new_capacity_bp) == (1999, 2000)
    assert (change.previous_state, change.new_state) == (OperatingState.FAILED, OperatingState.DEGRADED)
    assert change.parent_record_ids == ("R-2-A-1", "R-2-A-2")


def test_zero_delay_chain_propagates_in_one_step():
    ids = ["A", "B", "C", "D", "E"]
    edges = [make_edge(f"E{i}", ids[i], ids[i + 1]) for i in range(4)]
    result = run([make_node(i) for i in ids], edges, horizon=2, events=[make_event("F", ["A"], 1, 1, 0)])
    for node_id in ids:
        assert series(result, node_id, "capacity_bp") == [10000, 0, 0]
    assert [r.record_id for r in records(result, step=1) if r.node_id == "E"] == ["R-1-E-1", "R-1-E-2"]
    assert records(result, "E", 1)[0].parent_record_ids == ("R-1-D-2",)
    assert records(result, step=2) == []


@pytest.mark.parametrize("delay,expected", [
    (1, [10000, 10000, 0, 0, 0]),
    (2, [10000, 10000, 10000, 0, 0]),
    (4, [10000, 10000, 10000, 10000, 10000]),  # reaches only at step 5, beyond horizon 4
])
def test_delayed_edge_propagates_after_delay(delay, expected):
    result = run([make_node("A"), make_node("B")], [make_edge("E1", "A", "B", delay=delay)],
                 horizon=4, events=[make_event("F", ["A"], 1, 1, 0)])
    assert series(result, "B", "capacity_bp") == expected


def test_delayed_dependency_record_points_to_historical_cause():
    result = run([make_node("A"), make_node("B")], [make_edge("E1", "A", "B", delay=2)],
                 horizon=3, events=[make_event("F", ["A"], 1, 1, 0)])
    (change, capacity) = records(result, "B", 3)
    assert change.transition_type is TransitionType.DEPENDENCY_CHANGE
    assert change.parent_record_ids == ("R-1-A-2",)
    assert change.dependency_edge_ids == ("E1",)
    assert capacity.parent_record_ids == ("R-3-B-1",)


def test_delayed_dependency_reads_history_not_current():
    # A dips to 4000 at step 2 only; B (delay 1) sees it at step 3 only.
    result = run([make_node("A"), make_node("B")], [make_edge("E1", "A", "B", delay=1)],
                 horizon=4, events=[make_event("T", ["A"], 2, 1, 4000, "TEMPORARY")])
    assert series(result, "A", "capacity_bp") == [10000, 10000, 4000, 10000, 10000]
    assert series(result, "B", "dependency_bp") == [10000, 10000, 10000, 4000, 10000]
    assert records(result, "B", 4)[0].parent_record_ids == ("R-3-A-2",)  # A's recovery at step 3


def test_d0_from_declared_capacities():  # [CONFIRM-5]
    nodes = [make_node("A", initial_capacity_bp=6000), make_node("B")]
    result = run(nodes, [make_edge("E1", "A", "B", rule="THRESHOLD", required=5000)], horizon=2,
                 events=[make_event("T", ["A"], 2, 1, 4999, "TEMPORARY")])
    assert series(result, "B", "dependency_bp") == [10000, 10000, 0]  # D(0) from C_A(0) = 6000 >= 5000
    assert types(result, "B", 1) == []
    assert records(result, "B", 2)[0].previous_dependency_bp == 10000


def test_inconsistent_declared_initial_state_is_rejected_not_explained():
    # C_B(0) is declared 10000 but D_B(0) = 6000: step 1 would change C_B with no causal record.
    # SEMANTICS.md §19.4 permits rejecting unexplained transitions; the engine does not invent a cause.
    nodes = [make_node("A", initial_capacity_bp=6000), make_node("B")]
    with pytest.raises(UnexplainedTransitionError, match="capacity of B changed at step 1"):
        run(nodes, [make_edge("E1", "A", "B")], horizon=1)


def test_inconsistent_initial_state_error_is_actionable():
    nodes = [make_node("A", initial_capacity_bp=6000), make_node("B")]
    with pytest.raises(UnexplainedTransitionError, match="initial_capacity_bp values are consistent"):
        run(nodes, [make_edge("E1", "A", "B")], horizon=1)


def test_consistent_declared_initial_state_is_accepted():
    # C_B(0) = floor(B_B(0) * D_B(0) / 10000) = floor(6000 * 6000 / 10000) = 3600.
    nodes = [make_node("A", initial_capacity_bp=6000), make_node("B", initial_capacity_bp=6000)]
    with pytest.raises(UnexplainedTransitionError):  # B(0) = 6000 but 6000 * 0.6 = 3600 != 6000
        run(nodes, [make_edge("E1", "A", "B")], horizon=1)
    nodes = [make_node("A", initial_capacity_bp=6000), make_node("B", initial_capacity_bp=0)]
    result = run(nodes, [make_edge("E1", "A", "B")], horizon=2)
    assert series(result, "B", "capacity_bp") == [0, 0, 0]
    assert records(result) == []


# --- M5: events and damage --------------------------------------------------

def test_temporary_damage_expires():
    result = run([make_node("A")], horizon=5, events=[make_event("T1", ["A"], 2, 2, 3000, "TEMPORARY")])
    assert series(result, "A", "base_capacity_bp") == [10000, 10000, 3000, 3000, 10000, 10000]
    assert series(result, "A", "damage_level_bp") == [10000] * 6
    start = records(result, "A", 2)[0]
    assert (start.transition_type, start.explanation_code.value, start.triggering_event_ids) == (
        TransitionType.EVENT_DAMAGE, "EVENT_TEMPORARY_DAMAGE", ("T1",))
    assert (start.previous_damage_level_bp, start.new_damage_level_bp) == (10000, 3000)
    assert (start.previous_base_capacity_bp, start.new_base_capacity_bp) == (10000, 3000)
    end = records(result, "A", 4)[0]
    assert end.transition_type is TransitionType.EVENT_EFFECT_REMOVED
    assert end.parent_record_ids == ("R-2-A-1",)
    assert (end.previous_damage_level_bp, end.new_damage_level_bp, end.new_base_capacity_bp) == (3000, 10000, 10000)
    assert records(result, "A", 4)[1].parent_record_ids == ("R-4-A-1",)


def test_persistent_damage_remains():
    result = run([make_node("A")], horizon=5, events=[make_event("P1", ["A"], 2, 2, 3000)])
    assert series(result, "A", "damage_level_bp") == [10000, 10000, 3000, 3000, 3000, 3000]
    assert records(result, "A", 4) == [] and records(result, "A", 5) == []


def test_overlapping_temporary_effects_take_minimum():
    events = [make_event("T1", ["A"], 1, 3, 6000, "TEMPORARY"), make_event("T2", ["A"], 2, 1, 4000, "TEMPORARY")]
    result = run([make_node("A")], horizon=4, events=events)
    assert series(result, "A", "base_capacity_bp") == [10000, 6000, 4000, 6000, 10000]


def test_persistent_and_temporary_combine_by_minimum():
    events = [make_event("P1", ["A"], 1, 1, 5000), make_event("T1", ["A"], 1, 2, 7000, "TEMPORARY")]
    result = run([make_node("A")], horizon=4, events=events)
    assert series(result, "A", "base_capacity_bp") == [10000, 5000, 5000, 5000, 5000]
    assert [r.event_id for r in records(result, "A", 1)[:2]] == ["P1", "T1"]


def test_persistent_event_not_lowering_level_has_no_record():
    events = [make_event("P1", ["A"], 1, 1, 3000), make_event("P2", ["A"], 2, 1, 5000)]
    result = run([make_node("A")], horizon=2, events=events)
    assert series(result, "A", "damage_level_bp") == [10000, 3000, 3000]
    assert records(result, "A", 2) == []


def test_two_persistent_events_same_step_both_recorded():
    events = [make_event("PB", ["A"], 1, 1, 5000), make_event("PA", ["A"], 1, 1, 3000)]
    result = run([make_node("A")], horizon=1, events=events)
    damage = records(result, "A", 1)[:2]
    assert [r.event_id for r in damage] == ["PA", "PB"]
    assert all((r.previous_damage_level_bp, r.new_damage_level_bp) == (10000, 3000) for r in damage)
    assert result.steps[1].node("A").damage_level_bp == 3000


def test_only_events_below_previous_level_are_recorded():
    events = [make_event("X", ["A"], 1, 1, 4000), make_event("Y", ["A"], 2, 1, 3000), make_event("Z", ["A"], 2, 1, 5000)]
    result = run([make_node("A")], horizon=2, events=events)
    damage = [r for r in records(result, "A", 2) if r.transition_type is TransitionType.EVENT_DAMAGE]
    assert [(r.event_id, r.previous_damage_level_bp, r.new_damage_level_bp) for r in damage] == [("Y", 4000, 3000)]


def test_event_with_several_targets():
    result = run([make_node("A"), make_node("B")], horizon=1, events=[make_event("F", ["B", "A"], 1, 1, 0)])
    assert result.steps[1].node("A").capacity_bp == result.steps[1].node("B").capacity_bp == 0


# --- M5: backup ---------------------------------------------------------------

def backup_model(endurance=2, capacity=10000, threshold=10000, **node_overrides):
    nodes = [make_node("S"), make_node("N", backup_enabled=True, backup_capacity_bp=capacity,
                                       backup_endurance_steps=endurance, backup_activation_threshold_bp=threshold,
                                       **node_overrides)]
    return nodes, [make_edge("E1", "S", "N")]


def outage(start, duration=1, remaining=0, name=None):
    return make_event(name or f"OUT{start}", ["S"], start, duration, remaining, "TEMPORARY")


def test_backup_activation_threshold_is_exclusive():
    nodes, edges = backup_model(endurance=3, threshold=5000)
    result = run(nodes, edges, horizon=2, events=[outage(1, remaining=5000), outage(2, remaining=4999)])
    assert series(result, "N", "backup_state") == [BackupState.STANDBY, BackupState.STANDBY, BackupState.ACTIVE]
    assert series(result, "N", "capacity_bp") == [10000, 5000, 10000]
    assert series(result, "N", "backup_remaining_endurance_steps") == [3, 3, 2]


def test_endurance_consumed_once_per_supported_step_and_no_extra_step():
    nodes, edges = backup_model(endurance=3)
    result = run(nodes, edges, horizon=6, events=[make_event("P", ["S"], 1, 1, 0)])
    assert [s.value for s in series(result, "N", "backup_state")] == [
        "STANDBY", "ACTIVE", "ACTIVE", "ACTIVE", "EXHAUSTED", "EXHAUSTED", "EXHAUSTED"]
    assert series(result, "N", "backup_remaining_endurance_steps") == [3, 2, 1, 0, 0, 0, 0]
    assert series(result, "N", "capacity_bp") == [10000, 10000, 10000, 10000, 0, 0, 0]
    assert types(result, "N", 1) == ["DEPENDENCY_CHANGE", "BACKUP_ACTIVATED"]
    assert types(result, "N", 2) == ["BACKUP_CONTINUED"] and types(result, "N", 3) == ["BACKUP_CONTINUED"]
    assert types(result, "N", 4) == ["BACKUP_EXHAUSTED", "CAPACITY_STATE_CHANGE"]
    assert records(result, "N", 4)[0].parent_record_ids == ("R-3-N-1",)
    assert records(result, "N", 3)[0].parent_record_ids == ("R-2-N-1",)
    assert types(result, "N", 5) == []


def test_deactivation_preserves_endurance():
    nodes, edges = backup_model(endurance=3)
    result = run(nodes, edges, horizon=3, events=[outage(1), outage(3)])
    assert [s.value for s in series(result, "N", "backup_state")] == ["STANDBY", "ACTIVE", "STANDBY", "ACTIVE"]
    assert series(result, "N", "backup_remaining_endurance_steps") == [3, 2, 2, 1]
    deactivated = records(result, "N", 2)
    assert [r.transition_type.value for r in deactivated] == ["DEPENDENCY_CHANGE", "BACKUP_DEACTIVATED"]
    assert deactivated[1].parent_record_ids == ("R-2-N-1",)
    assert records(result, "N", 3)[1].transition_type is TransitionType.BACKUP_ACTIVATED


def test_last_unit_recovery_then_exhaustion_is_final():
    nodes, edges = backup_model(endurance=1)
    result = run(nodes, edges, horizon=5, events=[outage(1), outage(3), outage(5)])
    assert [s.value for s in series(result, "N", "backup_state")] == [
        "STANDBY", "ACTIVE", "STANDBY", "EXHAUSTED", "EXHAUSTED", "EXHAUSTED"]
    assert series(result, "N", "backup_remaining_endurance_steps") == [1, 0, 0, 0, 0, 0]
    assert series(result, "N", "capacity_bp") == [10000, 10000, 10000, 0, 10000, 0]
    assert types(result, "N", 2) == ["DEPENDENCY_CHANGE", "BACKUP_DEACTIVATED"]
    exhausted = records(result, "N", 3)
    assert [r.transition_type.value for r in exhausted] == ["DEPENDENCY_CHANGE", "BACKUP_EXHAUSTED", "CAPACITY_STATE_CHANGE"]
    assert exhausted[1].parent_record_ids == ("R-1-N-2", "R-3-N-1")
    assert not any(r.transition_type.value.startswith("BACKUP") for r in records(result, "N", 5))


def test_backup_never_masks_own_damage():
    nodes, edges = backup_model(endurance=5)
    events = [make_event("P", ["S"], 1, 1, 0), make_event("OWN", ["N"], 1, 1, 4000)]
    result = run(nodes, edges, horizon=1, events=events)
    n1 = result.steps[1].node("N")
    assert (n1.backup_state, n1.base_capacity_bp, n1.capacity_bp) == (BackupState.ACTIVE, 4000, 4000)


def test_backup_does_not_raise_capacity_of_damaged_node_with_full_supply():
    nodes, edges = backup_model(endurance=5)
    result = run(nodes, edges, horizon=1, events=[make_event("OWN", ["N"], 1, 1, 4000)])
    n1 = result.steps[1].node("N")
    assert (n1.backup_state, n1.capacity_bp) == (BackupState.STANDBY, 4000)


def test_partial_backup_capacity():
    nodes, edges = backup_model(endurance=5, capacity=6000)
    result = run(nodes, edges, horizon=2, events=[outage(1, remaining=2000), outage(2, remaining=7000)])
    assert series(result, "N", "capacity_bp") == [10000, 6000, 7000]  # max(D, 6000)


def test_activation_without_dependency_change_uses_initial_code():  # [CONFIRM-7]
    nodes = [make_node("S", initial_capacity_bp=5000),
             make_node("N", backup_enabled=True, backup_capacity_bp=10000, backup_endurance_steps=2,
                       backup_activation_threshold_bp=10000)]
    result = run(nodes, [make_edge("E1", "S", "N")], horizon=1)
    (activated,) = records(result, "N", 1)
    assert activated.transition_type is TransitionType.BACKUP_ACTIVATED
    assert activated.parent_record_ids == ()
    assert activated.explanation_code.value == "INITIAL_DEPENDENCY_BELOW_THRESHOLD"
    assert result.steps[0].node("N").dependency_bp == 5000  # D(0) stored [CONFIRM-5]
    assert result.steps[1].node("N").capacity_bp == 10000


# --- M6: repairs ------------------------------------------------------------

def test_repair_restores_at_completion_step():
    result = run([make_node("S")], horizon=5, events=[make_event("P", ["S"], 1, 1, 0)],
                 repairs=[make_repair("R1", "S", 2, 2, 8000, cost=500)])
    assert series(result, "S", "damage_level_bp") == [10000, 0, 0, 0, 8000, 8000]
    assert series(result, "S", "capacity_bp") == [10000, 0, 0, 0, 8000, 8000]
    done, change = records(result, "S", 4)
    assert done.transition_type is TransitionType.REPAIR_COMPLETED
    assert (done.action_id, done.repair_start_step, done.completion_step) == ("R1", 2, 4)
    assert (done.previous_restoration_level_bp, done.new_restoration_level_bp) == (0, 8000)
    assert (done.previous_base_capacity_bp, done.new_base_capacity_bp) == (0, 8000)
    assert (done.parent_record_ids, done.triggering_event_ids, done.rule_type) == ((), (), None)
    assert change.parent_record_ids == ("R-4-S-1",)
    assert (change.previous_state, change.new_state) == (OperatingState.FAILED, OperatingState.OPERATIONAL)


def test_repair_up_to_nominal():
    node = make_node("S", nominal_capacity_bp=9000, initial_capacity_bp=9000)
    result = run([node], horizon=3, events=[make_event("P", ["S"], 1, 1, 0)], repairs=[make_repair("R", "S", 1, 2, 9000)])
    assert series(result, "S", "damage_level_bp") == [9000, 0, 0, 9000]


def test_repair_never_lowers_level():
    result = run([make_node("S")], horizon=2, repairs=[make_repair("R", "S", 1, 1, 5000)])
    assert series(result, "S", "damage_level_bp") == [10000, 10000, 10000]
    assert result.records == ()


def test_same_step_new_damage_survives_repair():
    events = [make_event("P1", ["S"], 1, 1, 0), make_event("P2", ["S"], 3, 1, 5000)]
    result = run([make_node("S")], horizon=3, events=events, repairs=[make_repair("R", "S", 1, 2, 10000)])
    assert series(result, "S", "damage_level_bp") == [10000, 0, 0, 5000]
    damage, done, change = records(result, "S", 3)
    assert (damage.record_id, damage.event_id, damage.previous_damage_level_bp, damage.new_damage_level_bp) == (
        "R-3-S-1", "P2", 10000, 5000)
    assert (done.record_id, done.previous_restoration_level_bp, done.new_restoration_level_bp) == ("R-3-S-2", 0, 10000)
    assert (done.previous_base_capacity_bp, done.new_base_capacity_bp) == (0, 5000)
    assert change.parent_record_ids == ("R-3-S-1", "R-3-S-2")
    assert (change.new_capacity_bp, change.new_state) == (5000, OperatingState.DEGRADED)


def test_repair_does_not_remove_temporary_effect():
    events = [make_event("T", ["S"], 1, 4, 3000, "TEMPORARY"), make_event("P", ["S"], 1, 1, 0)]
    result = run([make_node("S")], horizon=5, events=events, repairs=[make_repair("R", "S", 1, 2, 10000)])
    assert series(result, "S", "damage_level_bp") == [10000, 0, 0, 10000, 10000, 10000]
    assert series(result, "S", "capacity_bp") == [10000, 0, 0, 3000, 3000, 10000]


def test_several_repairs_same_step_use_highest():  # [CONFIRM-1]
    repairs = [make_repair("RB", "S", 1, 2, 9000), make_repair("RA", "S", 2, 1, 6000), make_repair("RZ", "S", 1, 2, 0)]
    result = run([make_node("S")], horizon=3, events=[make_event("P", ["S"], 1, 1, 0)], repairs=repairs)
    assert result.steps[3].node("S").damage_level_bp == 9000
    done = [r for r in records(result, "S", 3) if r.transition_type is TransitionType.REPAIR_COMPLETED]
    assert [(r.action_id, r.previous_restoration_level_bp, r.new_restoration_level_bp) for r in done] == [
        ("RA", 0, 6000), ("RB", 6000, 9000)]  # ascending repair ID; RZ (0) raises nothing


def test_simultaneous_repairs_processed_in_ascending_id_not_start_order():
    # "R2" starts first but "R1" has the lower ID; both complete at step 3.
    repairs = [make_repair("R2", "S", 1, 2, 4000), make_repair("R1", "S", 2, 1, 7000)]
    result = run([make_node("S")], horizon=3, events=[make_event("P", ["S"], 1, 1, 0)], repairs=repairs)
    done = [r for r in records(result, "S", 3) if r.transition_type is TransitionType.REPAIR_COMPLETED]
    # R1 raises 0 -> 7000; R2 (4000) no longer raises the level, so it has no record.
    assert [(r.record_id, r.action_id, r.previous_restoration_level_bp, r.new_restoration_level_bp) for r in done] == [
        ("R-3-S-1", "R1", 0, 7000)]
    assert result.steps[3].node("S").damage_level_bp == 7000


def test_repair_before_damage_and_beyond_horizon_have_no_effect():
    repairs = [make_repair("EARLY", "S", 1, 1, 10000), make_repair("LATE", "S", 2, 10, 10000)]
    result = run([make_node("S")], horizon=4, events=[make_event("P", ["S"], 3, 1, 0)], repairs=repairs)
    assert series(result, "S", "damage_level_bp") == [10000, 10000, 10000, 0, 0]


def test_repair_restores_downstream_in_same_step():
    result = run([make_node("A"), make_node("B")], [make_edge("E1", "A", "B")], horizon=3,
                 events=[make_event("P", ["A"], 1, 1, 0)], repairs=[make_repair("R", "A", 1, 2, 10000)])
    assert series(result, "B", "capacity_bp") == [10000, 0, 0, 10000]
    assert records(result, "B", 3)[0].parent_record_ids == ("R-3-A-2",)


# --- provenance invariants ----------------------------------------------------

COMMON = {"record_id", "step", "node_id", "transition_type", "rule_type", "triggering_event_ids",
          "parent_record_ids", "dependency_edge_ids", "explanation_code"}
TYPE_FIELDS = {
    "EVENT_DAMAGE": {"event_id", "damage_mode", "previous_damage_level_bp", "new_damage_level_bp",
                     "previous_base_capacity_bp", "new_base_capacity_bp"},
    "REPAIR_COMPLETED": {"action_id", "repair_start_step", "completion_step", "previous_restoration_level_bp",
                         "new_restoration_level_bp", "previous_base_capacity_bp", "new_base_capacity_bp"},
    "DEPENDENCY_CHANGE": {"previous_dependency_bp", "new_dependency_bp"},
    "BACKUP": {"previous_backup_state", "new_backup_state", "previous_remaining_endurance_steps",
               "new_remaining_endurance_steps"},
    "CAPACITY_STATE_CHANGE": {"previous_capacity_bp", "new_capacity_bp", "previous_state", "new_state"},
}
TYPE_FIELDS["EVENT_EFFECT_REMOVED"] = TYPE_FIELDS["EVENT_DAMAGE"]


def rich_run():
    nodes = [make_node("GRID"), make_node("SUB"), make_node("ALT"),
             make_node("PUMP", backup_enabled=True, backup_capacity_bp=7000, backup_endurance_steps=2,
                       backup_activation_threshold_bp=9000),
             make_node("WATER", kind="SERVICE", composition_rule="WEIGHTED", group_weights={"MAIN": 3, "SPARE": 1}),
             make_node("HOSP", kind="FACILITY")]
    edges = [make_edge("E1", "GRID", "SUB", rule="CAPACITY_RATIO", required=10000),
             make_edge("E2", "SUB", "PUMP", rule="OR"), make_edge("E3", "ALT", "PUMP", rule="OR", delay=1),
             make_edge("E4", "PUMP", "WATER", group="MAIN"), make_edge("E5", "ALT", "WATER", group="SPARE", delay=2),
             make_edge("E6", "WATER", "HOSP", rule="THRESHOLD", required=6000)]
    events = [make_event("FLOOD", ["SUB", "ALT"], 1, 2, 0), make_event("HEAT", ["PUMP"], 2, 3, 6000, "TEMPORARY"),
              make_event("SURGE", ["GRID"], 4, 1, 5000, "TEMPORARY")]
    repairs = [make_repair("FIX-SUB", "SUB", 1, 4, 10000), make_repair("FIX-ALT", "ALT", 3, 3, 8000)]
    return nodes, edges, events, repairs


@pytest.fixture(scope="module")
def rich():
    nodes, edges, events, repairs = rich_run()
    return run(nodes, edges, horizon=8, events=events, repairs=repairs)


def test_record_ids_and_ordering(rich):
    assert len(rich.records) > 15
    order = {node_id: index for index, node_id in enumerate(rich.order)}
    for snapshot in rich.steps:
        keys = [r.sort_key() for r in snapshot.records]
        assert keys == sorted(keys)
        for record in snapshot.records:
            assert re.fullmatch(rf"R-{record.step}-{re.escape(record.node_id)}-{record.n}", record.record_id)
            assert record.step == snapshot.step
        per_node = {}
        for record in snapshot.records:
            per_node.setdefault(record.node_id, []).append(record.n)
        assert all(ns == list(range(1, len(ns) + 1)) for ns in per_node.values())
    assert order  # topological order exists


def test_parents_exist_precede_and_are_sorted(rich):
    by_id = {r.record_id: r for r in rich.records}
    index = {node_id: i for i, node_id in enumerate(rich.order)}
    for record in rich.records:
        parents = [by_id[pid] for pid in record.parent_record_ids]  # KeyError if missing
        assert [p.sort_key() for p in parents] == sorted(p.sort_key() for p in parents)
        for parent in parents:
            same_step_upstream = parent.step == record.step and index[parent.node_id] < index[record.node_id]
            same_node_earlier = (parent.step, parent.node_id) == (record.step, record.node_id) and parent.n < record.n
            assert parent.step < record.step or same_step_upstream or same_node_earlier


def test_records_carry_only_their_fields(rich):
    for record in rich.records:
        key = "BACKUP" if record.transition_type.value.startswith("BACKUP") else record.transition_type.value
        assert set(record.to_dict()) == COMMON | TYPE_FIELDS[key]


def test_every_change_is_recorded(rich):
    by_step = {s.step: s for s in rich.steps}
    for t in range(1, rich.horizon_steps + 1):
        for now in by_step[t].nodes:
            before = by_step[t - 1].node(now.node_id)
            kinds = {r.transition_type for r in by_step[t].records if r.node_id == now.node_id}
            if (now.capacity_bp, now.operating_state) != (before.capacity_bp, before.operating_state):
                assert TransitionType.CAPACITY_STATE_CHANGE in kinds
            if now.dependency_bp != before.dependency_bp:
                assert TransitionType.DEPENDENCY_CHANGE in kinds
            if now.backup_state != before.backup_state or now.backup_remaining_endurance_steps != before.backup_remaining_endurance_steps:
                assert kinds & {TransitionType.BACKUP_ACTIVATED, TransitionType.BACKUP_CONTINUED,
                                TransitionType.BACKUP_DEACTIVATED, TransitionType.BACKUP_EXHAUSTED}
            if now.damage_level_bp > before.damage_level_bp:
                assert TransitionType.REPAIR_COMPLETED in kinds
            if now.damage_level_bp < before.damage_level_bp:
                assert TransitionType.EVENT_DAMAGE in kinds


def test_capacity_changes_always_have_parents(rich):
    for record in rich.records:
        if record.transition_type in (TransitionType.CAPACITY_STATE_CHANGE, TransitionType.DEPENDENCY_CHANGE,
                                      TransitionType.BACKUP_CONTINUED, TransitionType.BACKUP_EXHAUSTED):
            assert record.parent_record_ids


def test_record_is_plain_dataclass():
    assert issubclass(type(run([make_node("A")], horizon=1, events=[make_event("E", ["A"], 1, 1, 0)]).records[0]), CausalRecord)


# --- determinism -------------------------------------------------------------

def test_repeated_runs_identical(rich):
    nodes, edges, events, repairs = rich_run()
    again = run(nodes, edges, horizon=8, events=events, repairs=repairs)
    assert again == rich
    assert canonical_json(again) == canonical_json(rich)


def test_input_order_does_not_change_output(rich):
    nodes, edges, events, repairs = rich_run()
    expected = canonical_json(rich)
    for permuted_events in itertools.permutations(events):
        assert canonical_json(run(list(reversed(nodes)), list(reversed(edges)), horizon=8,
                                  events=permuted_events, repairs=list(reversed(repairs)))) == expected


def test_canonical_output_has_no_floats_and_rejects_them(rich):
    text = canonical_json(rich)
    assert "." not in text.replace("SIMULATED — SYNTHETIC INFRASTRUCTURE MODEL", "")
    with pytest.raises(TypeError):
        canonical_json({"capacity_bp": 10000.0})
    assert canonical_json({"b": 1, "a": [True, None, "x"]}) == '{"a":[true,null,"x"],"b":1}'


# --- scenario validation -------------------------------------------------------

def scenario_issues(scenario, nodes=None):
    with pytest.raises(ScenarioValidationError) as info:
        run_simulation({"nodes": nodes or [make_node("A"), make_node("LOCKED", repairable=False)], "edges": []}, scenario)
    return {(i.path, i.code) for i in info.value.issues}


def base(**overrides):
    data = {"horizon_steps": 3, "events": [], "repairs": []}
    data.update(overrides)
    return data


@pytest.mark.parametrize("scenario,expected", [
    ([], ("scenario", "not_object")),
    ({"events": [], "repairs": []}, ("scenario.horizon_steps", "missing_field")),
    (base(horizon_steps=0), ("scenario.horizon_steps", "out_of_range")),
    (base(horizon_steps=2.0), ("scenario.horizon_steps", "not_integer")),
    (base(extra=1), ("scenario.extra", "unknown_field")),
    (base(events={}), ("scenario.events", "not_list")),
    (base(events=[make_event("E", ["A"], 0, 1, 0)]), ("events[E].start_step", "out_of_range")),
    (base(events=[make_event("E", ["A"], 1, 0, 0)]), ("events[E].duration_steps", "out_of_range")),
    (base(events=[make_event("E", ["A"], 1, 1, 10001)]), ("events[E].damage_effect.remaining_capacity_bp", "out_of_range")),
    (base(events=[make_event("E", ["A"], 1, 1, 0, mode="PARTIAL")]), ("events[E].damage_mode", "invalid_choice")),
    (base(events=[make_event("E", [], 1, 1, 0)]), ("events[E].target_ids", "invalid_targets")),
    (base(events=[make_event("E", ["NOPE"], 1, 1, 0)]), ("events[E].target_ids", "unknown_reference")),
    (base(events=[make_event("E", ["A", "A"], 1, 1, 0)]), ("events[E].target_ids", "duplicate_id")),
    (base(events=[make_event("E", ["A"], 1, 1, 0), make_event("E", ["A"], 2, 1, 0)]), ("events[E]", "duplicate_id")),
    (base(events=[make_event("E", ["A"], 1, 1, 0, event_type="")]), ("events[E].event_type", "invalid_string")),
    (base(repairs=[make_repair("R", "NOPE", 1, 1, 0)]), ("repairs[R].target_id", "unknown_reference")),
    (base(repairs=[make_repair("R", "LOCKED", 1, 1, 0)]), ("repairs[R].target_id", "not_repairable")),
    (base(repairs=[make_repair("R", "A", 0, 1, 0)]), ("repairs[R].start_step", "out_of_range")),
    (base(repairs=[make_repair("R", "A", 1, 0, 0)]), ("repairs[R].duration_steps", "out_of_range")),
    (base(repairs=[make_repair("R", "A", 1, 1, 0, cost=-1)]), ("repairs[R].cost", "out_of_range")),
    (base(repairs=[make_repair("R", "A", 1, 1, 0), make_repair("R", "A", 2, 1, 0)]), ("repairs[R]", "duplicate_id")),
])
def test_invalid_scenarios(scenario, expected):
    assert expected in scenario_issues(scenario)


@pytest.mark.parametrize("field", ["id", "event_type", "start_step", "duration_steps", "target_ids", "damage_effect", "damage_mode"])
def test_event_missing_field(field):
    data = make_event("E", ["A"], 1, 1, 0)
    del data[field]
    path = "events[0]" if field == "id" else "events[E]"
    assert (f"{path}.{field}", "missing_field") in scenario_issues(base(events=[data]))


@pytest.mark.parametrize("field", ["id", "target_id", "start_step", "duration_steps", "restoration_capacity_bp", "cost"])
def test_repair_missing_field(field):
    data = make_repair("R", "A", 1, 1, 0)
    del data[field]
    path = "repairs[0]" if field == "id" else "repairs[R]"
    assert (f"{path}.{field}", "missing_field") in scenario_issues(base(repairs=[data]))


def test_damage_effect_shape():
    data = make_event("E", ["A"], 1, 1, 0)
    data["damage_effect"] = {"remaining_capacity_bp": 0, "percent": 50}
    assert ("events[E].damage_effect.percent", "unknown_field") in scenario_issues(base(events=[data]))
    data["damage_effect"] = {}
    assert ("events[E].damage_effect.remaining_capacity_bp", "missing_field") in scenario_issues(base(events=[data]))


def test_restoration_above_nominal_rejected():
    nodes = [make_node("A", nominal_capacity_bp=9000, initial_capacity_bp=9000)]
    assert ("repairs[R].restoration_capacity_bp", "above_nominal") in scenario_issues(
        base(repairs=[make_repair("R", "A", 1, 1, 9001)]), nodes)


def test_events_and_repairs_beyond_horizon_are_accepted():
    result = run([make_node("A")], horizon=2, events=[make_event("LATE", ["A"], 3, 5, 0)],
                 repairs=[make_repair("R", "A", 2, 5, 10000)])
    assert series(result, "A", "capacity_bp") == [10000, 10000, 10000]
    assert result.records == ()


def test_snapshot_nodes_sorted_by_id_not_topological_order():
    result = run([make_node("Z"), make_node("A")], [make_edge("E1", "Z", "A")], horizon=1)
    assert result.order == ("Z", "A")
    assert [s.node_id for s in result.steps[1].nodes] == ["A", "Z"]
    assert [n["node_id"] for n in result.to_canonical()["steps"][1]["nodes"]] == ["A", "Z"]
