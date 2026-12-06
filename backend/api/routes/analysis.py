"""Engine-backed v1 resources. Handlers validate, call the engine, and serialise; nothing is computed here."""

from fastapi import APIRouter

from api.engine_bridge import call, engine, prepare
from api.engine_schemas import (
    CounterfactualReport,
    CounterfactualRequest,
    EngineInfo,
    EngineInputs,
    EvidenceRequest,
    EvidenceResponse,
    ExampleResponse,
    KeystoneReport,
    KeystoneRequest,
    MetricsResponse,
    ModelRequest,
    ModelValidationResponse,
    OptimizationReport,
    OptimizationRequest,
    SimulationResponse,
)

router = APIRouter()

_SELF_CHECK_MODEL = {"nodes": [{
    "id": "SELF-CHECK", "name": "Engine self-check node", "kind": "SERVICE", "nominal_capacity_bp": 10000,
    "initial_capacity_bp": 10000, "failure_threshold_bp": 1000, "operating_threshold_bp": 8000, "service_weight": 1,
    "backup_enabled": False, "backup_capacity_bp": 0, "backup_endurance_steps": 0, "backup_activation_threshold_bp": 0,
    "repairable": True, "evidence_status": "SYNTHETIC"}], "edges": []}


@router.get("/engine", response_model=EngineInfo, tags=["engine"])
def engine_readiness() -> EngineInfo:
    """Readiness: actually validates and simulates a one-node synthetic model through the engine."""
    eng = engine()
    graph = call("validate_model", _SELF_CHECK_MODEL)
    run = call("analyze_run", graph, call("parse_scenario", {"horizon_steps": 1, "events": [], "repairs": []}, graph))
    return EngineInfo(ready=run.metrics.total_service_loss == 0, engine_version=eng.__version__,
                      semantics_version=eng.SEMANTICS_VERSION, max_optimization_candidates=eng.MAX_CANDIDATES,
                      self_check_run_id=run.run_id)


@router.get("/examples/flood-cascade", response_model=ExampleResponse, tags=["engine"])
def flood_example() -> ExampleResponse:
    return ExampleResponse.model_validate(call("load_example", "flood_cascade"))


@router.post("/models/validate", response_model=ModelValidationResponse, tags=["engine"])
def validate_model(body: ModelRequest) -> ModelValidationResponse:
    graph = call("validate_model", body.model)
    return ModelValidationResponse(valid=True, model_id=call("model_id", graph), node_count=len(graph.nodes),
                                   edge_count=len(graph.model.edges), evaluation_order=list(graph.order))


@router.post("/simulations", response_model=SimulationResponse, tags=["engine"])
def run_simulation(body: EngineInputs) -> SimulationResponse:
    graph, scenario, evidence = prepare(body.model, body.scenario, body.evidence)
    run = call("analyze_run", graph, scenario)
    return SimulationResponse.model_validate({
        "label": run.result.label, "run_id": run.run_id, "result_hash": run.result_hash,
        "result": run.result.to_canonical(), "metrics": run.metrics.to_canonical(), "evidence": evidence.to_canonical()})


@router.post("/metrics", response_model=MetricsResponse, tags=["engine"])
def service_metrics(body: EngineInputs) -> MetricsResponse:
    graph, scenario, evidence = prepare(body.model, body.scenario, body.evidence)
    run = call("analyze_run", graph, scenario)
    return MetricsResponse.model_validate({
        "label": run.result.label, "run_id": run.run_id, "result_hash": run.result_hash,
        "model_id": run.result.model_id, "metrics": run.metrics.to_canonical(), "evidence": evidence.to_canonical()})


@router.post("/keystone", response_model=KeystoneReport, tags=["engine"])
def keystone(body: KeystoneRequest) -> KeystoneReport:
    graph, scenario, evidence = prepare(body.model, body.scenario, body.evidence)
    report = call("keystone_analysis", graph, scenario, body.node_ids)
    return KeystoneReport.model_validate({**report.to_canonical(), "evidence": evidence.to_canonical()})


@router.post("/counterfactuals", response_model=CounterfactualReport, tags=["engine"])
def counterfactuals(body: CounterfactualRequest) -> CounterfactualReport:
    _, _, evidence = prepare(body.model, body.scenario, body.evidence)
    report = call("run_counterfactuals", body.model, body.scenario, [cf.model_dump() for cf in body.counterfactuals])
    return CounterfactualReport.model_validate({**report.to_canonical(), "evidence": evidence.to_canonical()})


@router.post("/optimizations", response_model=OptimizationReport, tags=["engine"])
def optimizations(body: OptimizationRequest) -> OptimizationReport:
    ids = tuple(c["id"] for c in body.candidates if isinstance(c.get("id"), str))
    _, _, evidence = prepare(body.model, body.scenario, body.evidence, ids)
    report = call("optimize_interventions", body.model, body.scenario,
                  {"budget": body.budget, "candidates": body.candidates})
    return OptimizationReport.model_validate({**report.to_canonical(), "evidence": evidence.to_canonical()})


@router.post("/evidence", response_model=EvidenceResponse, tags=["engine"])
def evidence(body: EvidenceRequest) -> EvidenceResponse:
    graph, scenario, summary = prepare(body.model, body.scenario, body.evidence, tuple(body.intervention_ids))
    sensitivity = call("evidence_sensitivity", graph, scenario, summary) if body.include_sensitivity else None
    return EvidenceResponse.model_validate({"label": engine().RESULT_LABEL, "evidence": summary.to_canonical(),
                                            "sensitivity": sensitivity})
