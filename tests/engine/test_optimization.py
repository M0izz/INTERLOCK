"""M10 intervention optimization. Expected values are calculated by hand from SEMANTICS.md §18 and §8.

Flood baseline (§18.6): L_total = 60000, failed-service steps F = 0 + 0 + 2 + 2 = 4.
Hand-calculated single effects (see test_counterfactual.py for the derivations):
  REP-SUB-EARLY (SUB repaired at step 3): L = 0, F = 0      REP-SUB-LATE (repaired at 4): L = 30000, F = 2
  END-PUMP-4 (backup covers steps 1-4): L = 0, F = 0         END-PUMP-3 (covers 1-3):      L = 30000, F = 2
  END-PUMP-3 + REP-SUB-LATE: backup covers 1-3, SUB back at 4 -> L = 0, F = 0
"""

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from engine import MAX_CANDIDATES, AnalysisInputError, canonical_json, optimize_interventions
from factories import make_event, make_model, make_node, make_scenario

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "flood_expected.json"


def repair(cid, cost, start, duration=2, restoration=10000, target="SUB"):
    return {"id": cid, "type": "REPAIR", "cost": cost, "target_id": target, "start_step": start,
            "duration_steps": duration, "restoration_capacity_bp": restoration}


def endurance(cid, cost, steps, node="PUMP"):
    return {"id": cid, "type": "BACKUP_ENDURANCE_EXTENSION", "cost": cost, "node_id": node, "backup_endurance_steps": steps}


EARLY, LATE = repair("REP-SUB-EARLY", 500, 1), repair("REP-SUB-LATE", 200, 2)
END4, END3 = endurance("END-PUMP-4", 300, 4), endurance("END-PUMP-3", 100, 3)


@pytest.fixture()
def flood():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return data["model"], data["scenario"]


def opt(flood, budget, candidates):
    return optimize_interventions(*flood, {"budget": budget, "candidates": candidates})


def ids(report):
    return [c["id"] for c in report.selected]


def test_hand_calculated_fixture(flood):
    # Budget 500. Of 16 subsets: 4 contain both END-PUMP-3 and END-PUMP-4 (conflicting); of the other 12,
    # 5 cost > 500 (EARLY+LATE 700, EARLY+END4 800, EARLY+END3 600, EARLY+LATE+END4 1000, EARLY+LATE+END3 800).
    # 7 are simulated. Objective (L, F, cost, count, ids):
    #   (0,0,300,1,[END-PUMP-4]) < (0,0,300,2,[END-PUMP-3, REP-SUB-LATE]) < (0,0,500,1,[REP-SUB-EARLY])
    #   < (0,0,500,2,[END-PUMP-4, REP-SUB-LATE]) < (30000,2,100,..) < (30000,2,200,..) < (60000,4,0,[])
    r = opt(flood, 500, [EARLY, LATE, END4, END3])
    assert (r.status, ids(r), r.total_cost, r.budget_remaining) == ("IMPROVED", ["END-PUMP-4"], 300, 200)
    assert (r.combinations_total, r.combinations_evaluated, r.combinations_conflicting, r.combinations_over_budget) == (16, 7, 4, 5)
    assert (r.baseline.metrics.total_service_loss, r.optimized.metrics.total_service_loss) == (60000, 0)
    assert (r.avoided_service_loss, r.avoided_failed_service_steps, r.relative_improvement_bp) == (60000, 4, 10000)
    assert [(e.intervention_ids, e.total_cost, e.total_service_loss, e.failed_service_steps) for e in r.ranking] == [
        (("END-PUMP-4",), 300, 0, 0), (("END-PUMP-3", "REP-SUB-LATE"), 300, 0, 0), (("REP-SUB-EARLY",), 500, 0, 0),
        (("END-PUMP-4", "REP-SUB-LATE"), 500, 0, 0), (("END-PUMP-3",), 100, 30000, 2), (("REP-SUB-LATE",), 200, 30000, 2),
        ((), 0, 60000, 4)]
    assert r.ranking[-1].run_id == r.baseline.run_id


