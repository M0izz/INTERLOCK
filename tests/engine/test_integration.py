"""M12 engine integration: every module on one input, cross-checked, plus order and identity adversarial cases.
Expected numbers are the hand-calculated §18 values used throughout the suite."""

import copy
import json
import random
from pathlib import Path

import pytest

import engine as E

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "flood_expected.json"
CANDIDATES = [
    {"id": "END-PUMP-4", "type": "BACKUP_ENDURANCE_EXTENSION", "cost": 300, "node_id": "PUMP", "backup_endurance_steps": 4},
    {"id": "REP-SUB-LATE", "type": "REPAIR", "cost": 200, "target_id": "SUB", "start_step": 2, "duration_steps": 2,
     "restoration_capacity_bp": 10000},
]


@pytest.fixture()
def flood():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return data["model"], data["scenario"]


def everything(model, scenario):
    graph = E.validate_model(model)
    parsed = E.parse_scenario(scenario, graph)
    run = E.analyze_run(graph, parsed)
    return {
        "run": run.to_canonical(),
        "result": run.result.to_canonical(),
        "keystone": E.keystone_analysis(graph, parsed).to_canonical(),
        "counterfactual": E.run_counterfactuals(model, scenario, [
            {"id": "END4", "modifications": [{"op": "change_backup_endurance", "node_id": "PUMP", "backup_endurance_steps": 4}]}]).to_canonical(),
        "optimization": E.optimize_interventions(model, scenario, {"budget": 500, "candidates": CANDIDATES}).to_canonical(),
        "evidence": E.evidence_summary(graph, parsed).to_canonical(),
    }


def test_modules_agree_on_one_input(flood):
    out = everything(*flood)
    base = out["run"]["run_id"]
    assert out["keystone"]["baseline_run_id"] == out["counterfactual"]["baseline_run_id"] == base
    assert out["optimization"]["baseline"]["run_id"] == base
    assert out["run"]["metrics"]["total_service_loss"] == out["keystone"]["baseline_total_service_loss"] == 60000
    # The optimizer's winner (END-PUMP-4) and the counterfactual with the same change simulate identically.
    (cf,) = out["counterfactual"]["comparisons"]
    assert out["optimization"]["optimized"]["result_hash"] == cf["counterfactual_result_hash"]
    assert out["optimization"]["optimized"]["metrics"]["total_service_loss"] == cf["counterfactual_total_service_loss"] == 0
    assert out["result"]["model_id"] == E.model_id(E.validate_model(flood[0]))


def test_input_order_is_irrelevant(flood):
    model, scenario = flood
    reference = E.canonical_json(everything(model, scenario))
    rng = random.Random(7)  # fixed seed: the permutation itself is deterministic
    for _ in range(3):
        m, s = copy.deepcopy(model), copy.deepcopy(scenario)
        rng.shuffle(m["nodes"]), rng.shuffle(m["edges"])
        m["nodes"] = [dict(reversed(list(n.items()))) for n in m["nodes"]]
        assert E.canonical_json(everything(m, s)) == reference


def test_provenance_parents_exist_and_precede(flood):
    # §12.3: parents exist and precede the child in execution order: earlier step, or an upstream node earlier
    # in the same step's topological pass, or a lower n for the same node and step.
    result = E.run_simulation(*flood)
    position = {node_id: i for i, node_id in enumerate(result.order)}
    records = {r.record_id: r for r in result.records}

    def key(record_id):
        step, node, n = record_id[2:].split("-", 1)[0], *record_id[2:].split("-", 1)[1].rsplit("-", 1)
        return int(step), position[node], int(n)

    links = 0
    for record in result.records:
        for parent in record.parent_record_ids:
            assert parent in records and key(parent) < key(record.record_id), (record.record_id, parent)
            links += 1
    assert links > 0


def test_mismatched_model_identity_rejected_everywhere(flood):
    model, scenario = flood
    other = copy.deepcopy(model)
    next(n for n in other["nodes"] if n["id"] == "HOSP")["service_weight"] = 3
    g1, g2 = E.validate_model(model), E.validate_model(other)
    result = E.simulate(g2, E.parse_scenario(scenario, g2))
    with pytest.raises(E.AnalysisInputError):
        E.compute_service_metrics(g1, result)
    with pytest.raises(E.IncompatibleComparisonError) as error:
        E.compare_runs(E.analyze_run(g1, E.parse_scenario(scenario, g1)), E.analyze_run(g2, E.parse_scenario(scenario, g2)), "X")
    assert error.value.issues[0].code == "service_definition_mismatch"


def test_canonical_output_has_no_floats_or_timestamps(flood):
    text = E.canonical_json(everything(*flood))
    for forbidden in ("timestamp", "created_at", "generated_at", "time"):
        assert f'"{forbidden}"' not in text
    with pytest.raises((TypeError, ValueError)):
        E.canonical_json({"x": 0.5})
