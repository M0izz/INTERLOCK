// Hand-written mirrors of backend/api/engine_schemas.py response models. Keep both in sync.

export type Json = Record<string, unknown>;

export interface HealthResponse {
  status: "ok" | "degraded";
  api: { status: "ok"; version: string };
  engine: { available: boolean; version: string | null; error: string | null };
}

export interface EngineInfo {
  ready: boolean;
  engine_version: string;
  semantics_version: string;
  max_optimization_candidates: number;
  self_check_run_id: string;
}

export interface ExampleResponse {
  label: string;
  description: string;
  model: Json;
  scenario: Json;
  evidence: Json;
  counterfactuals: Json[];
  optimization: Json;
}

export interface ModelValidationResponse {
  valid: true;
  model_id: string;
  node_count: number;
  edge_count: number;
  evaluation_order: string[];
}

export interface NodeState {
  node_id: string;
  capacity_bp: number;
  operating_state: string;
  dependency_bp: number;
  damage_level_bp: number;
  base_capacity_bp: number;
  backup_state: string;
  backup_remaining_endurance_steps: number | null;
}

export interface CausalRecord {
  record_id: string;
  step: number;
  node_id: string;
  transition_type: string;
  explanation_code: string;
  parent_record_ids: string[];
  triggering_event_ids: string[];
  dependency_edge_ids: string[];
  [field: string]: unknown;
}

export interface StepSnapshot {
  step: number;
  nodes: NodeState[];
  records: CausalRecord[];
}

export interface SimulationResult {
  label: string;
  model_id: string;
  horizon_steps: number;
  order: string[];
  steps: StepSnapshot[];
}

export interface ServiceStep {
  step: number;
  service_loss: number;
  cumulative_service_loss: number;
  failed_service_count: number;
  failed_service_ids: string[];
}

export interface ServiceMetrics {
  horizon_steps: number;
  service_node_ids: string[];
  steps: ServiceStep[];
  total_service_loss: number;
  services: { node_id: string; service_weight: number; first_recovery_step: number | null }[];
  full_recovery_step: number | null;
}

export interface EvidenceSubject {
  subject_type: string;
  subject_id: string;
  information_origin: string;
  declared_status: string | null;
  claim_ids: string[];
  claim_statuses: string[];
  effective_status: string;
  references: { source: string; reference: string }[];
  gaps: { gap_id: string; reason: string }[];
  absence_confirmed: boolean;
}

export interface EvidenceSummary {
  subjects: EvidenceSubject[];
  coverage: {
    total_subjects: number;
    verified: number;
    assumed: number;
    synthetic: number;
    conflicting: number;
    missing: number;
    missing_by_reason: Record<string, number>;
  };
  results_depend_on_unverified_inputs: boolean;
  unverified_subjects: string[];
  outcome_information_class: string;
  missing_evidence_note: string;
  uncertainty: { status: "UNQUANTIFIED"; reason: string };
}

export interface SensitivityRow {
  subject_type: string;
  subject_id: string;
  effective_status: string;
  method: string;
  loss_change: number | null;
  material: boolean | null;
}

export interface SimulationResponse {
  label: string;
  run_id: string;
  result_hash: string;
  result: SimulationResult;
  metrics: ServiceMetrics;
  evidence: EvidenceSummary;
}

export interface KeystoneEntry {
  rank: number;
  node_id: string;
  node_kind: string;
  impact_score: number;
  impact_class: "NEGATIVE" | "ZERO" | "POSITIVE";
  baseline_total_service_loss: number;
  comparison_total_service_loss: number;
  injected_event_id: string;
  comparison_run_id: string;
  comparison_result_hash: string;
}

export interface KeystoneReport {
  label: string;
  scope_note: string;
  horizon_steps: number;
  baseline_run_id: string;
  baseline_result_hash: string;
  baseline_total_service_loss: number;
  outage_definition: Json;
  entries: KeystoneEntry[];
  evidence: EvidenceSummary;
}

export interface StepComparison {
  step: number;
  baseline_service_loss: number;
  counterfactual_service_loss: number;
  avoided_service_loss: number;
  baseline_failed_service_count: number;
  counterfactual_failed_service_count: number;
  avoided_failed_services: number;
}

export interface CounterfactualComparison {
  counterfactual_id: string;
  modifications: Json[];
  baseline_run_id: string;
  baseline_result_hash: string;
  counterfactual_run_id: string;
  counterfactual_result_hash: string;
  baseline_total_service_loss: number;
  counterfactual_total_service_loss: number;
  avoided_service_loss: number;
  absolute_service_loss_difference: number;
  outcome: "IMPROVED" | "UNCHANGED" | "WORSENED";
  baseline_failed_service_steps: number;
  counterfactual_failed_service_steps: number;
  avoided_failed_service_steps: number;
  baseline_final_failed_service_ids: string[];
  counterfactual_final_failed_service_ids: string[];
  baseline_full_recovery_step: number | null;
  counterfactual_full_recovery_step: number | null;
  steps: StepComparison[];
}

export interface CounterfactualReport {
  label: string;
  disclaimer: string;
  horizon_steps: number;
  baseline_run_id: string;
  baseline_result_hash: string;
  baseline_total_service_loss: number;
  comparisons: CounterfactualComparison[];
  evidence: EvidenceSummary;
}

export interface OptimizationSide {
  run_id: string;
  result_hash: string;
  metrics: ServiceMetrics;
  failed_service_steps: number;
}

export interface OptimizationReport {
  label: string;
  disclaimer: string;
  objective: string;
  tie_break: string;
  status: "NO_CANDIDATES" | "NO_FEASIBLE_INTERVENTIONS" | "NO_IMPROVEMENT" | "IMPROVED";
  budget: number;
  candidate_count: number;
  combinations_total: number;
  combinations_evaluated: number;
  combinations_over_budget: number;
  combinations_conflicting: number;
  selected: Json[];
  total_cost: number;
  budget_remaining: number;
  baseline: OptimizationSide;
  optimized: OptimizationSide;
  avoided_service_loss: number;
  avoided_failed_service_steps: number;
  relative_improvement_bp: number | null;
  ranking: {
    rank: number;
    intervention_ids: string[];
    total_cost: number;
    total_service_loss: number;
    failed_service_steps: number;
    run_id: string;
  }[];
  evidence: EvidenceSummary;
}

export interface EvidenceResponse {
  label: string;
  evidence: EvidenceSummary;
  sensitivity: SensitivityRow[] | null;
}