def test_no_candidates(flood):
    r = opt(flood, 1000, [])
    assert (r.status, ids(r), r.total_cost, r.budget_remaining, r.combinations_evaluated) == ("NO_CANDIDATES", [], 0, 1000, 1)
    assert r.optimized.run_id == r.baseline.run_id and r.avoided_service_loss == 0


def test_one_candidate(flood):
    # Only END-PUMP-3: L = 30000, avoided 30000, relative floor(30000 * 10000 / 60000) = 5000 bp.
    r = opt(flood, 100, [END3])
    assert (r.status, ids(r), r.optimized.metrics.total_service_loss, r.relative_improvement_bp) == ("IMPROVED", ["END-PUMP-3"], 30000, 5000)


def test_budget_exactly_consumed(flood):
    r = opt(flood, 300, [LATE, END3])  # 200 + 100 = 300 -> L = 0
    assert (ids(r), r.total_cost, r.budget_remaining, r.optimized.metrics.total_service_loss) == (["END-PUMP-3", "REP-SUB-LATE"], 300, 0, 0)


def test_budget_exceeded_by_every_candidate(flood):
    r = opt(flood, 99, [EARLY, LATE, END3])
    assert (r.status, ids(r), r.combinations_evaluated, r.combinations_over_budget) == ("NO_FEASIBLE_INTERVENTIONS", [], 1, 7)
    assert r.optimized.metrics.total_service_loss == 60000


def test_equal_objective_prefers_lower_cost(flood):
    # EARLY (500) and END4 (300) both give L = 0, F = 0.
    assert ids(opt(flood, 1000, [EARLY, END4])) == ["END-PUMP-4"]


def test_equal_cost_uses_sorted_ids(flood):
    # Two identical extensions; they conflict (same node), so each is evaluated alone: tie -> "END-A" < "END-B".
    r = opt(flood, 1000, [endurance("END-B", 300, 4), endurance("END-A", 300, 4)])
    assert ids(r) == ["END-A"] and r.combinations_conflicting == 1


def test_fewer_failures_break_equal_loss():
    # S1 (w=1) persistent 0 bp at step 1; S2 (w=4) persistent 7500 bp (DEGRADED, not FAILED). Horizon 2.
    # Baseline L = 2 * 10000 + 2 * 4 * 2500 = 40000, F-steps = 2.
    # RA repairs S1 at step 2: L = 10000 + 20000 = 30000, F-steps = 1 (S1 failed at step 1 only).
    # RB repairs S2 at step 2: L = 20000 + 10000 = 30000, F-steps = 2. Equal loss -> fewer failures wins,
    # even though RB is cheaper. Budget 20 allows only one of them.
    model = make_model([make_node("S1", kind="SERVICE", service_weight=1), make_node("S2", kind="SERVICE", service_weight=4)])
    scenario = make_scenario(2, [make_event("E1", ["S1"], 1, 1, 0), make_event("E2", ["S2"], 1, 1, 7500)])
    r = optimize_interventions(model, scenario, {"budget": 20, "candidates": [
        repair("RA", 20, 1, 1, target="S1"), repair("RB", 10, 1, 1, target="S2")]})
    assert (r.baseline.metrics.total_service_loss, ids(r), r.optimized.metrics.total_service_loss) == (40000, ["RA"], 30000)
    assert [(e.intervention_ids, e.total_service_loss, e.failed_service_steps) for e in r.ranking] == [
        (("RA",), 30000, 1), (("RB",), 30000, 2), ((), 40000, 2)]
    assert r.relative_improvement_bp == 2500  # floor(10000 * 10000 / 40000)


def test_zero_cost_intervention(flood):
    r = opt(flood, 0, [endurance("END-FREE", 0, 4)])
    assert (r.status, ids(r), r.total_cost, r.budget_remaining) == ("IMPROVED", ["END-FREE"], 0, 0)


