"""Service-loss and resilience metrics (SEMANTICS.md §13) — milestone 7.

Metrics are read from a completed SimulationResult only; nothing here changes
simulation state. All values are integers.

Definitions implemented:
- Service set S: every node of kind SERVICE or FACILITY (§13.1), zero-weight
  services included. SOURCE and ASSET nodes never contribute, whatever their
  service_weight (§13.6).
- L(t) = sum over i in S of w_i * (10000 - C_i(t)), in weight·bp units (§13.2).
- L_total = sum of L(t) for t = 1..T; step 0 is not counted (§13.3, §11).
- F(t) = number of i in S whose operating state is FAILED at t (§13.4).
- first_recovery_step(i): first t >= 1 with i OPERATIONAL after i was
  non-OPERATIONAL at an earlier step >= 1; null if that never happens (§13.5).
- full_recovery_step: first t >= 1 at which every i in S is OPERATIONAL after
  some i in S was non-OPERATIONAL at an earlier step >= 1; null otherwise.
  With an empty S it is always null (no service was ever non-OPERATIONAL).
- With an empty S, L(t) = 0 and F(t) = 0 at every step.
"""

from dataclasses import dataclass
from typing import Any

from engine.errors import AnalysisInputError, ValidationIssue
from engine.graph import DependencyGraph
from engine.model import BP_MAX, NodeKind
from engine.provenance import OperatingState
from engine.scenario import Scenario
from engine.identity import model_id as _model_id, result_hash as _result_hash, run_id as _run_id
from engine.simulation import RESULT_LABEL, SimulationResult, simulate

SERVICE_KINDS = (NodeKind.SERVICE, NodeKind.FACILITY)


@dataclass(frozen=True)
class StepServiceMetrics:
    step: int
    service_loss: int  # L(t), weight·bp
    cumulative_service_loss: int  # sum of L(1..t)
    failed_service_count: int  # F(t)
    failed_service_ids: tuple[str, ...]  # sorted


@dataclass(frozen=True)
class ServiceRecovery:
    node_id: str
    service_weight: int
    first_recovery_step: int | None


@dataclass(frozen=True)
class ServiceMetrics:
    horizon_steps: int
    service_node_ids: tuple[str, ...]  # S, sorted
    steps: tuple[StepServiceMetrics, ...]  # steps 1..T
    total_service_loss: int  # L_total
    services: tuple[ServiceRecovery, ...]  # sorted by node ID
    full_recovery_step: int | None

    def to_canonical(self) -> dict[str, Any]:
        return {
            "horizon_steps": self.horizon_steps,
            "service_node_ids": list(self.service_node_ids),
            "steps": [
                {"step": s.step, "service_loss": s.service_loss, "cumulative_service_loss": s.cumulative_service_loss,
                 "failed_service_count": s.failed_service_count, "failed_service_ids": list(s.failed_service_ids)}
                for s in self.steps
            ],
            "total_service_loss": self.total_service_loss,
            "services": [
                {"node_id": s.node_id, "service_weight": s.service_weight, "first_recovery_step": s.first_recovery_step}
                for s in self.services
            ],
            "full_recovery_step": self.full_recovery_step,
        }


def _check_result(graph: DependencyGraph, result: SimulationResult) -> None:
    issues = []
    if result.model_id != _model_id(graph):
        issues.append(ValidationIssue("result.model_id", "model_mismatch",
                                      f"result was produced by {result.model_id}, not by this model "
                                      f"({_model_id(graph)})"))
    expected = sorted(graph.nodes)
    if [s.step for s in result.steps] != list(range(result.horizon_steps + 1)):
        issues.append(ValidationIssue("result.steps", "incomplete_result",
                                      f"expected steps 0..{result.horizon_steps} in order"))
    for snapshot in result.steps:
        if issues:
            break
        if [state.node_id for state in snapshot.nodes] != expected:
            issues.append(ValidationIssue(f"result.steps[{snapshot.step}].nodes", "model_mismatch",
                                          "snapshot nodes do not match the model's nodes"))
            break
    if issues:
        raise AnalysisInputError(issues)


def compute_service_metrics(graph: DependencyGraph, result: SimulationResult) -> ServiceMetrics:
    """§13 metrics for a completed run of `graph`. Raises AnalysisInputError if the result does not fit the model."""
    _check_result(graph, result)
    services = sorted(node_id for node_id, node in graph.nodes.items() if node.kind in SERVICE_KINDS)
    weights = {node_id: graph.nodes[node_id].service_weight for node_id in services}

    steps, cumulative = [], 0
    first_recovery: dict[str, int | None] = {node_id: None for node_id in services}
    was_down = {node_id: False for node_id in services}
    any_down, full_recovery = False, None
    for snapshot in result.steps[1:]:
        states = {node_id: snapshot.node(node_id) for node_id in services}
        loss = sum(weights[i] * (BP_MAX - states[i].capacity_bp) for i in services)
        cumulative += loss
        failed = tuple(i for i in services if states[i].operating_state is OperatingState.FAILED)
        steps.append(StepServiceMetrics(snapshot.step, loss, cumulative, len(failed), failed))

        operational = {i: states[i].operating_state is OperatingState.OPERATIONAL for i in services}
        for i in services:
            if not operational[i]:
                was_down[i] = True
            elif was_down[i] and first_recovery[i] is None:
                first_recovery[i] = snapshot.step
        if not all(operational.values()):
            any_down = True
        elif any_down and full_recovery is None:
            full_recovery = snapshot.step

    return ServiceMetrics(
        horizon_steps=result.horizon_steps,
        service_node_ids=tuple(services),
        steps=tuple(steps),
        total_service_loss=cumulative,
        services=tuple(ServiceRecovery(i, weights[i], first_recovery[i]) for i in services),
        full_recovery_step=full_recovery,
    )


@dataclass(frozen=True)
class AnalyzedRun:
    """One simulation run with its identity and metrics. Every field is immutable or never mutated."""

    run_id: str
    result_hash: str
    graph: DependencyGraph
    scenario: Scenario
    result: SimulationResult
    metrics: ServiceMetrics

    def to_canonical(self) -> dict[str, Any]:
        return {
            "label": RESULT_LABEL,
            "run_id": self.run_id,
            "result_hash": self.result_hash,
            "metrics": self.metrics.to_canonical(),
        }


def analyze_run(graph: DependencyGraph, scenario: Scenario, interventions: Any = ()) -> AnalyzedRun:
    """Simulate, then compute metrics from the committed snapshots.

    `interventions` is the declared list of changes that produced (graph, scenario) from a baseline;
    it only enters the run_id (§17.3)."""
    result = simulate(graph, scenario)
    return AnalyzedRun(_run_id(graph, scenario, interventions), _result_hash(result), graph, scenario, result,
                       compute_service_metrics(graph, result))
