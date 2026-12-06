"""HTTP integration of the engine (/api/v1). Expected values are the hand-calculated §18 flood numbers."""

import copy

import pytest

LABEL = "SIMULATED — SYNTHETIC INFRASTRUCTURE MODEL"


@pytest.fixture()
def example(client):
    response = client.get("/api/v1/examples/flood-cascade")
    assert response.status_code == 200
    return response.json()


def inputs(example, **extra):
    return {"model": example["model"], "scenario": example["scenario"], "evidence": example["evidence"], **extra}


def test_engine_readiness_runs_the_engine(client):
    body = client.get("/api/v1/engine").json()
    assert body["ready"] is True and body["semantics_version"] == "1.2" and body["max_optimization_candidates"] == 12
    assert body["self_check_run_id"].startswith("RUN-")


def test_model_validation(client, example):
    body = client.post("/api/v1/models/validate", json={"model": example["model"]}).json()
    assert body["valid"] is True and body["node_count"] == 5 and body["evaluation_order"] == ["GRID", "SUB", "PUMP", "WATER", "HOSP"]


def test_simulation_end_to_end(client, example):
    response = client.post("/api/v1/simulations", json=inputs(example))
    assert response.status_code == 200
    body = response.json()
    assert body["label"] == body["result"]["label"] == LABEL
    assert [s["service_loss"] for s in body["metrics"]["steps"]] == [0, 0, 30000, 30000]
    assert body["metrics"]["total_service_loss"] == 60000
    assert len([r for s in body["result"]["steps"] for r in s["records"]]) == 11  # §18.5
    assert body["evidence"]["uncertainty"]["status"] == "UNQUANTIFIED"
    again = client.post("/api/v1/simulations", json=inputs(example)).json()
    assert (again["run_id"], again["result_hash"]) == (body["run_id"], body["result_hash"])


def test_metrics_endpoint(client, example):
    body = client.post("/api/v1/metrics", json=inputs(example)).json()
    assert body["metrics"]["total_service_loss"] == 60000 and body["model_id"].startswith("MODEL-")


def test_keystone(client, example):
    body = client.post("/api/v1/keystone", json=inputs(example)).json()
    assert [(e["node_id"], e["impact_score"]) for e in body["entries"]] == [
        ("PUMP", 60000), ("WATER", 60000), ("HOSP", 40000), ("GRID", 0), ("SUB", 0)]


def test_counterfactuals(client, example):
    body = client.post("/api/v1/counterfactuals", json=inputs(example, counterfactuals=example["counterfactuals"])).json()
    assert [(c["counterfactual_id"], c["avoided_service_loss"]) for c in body["comparisons"]] == [
        ("CF-NO-FLOOD", 60000), ("CF-PARTIAL-FLOOD", 30000), ("CF-PUMP-ENDURANCE-4", 60000)]


def test_optimization(client, example):
    body = client.post("/api/v1/optimizations", json=inputs(example, **example["optimization"])).json()
    assert (body["status"], [c["id"] for c in body["selected"]], body["total_cost"], body["budget_remaining"]) == (
        "IMPROVED", ["END-PUMP-4"], 300, 200)
    assert body["combinations_evaluated"] == 7 and body["optimized"]["metrics"]["total_service_loss"] == 0


def test_evidence_with_sensitivity(client, example):
    body = client.post("/api/v1/evidence", json=inputs(example, include_sensitivity=True)).json()
    assert body["evidence"]["coverage"]["assumed"] == 1 and body["evidence"]["coverage"]["synthetic"] == 9
    pump = next(s for s in body["evidence"]["subjects"] if s["subject_id"] == "PUMP")
    assert pump["gaps"] == [{"gap_id": "G-PUMP-FUEL", "reason": "COLLECTION_FAILED"}] and pump["absence_confirmed"] is False
    assert next(r for r in body["sensitivity"] if r["subject_id"] == "FLOOD-01")["loss_change"] == -60000


def test_evidence_preserved_across_endpoints(client, example):
    sim = client.post("/api/v1/simulations", json=inputs(example)).json()["evidence"]
    cf = client.post("/api/v1/counterfactuals", json=inputs(example, counterfactuals=example["counterfactuals"])).json()["evidence"]
    ks = client.post("/api/v1/keystone", json=inputs(example)).json()["evidence"]
    assert sim == cf == ks
    opt = client.post("/api/v1/optimizations", json=inputs(example, **example["optimization"])).json()["evidence"]
    assert [s for s in opt["subjects"] if s["subject_type"] != "INTERVENTION"] == sim["subjects"]
    assert sum(s["subject_type"] == "INTERVENTION" for s in opt["subjects"]) == 4


