"""Request and response schemas for engine-backed /api/v1 routes.

Request bodies are validated structurally here (types, required fields, no
extra fields); the engine validates the content of the model, scenario and
evidence register and its errors are returned as 422 with per-issue details.
Response models mirror the engine's canonical output (engine/*.to_canonical);
every value comes from the engine.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", protected_namespaces=())


# ---- requests -------------------------------------------------------------------------------

class ModelRequest(_Strict):
    model: dict[str, Any]


class EngineInputs(_Strict):
    model: dict[str, Any]
    scenario: dict[str, Any]
    evidence: dict[str, Any] | None = Field(None, description="Optional evidence register (SEMANTICS.md §20A)")


class KeystoneRequest(EngineInputs):
    node_ids: list[str] | None = Field(None, description="Eligible nodes; all nodes when omitted")


class CounterfactualDefinition(_Strict):
    id: str
    modifications: list[dict[str, Any]]


class CounterfactualRequest(EngineInputs):
    counterfactuals: list[CounterfactualDefinition]


class OptimizationRequest(EngineInputs):
    budget: int
    candidates: list[dict[str, Any]]


class EvidenceRequest(EngineInputs):
    intervention_ids: list[str] = Field(default_factory=list)
    include_sensitivity: bool = False


# ---- responses ------------------------------------------------------------------------------

class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid", protected_namespaces=())


class EngineInfo(_Out):
    ready: bool
    engine_version: str
    semantics_version: str
    max_optimization_candidates: int
    self_check_run_id: str


class ModelValidationResponse(_Out):
    valid: Literal[True]
    model_id: str
    node_count: int
    edge_count: int
    evaluation_order: list[str]


class NodeState(_Out):
    node_id: str
    capacity_bp: int
    operating_state: str
    dependency_bp: int
    damage_level_bp: int
    base_capacity_bp: int
    backup_state: str
    backup_remaining_endurance_steps: int | None  # null when backup is DISABLED


class StepSnapshot(_Out):
    step: int
    nodes: list[NodeState]
    records: list[dict[str, Any]]  # causal records; fields depend on transition_type (SEMANTICS.md §12.2)


class SimulationResult(_Out):
    label: str
    model_id: str
    horizon_steps: int
    order: list[str]
    steps: list[StepSnapshot]


class ServiceStep(_Out):
    step: int
    service_loss: int
    cumulative_service_loss: int
    failed_service_count: int
    failed_service_ids: list[str]


class ServiceRecovery(_Out):
    node_id: str
    service_weight: int
    first_recovery_step: int | None


class ServiceMetrics(_Out):
    horizon_steps: int
    service_node_ids: list[str]
    steps: list[ServiceStep]
    total_service_loss: int
    services: list[ServiceRecovery]
    full_recovery_step: int | None


class EvidenceReference(_Out):
    source: str
    reference: str


class EvidenceGapRef(_Out):
    gap_id: str
    reason: str


class EvidenceSubject(_Out):
    subject_type: str
    subject_id: str
    information_origin: str
    declared_status: str | None
    claim_ids: list[str]
    claim_statuses: list[str]
    effective_status: str
    references: list[EvidenceReference]
    gaps: list[EvidenceGapRef]
    absence_confirmed: bool


class EvidenceCoverage(_Out):
    total_subjects: int
    verified: int
    assumed: int
    synthetic: int
    conflicting: int
    missing: int
    missing_by_reason: dict[str, int]


class Uncertainty(_Out):
    status: Literal["UNQUANTIFIED"]
    reason: str


class EvidenceSummary(_Out):
    subjects: list[EvidenceSubject]
    coverage: EvidenceCoverage
    results_depend_on_unverified_inputs: bool
    unverified_subjects: list[str]
    outcome_information_class: str
    missing_evidence_note: str
    uncertainty: Uncertainty


class SensitivityRow(_Out):
    subject_type: str
    subject_id: str
    effective_status: str
    method: str
    loss_change: int | None
    material: bool | None


class SimulationResponse(_Out):
    label: str
    run_id: str
    result_hash: str
    result: SimulationResult
    metrics: ServiceMetrics
    evidence: EvidenceSummary


class MetricsResponse(_Out):
    label: str
    run_id: str
    result_hash: str
    model_id: str
    metrics: ServiceMetrics
    evidence: EvidenceSummary


class OutageDefinition(_Out):
    damage_mode: str
    remaining_capacity_bp: int
    start_step: int
    duration_steps: int
    event_id_prefix: str
    event_type: str


class KeystoneEntry(_Out):
    rank: int
    node_id: str
    node_kind: str
    impact_score: int
    impact_class: Literal["NEGATIVE", "ZERO", "POSITIVE"]
    baseline_total_service_loss: int
    comparison_total_service_loss: int
    injected_event_id: str
    comparison_run_id: str
    comparison_result_hash: str


class KeystoneReport(_Out):
    label: str
    scope_note: str
    horizon_steps: int
    baseline_run_id: str
    baseline_result_hash: str
    baseline_total_service_loss: int
    outage_definition: OutageDefinition
    entries: list[KeystoneEntry]
    evidence: EvidenceSummary


class StepComparison(_Out):
    step: int
    baseline_service_loss: int
    counterfactual_service_loss: int
    avoided_service_loss: int
    baseline_failed_service_count: int
    counterfactual_failed_service_count: int
    avoided_failed_services: int


class CounterfactualComparison(_Out):
    counterfactual_id: str
    modifications: list[dict[str, Any]]
    baseline_run_id: str
    baseline_result_hash: str
    counterfactual_run_id: str
    counterfactual_result_hash: str
    baseline_total_service_loss: int
    counterfactual_total_service_loss: int
    avoided_service_loss: int
    absolute_service_loss_difference: int
    outcome: Literal["IMPROVED", "UNCHANGED", "WORSENED"]
    baseline_failed_service_steps: int
    counterfactual_failed_service_steps: int
    avoided_failed_service_steps: int
    baseline_final_failed_service_ids: list[str]
    counterfactual_final_failed_service_ids: list[str]
    baseline_full_recovery_step: int | None
    counterfactual_full_recovery_step: int | None
    steps: list[StepComparison]


class CounterfactualReport(_Out):
    label: str
    disclaimer: str
    horizon_steps: int
    baseline_run_id: str
    baseline_result_hash: str
    baseline_total_service_loss: int
    comparisons: list[CounterfactualComparison]
    evidence: EvidenceSummary


class OptimizationSide(_Out):
    run_id: str
    result_hash: str
    metrics: ServiceMetrics
    failed_service_steps: int


class RankedCombination(_Out):
    rank: int
    intervention_ids: list[str]
    total_cost: int
    total_service_loss: int
    failed_service_steps: int
    run_id: str


class OptimizationReport(_Out):
    label: str
    disclaimer: str
    objective: str
    tie_break: str
    status: Literal["NO_CANDIDATES", "NO_FEASIBLE_INTERVENTIONS", "NO_IMPROVEMENT", "IMPROVED"]
    budget: int
    candidate_count: int
    combinations_total: int
    combinations_evaluated: int
    combinations_over_budget: int
    combinations_conflicting: int
    selected: list[dict[str, Any]]
    total_cost: int
    budget_remaining: int
    baseline: OptimizationSide
    optimized: OptimizationSide
    avoided_service_loss: int
    avoided_failed_service_steps: int
    relative_improvement_bp: int | None
    ranking: list[RankedCombination]
    evidence: EvidenceSummary


class EvidenceResponse(_Out):
    label: str
    evidence: EvidenceSummary
    sensitivity: list[SensitivityRow] | None


class ExampleResponse(_Out):
    label: str
    description: str
    model: dict[str, Any]
    scenario: dict[str, Any]
    evidence: dict[str, Any]
    counterfactuals: list[dict[str, Any]]
    optimization: dict[str, Any]
