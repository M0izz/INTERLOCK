"""Golden fixture: tests/fixtures/flood_expected.json, transcribed by hand from SEMANTICS.md §18."""

import json
from pathlib import Path

import pytest

from engine import RESULT_LABEL, analyze_run, canonical_json, parse_scenario, run_simulation, validate_model

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "flood_expected.json"


@pytest.fixture(scope="module")
def fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def canonical(fixture):
    return run_simulation(fixture["model"], fixture["scenario"]).to_canonical()


def test_label(fixture, canonical):
    assert canonical["label"] == fixture["label"] == RESULT_LABEL


def test_order(fixture, canonical):
    assert canonical["order"] == fixture["expected"]["order"]


@pytest.mark.parametrize("step", [0, 1, 2, 3, 4])
def test_node_states_per_step(fixture, canonical, step):
    expected = fixture["expected"]["steps"][step]
    got = canonical["steps"][step]
    assert got["step"] == expected["step"] == step
    assert {n["node_id"]: {k: v for k, v in n.items() if k != "node_id"} for n in got["nodes"]} == expected["nodes"]


@pytest.mark.parametrize("step", [0, 1, 2, 3, 4])
def test_canonical_record_order_per_step(fixture, canonical, step):
    assert [r["record_id"] for r in canonical["steps"][step]["records"]] == fixture["expected"]["steps"][step]["record_ids"]


def test_records_match_exactly(fixture, canonical):
    got = {r["record_id"]: r for s in canonical["steps"] for r in s["records"]}
    expected = fixture["expected"]["records_in_execution_order"]
    assert len(got) == len(expected) == 11
    for record in expected:
        assert got[record["record_id"]] == record


def test_horizon(canonical):
    assert canonical["horizon_steps"] == 4
    assert len(canonical["steps"]) == 5


def test_final_sets(canonical):
    final = {n["node_id"]: n["operating_state"] for n in canonical["steps"][4]["nodes"]}
    assert sorted(k for k, v in final.items() if v == "FAILED") == ["HOSP", "PUMP", "SUB", "WATER"]
    assert sorted(k for k, v in final.items() if v == "OPERATIONAL") == ["GRID"]


def test_canonical_json_is_stable(fixture):
    first = canonical_json(run_simulation(fixture["model"], fixture["scenario"]))
    second = canonical_json(run_simulation(fixture["model"], fixture["scenario"]))
    assert first == second
    assert json.loads(first)["steps"][3]["records"][0]["record_id"] == "R-3-HOSP-1"


def test_service_metrics_match_section_18_6(fixture):
    graph = validate_model(fixture["model"])
    run = analyze_run(graph, parse_scenario(fixture["scenario"], graph))
    assert run.metrics.to_canonical() == fixture["expected"]["metrics"]
    assert run.metrics.total_service_loss == 60000
