"""INTERLOCK simulation engine.

Pure Python, standard library only. The engine must stay independent of the
backend (FastAPI), the frontend, any database and any LLM code: nothing in this
package may import those. The backend imports the engine, never the reverse.

Implemented so far (see SEMANTICS.md): the validated infrastructure model,
graph validation with deterministic topological ordering, dependency
evaluation D_i(t), and the simulation run: events and damage, backup,
repairs, effective capacity, operating states and causal records (M4-M6);
service-loss metrics (M7), keystone discovery (M8), counterfactual
comparison (M9), intervention optimization (M10) and evidence coverage and
sensitivity (M11).

Public interface:
    validate_model(data) -> DependencyGraph      parse_model + build_graph
    parse_model(data) -> InfrastructureModel     field-level validation
    build_graph(model) -> DependencyGraph        references, groups, composition, cycles, order
    topological_order(node_ids, edges)           Kahn's algorithm, min-heap by node ID
    evaluate_dependencies(graph, step, current, history) -> DependencyEvaluation
    evaluate_node(graph, node_id, step, current, history) -> NodeDependencyResult
    rule_and / rule_or / rule_weighted / rule_threshold / rule_capacity_ratio / compose_groups
    parse_scenario(data, graph) -> Scenario      horizon, events, repairs
    simulate(graph, scenario) -> SimulationResult    steps 0..T with snapshots and causal records
    run_simulation(model_data, scenario_data) -> SimulationResult
    canonical_json(result_or_data) -> str        §17.2 canonical serialization
    classify(capacity_bp, node), backup_transition(state, endurance, dependency_bp, threshold_bp)
    compute_service_metrics(graph, result) -> ServiceMetrics     §13 L(t), L_total, F(t), recovery
    analyze_run(graph, scenario) -> AnalyzedRun                   run + run_id, result_hash, metrics
    keystone_analysis(graph, scenario, node_ids=None) -> KeystoneReport     §16 K_i = L_i - L_baseline
    run_counterfactuals(model_data, scenario_data, counterfactuals) -> CounterfactualReport   §15
    compare_runs(baseline, counterfactual, counterfactual_id) -> CounterfactualComparison
    optimize_interventions(model_data, scenario_data, request) -> OptimizationReport   §14.1
    evidence_summary(graph, scenario, register=None, intervention_ids=()) -> EvidenceSummary   §20A
    evidence_sensitivity(graph, scenario, summary) -> list[dict]
    model_id(graph)
    run_id(graph, scenario), result_hash(result), canonical_model(graph), canonical_scenario(scenario)
Errors: ModelValidationError, ScenarioValidationError, EvaluationInputError,
AnalysisInputError, EvidenceValidationError and IncompatibleComparisonError (all carry `.issues`),
CycleError, UnexplainedTransitionError, KeystoneInvariantError.
"""

from typing import Any

from engine.errors import (
    AnalysisInputError,
    CycleError,
    EvidenceValidationError,
    IncompatibleComparisonError,
    KeystoneInvariantError,
    EvaluationInputError,
    ModelValidationError,
    ScenarioValidationError,
    ValidationIssue,
)
from engine.evaluation import (
    DependencyEvaluation,
    EdgeInput,
    GroupResult,
    NodeDependencyResult,
    evaluate_dependencies,
    evaluate_node,
)
from engine.graph import DependencyGraph, InputGroup, build_graph, topological_order
from engine.model import BP_MAX, Edge, EvidenceStatus, InfrastructureModel, Node, NodeKind, RuleType, parse_model
from engine.provenance import (
    BackupRecord,
    BackupState,
    CapacityStateChangeRecord,
    CausalRecord,
    DependencyChangeRecord,
    EventDamageRecord,
    ExplanationCode,
    OperatingState,
    RepairCompletedRecord,
    TransitionType,
)
from engine.scenario import DamageEvent, DamageMode, RepairAction, Scenario, parse_scenario
from engine.simulation import (
    RESULT_LABEL,
    NodeState,
    SimulationResult,
    StepSnapshot,
    UnexplainedTransitionError,
    backup_transition,
    canonical_json,
    classify,
    simulate,
)
from engine.identity import SEMANTICS_VERSION, canonical_model, canonical_scenario, model_id, result_hash, run_id
from engine.metrics import (
    SERVICE_KINDS,
    AnalyzedRun,
    ServiceMetrics,
    ServiceRecovery,
    StepServiceMetrics,
    analyze_run,
    compute_service_metrics,
)
from engine.keystone import KeystoneEntry, KeystoneReport, keystone_analysis, outage_scenario
from engine.counterfactual import (
    CounterfactualComparison,
    CounterfactualReport,
    StepComparison,
    compare_runs,
    run_counterfactuals,
)
from engine.optimization import MAX_CANDIDATES, Evaluation, OptimizationReport, optimize_interventions
from engine.evidence import EvidenceSummary, evidence_sensitivity, evidence_summary
from engine.examples import EXAMPLES, load_example
from engine.rules import compose_groups, rule_and, rule_capacity_ratio, rule_or, rule_threshold, rule_weighted

__version__ = "0.0.1"


def validate_model(data: Any) -> DependencyGraph:
    """Validate plain model data and return the ordered dependency graph."""
    return build_graph(parse_model(data))


def run_simulation(model_data: Any, scenario_data: Any) -> SimulationResult:
    """Validate model and scenario, then simulate."""
    graph = validate_model(model_data)
    return simulate(graph, parse_scenario(scenario_data, graph))


__all__ = [
    "BP_MAX", "CycleError", "DependencyEvaluation", "DependencyGraph", "Edge", "EdgeInput",
    "EvaluationInputError", "EvidenceStatus", "GroupResult", "InfrastructureModel", "InputGroup",
    "ModelValidationError", "Node", "NodeDependencyResult", "NodeKind", "RuleType", "ValidationIssue",
    "build_graph", "compose_groups", "evaluate_dependencies", "evaluate_node", "parse_model",
    "rule_and", "rule_capacity_ratio", "rule_or", "rule_threshold", "rule_weighted",
    "topological_order", "validate_model",
    "BackupRecord", "BackupState", "CapacityStateChangeRecord", "CausalRecord", "DamageEvent", "DamageMode",
    "DependencyChangeRecord", "EventDamageRecord", "ExplanationCode", "NodeState", "OperatingState",
    "RESULT_LABEL", "RepairAction", "RepairCompletedRecord", "Scenario", "ScenarioValidationError",
    "SimulationResult", "StepSnapshot", "TransitionType", "UnexplainedTransitionError",
    "backup_transition", "canonical_json", "classify", "parse_scenario", "run_simulation", "simulate",
    "AnalysisInputError", "AnalyzedRun", "CounterfactualComparison", "CounterfactualReport",
    "IncompatibleComparisonError", "KeystoneEntry", "KeystoneInvariantError", "KeystoneReport",
    "SEMANTICS_VERSION", "SERVICE_KINDS", "ServiceMetrics", "ServiceRecovery", "StepComparison",
    "StepServiceMetrics", "analyze_run", "canonical_model", "canonical_scenario", "compare_runs",
    "compute_service_metrics", "keystone_analysis", "outage_scenario", "result_hash", "run_counterfactuals",
    "run_id", "model_id", "MAX_CANDIDATES", "Evaluation", "OptimizationReport", "optimize_interventions",
    "EvidenceSummary", "EvidenceValidationError", "evidence_sensitivity", "evidence_summary",
    "EXAMPLES", "load_example",
]