@pytest.mark.parametrize("mutate, status, code", [
    (lambda b: b["model"]["edges"].append(dict(b["model"]["edges"][0], id="E-CYCLE", source_id="HOSP", target_id="GRID")),
     422, "model_validation_error"),
    (lambda b: b["model"]["edges"][0].update(target_id="NOPE"), 422, "model_validation_error"),
    (lambda b: b["model"]["edges"][0].update(rule_type="XOR"), 422, "model_validation_error"),
    (lambda b: b["model"]["nodes"][0].pop("nominal_capacity_bp"), 422, "model_validation_error"),
    (lambda b: b["model"]["nodes"][0].update(initial_capacity_bp=10001), 422, "model_validation_error"),
    (lambda b: b["scenario"].update(horizon_steps=0), 422, "scenario_validation_error"),
    (lambda b: b["scenario"]["events"][0].update(start_step=0), 422, "scenario_validation_error"),
    (lambda b: b["evidence"]["claims"][0].update(status="VERIFIED"), 422, "evidence_validation_error"),
    (lambda b: b.update(unexpected=1), 422, "validation_error"),
    (lambda b: b.pop("scenario"), 422, "validation_error"),
])
def test_malformed_simulation_requests(client, example, mutate, status, code):
    body = copy.deepcopy(inputs(example))
    mutate(body)
    response = client.post("/api/v1/simulations", json=body)
    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == code and error["details"]


def test_verified_error_names_the_claim(client, example):
    body = copy.deepcopy(inputs(example))
    body["evidence"]["claims"][0]["status"] = "VERIFIED"
    (detail,) = client.post("/api/v1/simulations", json=body).json()["error"]["details"]
    assert detail["code"] == "verified_without_reference" and "claim 'C-FLOOD-DEPTH' (EVENT 'FLOOD-01')" in detail["message"]


def test_prohibited_counterfactual_and_invalid_budget(client, example):
    cf = client.post("/api/v1/counterfactuals", json=inputs(example, counterfactuals=[
        {"id": "X", "modifications": [{"op": "change_node", "node_id": "PUMP", "changes": {"backup_capacity_bp": 1}}]}]))
    assert cf.status_code == 422 and cf.json()["error"]["details"][0]["code"] == "unknown_modification"
    opt = client.post("/api/v1/optimizations", json=inputs(example, budget=-1, candidates=[]))
    assert opt.status_code == 422 and opt.json()["error"]["details"][0]["code"] == "invalid_budget"
    opt = client.post("/api/v1/optimizations", json=inputs(example, budget="lots", candidates=[]))
    assert opt.status_code == 422 and opt.json()["error"]["code"] == "validation_error"


def test_inconsistent_initial_state_is_422(client, example):
    body = copy.deepcopy(inputs(example))
    # WATER declared 6000 with full supply; HOSP declared 10000 but its CAPACITY_RATIO supply is 6000 at step 0,
    # so HOSP would drop at step 1 with no cause.
    next(n for n in body["model"]["nodes"] if n["id"] == "WATER")["initial_capacity_bp"] = 6000
    response = client.post("/api/v1/simulations", json=body)
    assert response.status_code == 422 and response.json()["error"]["code"] == "unexplained_transition"


def test_engine_exception_is_not_swallowed(app, example, monkeypatch):
    from fastapi.testclient import TestClient

    import engine

    def boom(*args, **kwargs):
        raise RuntimeError("injected engine defect")

    monkeypatch.setattr(engine, "analyze_run", boom)
    with TestClient(app, raise_server_exceptions=False) as c:
        response = c.post("/api/v1/simulations", json=inputs(example))
    assert response.status_code == 500 and response.json()["error"]["code"] == "internal_error"


def test_engine_unavailable_is_503_not_fake_success(client, example, monkeypatch):
    import importlib

    real = importlib.import_module

    def fail(name, *a, **k):
        if name == "engine":
            raise ImportError("engine missing (injected)")
        return real(name, *a, **k)

    monkeypatch.setattr(importlib, "import_module", fail)
    response = client.post("/api/v1/simulations", json=inputs(example))
    assert response.status_code == 503 and response.json()["error"]["code"] == "engine_unavailable"
    health = client.get("/api/health").json()
    assert health["status"] == "degraded" and health["engine"]["available"] is False


def test_openapi_lists_engine_routes(app):
    paths = set(app.openapi()["paths"])
    assert {"/api/v1/engine", "/api/v1/models/validate", "/api/v1/simulations", "/api/v1/metrics", "/api/v1/keystone",
            "/api/v1/counterfactuals", "/api/v1/optimizations", "/api/v1/evidence", "/api/v1/examples/flood-cascade"} <= paths
