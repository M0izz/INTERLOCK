"""M11 evidence register, coverage and sensitivity (SEMANTICS.md §20A)."""

import copy
import json
from pathlib import Path

import pytest

from engine import (
    EvidenceValidationError,
    canonical_json,
    evidence_sensitivity,
    evidence_summary,
    optimize_interventions,
    parse_scenario,
    run_counterfactuals,
    simulate,
    validate_model,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "flood_expected.json"
REF = {"source": "Utility asset register (synthetic)", "reference": "AR-2026-014"}


@pytest.fixture()
def flood():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    graph = validate_model(data["model"])
    return data, graph, parse_scenario(data["scenario"], graph)


def claim(cid, stype, sid, status, refs=None, **extra):
    return {"id": cid, "subject_type": stype, "subject_id": sid, "status": status,
            "references": [] if refs is None else refs, **extra}


def gap(gid, stype, sid, reason):
    return {"id": gid, "subject_type": stype, "subject_id": sid, "reason": reason}


def summary(graph, scenario, claims=(), gaps=(), **kw):
    return evidence_summary(graph, scenario, {"claims": list(claims), "gaps": list(gaps)}, **kw).to_canonical()


def row(s, stype, sid):
    return next(r for r in s["subjects"] if (r["subject_type"], r["subject_id"]) == (stype, sid))


def test_default_coverage_of_synthetic_fixture(flood):
    # 5 nodes + 4 edges declared SYNTHETIC; 1 event (FLOOD-01) with no evidence at all.
    data, graph, scenario = flood
    s = evidence_summary(graph, scenario).to_canonical()
    assert s["coverage"] == {"total_subjects": 10, "verified": 0, "assumed": 0, "synthetic": 9, "conflicting": 0,
                             "missing": 1, "missing_by_reason": {"NO_RECORD": 0, "COLLECTION_FAILED": 0,
                                                                 "OUT_OF_SCOPE": 0, "NOT_OBSERVED_IN_WINDOW": 0,
                                                                 "NOT_DOCUMENTED": 1}}
    assert s["results_depend_on_unverified_inputs"] is True
    assert s["uncertainty"]["status"] == "UNQUANTIFIED"
    assert row(s, "NODE", "SUB")["information_origin"] == "DECLARED"
    assert row(s, "EVENT", "FLOOD-01")["information_origin"] == "CONFIGURED"


def test_verified_claim_with_valid_reference(flood):
    data, _, _ = flood
    model = copy.deepcopy(data["model"])
    next(n for n in model["nodes"] if n["id"] == "SUB")["evidence_status"] = "VERIFIED"
    graph = validate_model(model)
    scenario = parse_scenario(data["scenario"], graph)
    s = summary(graph, scenario, [claim("C1", "NODE", "SUB", "VERIFIED", [REF])])
    r = row(s, "NODE", "SUB")
    assert (r["effective_status"], r["references"], r["claim_ids"]) == ("VERIFIED", [REF], ["C1"])
    assert s["coverage"]["verified"] == 1 and "NODE:SUB" not in s["unverified_subjects"]


@pytest.mark.parametrize("refs, code", [
    ([], "verified_without_reference"),
    ([{"source": "", "reference": "X"}], "malformed_reference"),
    ([{"source": "S"}], "malformed_reference"),
    (["AR-1"], "malformed_reference"),
    ("AR-1", "malformed_reference"),
])
def test_invalid_verified_claim_rejected(flood, refs, code):
    _, graph, scenario = flood
    with pytest.raises(EvidenceValidationError) as error:
        summary(graph, scenario, [claim("C1", "EVENT", "FLOOD-01", "VERIFIED", refs)])
    (issue,) = error.value.issues
    assert (issue.path, issue.code) == ("evidence.claims[C1].references", code)
    assert "claim 'C1' (EVENT 'FLOOD-01')" in issue.message


def test_declared_verified_without_register_rejected(flood):
    data, _, _ = flood
    model = copy.deepcopy(data["model"])
    next(e for e in model["edges"] if e["id"] == model["edges"][0]["id"])["evidence_status"] = "VERIFIED"
    graph = validate_model(model)  # schema validation alone accepts it ...
    scenario = parse_scenario(data["scenario"], graph)
    with pytest.raises(EvidenceValidationError) as error:  # ... but the evidence layer does not
        evidence_summary(graph, scenario)
    assert error.value.issues[0].code == "verified_without_reference"
    assert "declared VERIFIED" in error.value.issues[0].message
    with pytest.raises(EvidenceValidationError):  # an ASSUMED claim is not supporting evidence
        summary(graph, scenario, [claim("C1", "EDGE", model["edges"][0]["id"], "ASSUMED")])


def test_assumed_and_synthetic_claims_need_no_reference(flood):
    _, graph, scenario = flood
    s = summary(graph, scenario, [claim("C1", "EVENT", "FLOOD-01", "ASSUMED"), claim("C2", "NODE", "GRID", "SYNTHETIC")])
    assert row(s, "EVENT", "FLOOD-01")["effective_status"] == "ASSUMED"
    assert row(s, "NODE", "GRID")["effective_status"] == "SYNTHETIC"


def test_conflicting_evidence(flood):
    _, graph, scenario = flood
    s = summary(graph, scenario, [claim("C1", "EVENT", "FLOOD-01", "ASSUMED"),
                                  claim("C2", "EVENT", "FLOOD-01", "VERIFIED", [REF]),
                                  claim("C3", "NODE", "PUMP", "ASSUMED")])  # declared SYNTHETIC vs claimed ASSUMED
    assert row(s, "EVENT", "FLOOD-01")["effective_status"] == "CONFLICTING"
    assert row(s, "NODE", "PUMP")["effective_status"] == "CONFLICTING"
    assert s["coverage"]["conflicting"] == 2 and s["coverage"]["verified"] == 0


def test_missing_evidence_is_not_confirmed_absence(flood):
    data, graph, _ = flood
    scenario_data = dict(data["scenario"], repairs=[{"id": "REP-1", "target_id": "SUB", "start_step": 1, "duration_steps": 1,
                                                     "restoration_capacity_bp": 10000, "cost": 10}])
    scenario = parse_scenario(scenario_data, graph)
    s = summary(graph, scenario, gaps=[gap("G1", "EVENT", "FLOOD-01", "COLLECTION_FAILED"),
                                       gap("G2", "REPAIR", "REP-1", "OUT_OF_SCOPE")])
    for stype, sid, reason in [("EVENT", "FLOOD-01", "COLLECTION_FAILED"), ("REPAIR", "REP-1", "OUT_OF_SCOPE")]:
        r = row(s, stype, sid)
        assert (r["effective_status"], r["gaps"][0]["reason"], r["absence_confirmed"]) == ("MISSING", reason, False)
    assert s["coverage"]["missing_by_reason"]["COLLECTION_FAILED"] == 1
    assert s["coverage"]["missing_by_reason"]["OUT_OF_SCOPE"] == 1
    # A missing-evidence repair still runs exactly as declared: SUB is restored at step 2.
    assert simulate(graph, scenario).steps[2].node("SUB").capacity_bp == 10000
    assert all(r["absence_confirmed"] is False for r in s["subjects"])


@pytest.mark.parametrize("register, code", [
    ({"claims": []}, "invalid_fields"),
    ({"claims": [claim("C1", "NODE", "NOPE", "ASSUMED")], "gaps": []}, "unknown_reference"),
    ({"claims": [claim("C1", "SENSOR", "SUB", "ASSUMED")], "gaps": []}, "invalid_enum"),
    ({"claims": [claim("C1", "NODE", "SUB", "PROBABLE")], "gaps": []}, "invalid_enum"),
    ({"claims": [claim("C1", "NODE", "SUB", "ASSUMED"), claim("C1", "NODE", "GRID", "ASSUMED")], "gaps": []}, "duplicate_id"),
    ({"claims": [], "gaps": [gap("G1", "NODE", "SUB", "LOST")]}, "invalid_enum"),
    ({"claims": [], "gaps": [{"id": "G1", "subject_type": "NODE", "subject_id": "SUB"}]}, "invalid_fields"),
])
def test_malformed_register_rejected(flood, register, code):
    _, graph, scenario = flood
    with pytest.raises(EvidenceValidationError) as error:
        evidence_summary(graph, scenario, register)
    assert error.value.issues[0].code == code


def test_intervention_subjects(flood):
    _, graph, scenario = flood
    s = summary(graph, scenario, [claim("C1", "INTERVENTION", "END-PUMP-4", "ASSUMED")], intervention_ids=["END-PUMP-4"])
    assert row(s, "INTERVENTION", "END-PUMP-4")["effective_status"] == "ASSUMED"
    with pytest.raises(EvidenceValidationError):  # unknown without the declared candidate
        summary(graph, scenario, [claim("C1", "INTERVENTION", "END-PUMP-4", "ASSUMED")])


def test_sensitivity_is_deterministic_analysis(flood):
    # NODE -> keystone K (golden: PUMP 60000, WATER 60000, HOSP 40000, GRID 0, SUB 0).
    # EVENT FLOOD-01 removal -> L = 0: change = 0 - 60000. EDGEs -> UNQUANTIFIED.
    _, graph, scenario = flood
    rows = {(r["subject_type"], r["subject_id"]): r for r in
            evidence_sensitivity(graph, scenario, evidence_summary(graph, scenario))}
    assert {k[1]: (v["loss_change"], v["material"]) for k, v in rows.items() if k[0] == "NODE"} == {
        "GRID": (0, False), "HOSP": (40000, True), "PUMP": (60000, True), "SUB": (0, False), "WATER": (60000, True)}
    assert (rows[("EVENT", "FLOOD-01")]["method"], rows[("EVENT", "FLOOD-01")]["loss_change"]) == ("EVENT_REMOVAL", -60000)
    assert all(v["method"] == "UNQUANTIFIED" and v["material"] is None for k, v in rows.items() if k[0] == "EDGE")


def test_summary_deterministic_and_preserved_across_analyses(flood):
    data, graph, scenario = flood
    register = {"claims": [claim("C2", "EVENT", "FLOOD-01", "ASSUMED"), claim("C1", "NODE", "SUB", "SYNTHETIC")],
                "gaps": [gap("G1", "EDGE", data["model"]["edges"][0]["id"], "NOT_OBSERVED_IN_WINDOW")]}
    shuffled = {"claims": list(reversed(register["claims"])), "gaps": register["gaps"]}
    first = canonical_json(evidence_summary(graph, scenario, register).to_canonical())
    assert first == canonical_json(evidence_summary(graph, scenario, shuffled).to_canonical())
    before = copy.deepcopy(register)
    simulate(graph, scenario)
    run_counterfactuals(data["model"], data["scenario"], [{"id": "CF", "modifications": [
        {"op": "remove_event", "event_id": "FLOOD-01"}]}])
    optimize_interventions(data["model"], data["scenario"], {"budget": 0, "candidates": []})
    assert register == before
    assert canonical_json(evidence_summary(graph, scenario, register).to_canonical()) == first