def test_no_improvement_keeps_baseline(flood):
    # A repair restoring SUB to 0 bp changes nothing; the empty set wins the tie (cost 0).
    r = opt(flood, 100, [repair("REP-NOOP", 50, 1, restoration=0)])
    assert (r.status, ids(r), r.total_cost) == ("NO_IMPROVEMENT", [], 0)


@pytest.mark.parametrize("request_, code", [
    ({"budget": -1, "candidates": []}, "invalid_budget"),
    ({"budget": "5", "candidates": []}, "invalid_budget"),
    ({"budget": True, "candidates": []}, "invalid_budget"),
    ({"budget": 10, "candidates": [dict(END3, cost=-1)]}, "invalid_cost"),
    ({"budget": 10, "candidates": [dict(END3, cost=1.5)]}, "invalid_cost"),
    ({"budget": 10, "candidates": [END3, END3]}, "duplicate_id"),
    ({"budget": 10, "candidates": [dict(END3, type="ADD_BACKUP")]}, "invalid_type"),
    ({"budget": 10, "candidates": [dict(END3, extra=1)]}, "invalid_fields"),
    ({"budget": 10, "candidates": [endurance("E", 1, 4, node="NOPE")]}, "unknown_reference"),
    ({"budget": 10, "candidates": [endurance("E", 1, 4, node="SUB")]}, "backup_not_enabled"),
    ({"budget": 10, "candidates": [endurance("E", 1, 2)]}, "not_an_extension"),
    ({"budget": 10, "candidates": [repair("R", 1, 0)]}, "out_of_range"),
    ({"budget": 10, "candidates": [repair("R", 1, 1, target="NOPE")]}, "unknown_reference"),
    ({"budget": 10, "candidates": [repair(f"R{i:02d}", 1, 1) for i in range(MAX_CANDIDATES + 1)]}, "too_many_candidates"),
    ({"budget": 10}, "invalid_fields"),
])
def test_invalid_requests_rejected(flood, request_, code):
    with pytest.raises(AnalysisInputError) as error:
        optimize_interventions(*flood, request_)
    assert code in [i.code for i in error.value.issues]


def test_candidate_limit_is_accepted(flood):
    r = opt(flood, 0, [repair(f"R{i:02d}", 1, 1) for i in range(MAX_CANDIDATES)])
    assert r.combinations_total == 4096 and r.status == "NO_FEASIBLE_INTERVENTIONS"


def test_input_order_and_repeat_determinism(flood):
    a = canonical_json(opt(flood, 500, [EARLY, LATE, END4, END3]).to_canonical())
    b = canonical_json(opt(flood, 500, [END3, END4, LATE, EARLY]).to_canonical())
    assert a == b == canonical_json(opt(flood, 500, [EARLY, LATE, END4, END3]).to_canonical())


def test_inputs_never_mutated(flood):
    model, scenario = flood
    request = {"budget": 500, "candidates": [EARLY, LATE, END4, END3]}
    before = copy.deepcopy((model, scenario, request))
    r = optimize_interventions(model, scenario, request)
    assert (model, scenario, request) == before
    r.to_canonical()["selected"][0]["cost"] = -5  # outputs are copies
    assert r.selected[0]["cost"] == 300


def test_byte_identical_across_processes():
    script = ("import json,sys; sys.path.insert(0,'tests/engine'); from test_optimization import *; "
              "d=json.load(open('tests/fixtures/flood_expected.json')); "
              "sys.stdout.write(canonical_json(optimize_interventions(d['model'], d['scenario'], "
              "{'budget': 500, 'candidates': [EARLY, LATE, END4, END3]}).to_canonical()))")
    outs = {subprocess.run([sys.executable, "-c", script], cwd=REPO_ROOT, capture_output=True, text=True,
                           check=True, timeout=60).stdout for _ in range(2)}
    assert len(outs) == 1 and next(iter(outs))
