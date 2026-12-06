"""Keystone infrastructure discovery (SEMANTICS.md §16) — milestone 8.

For each eligible node i the baseline scenario is copied and a controlled
outage is injected; K_i = L_i - L_baseline, with L the cumulative service loss
(§13.3) over the same horizon, model, service weights and semantics.

Outage definition (owner decision): one extra TEMPORARY damage event on i with
remaining_capacity_bp = 0, start_step = 1 and duration_steps = T, ID
"KEYSTONE-OUTAGE-{i}", event_type "KEYSTONE_OUTAGE". So B_i(t) = 0 and
C_i(t) = 0 for every t = 1..T: repairs never remove temporary effects (§10.1)
and backup never masks own damage (§8). Step 0 is the declared initial state,
unchanged. Downstream nodes see C_i(t) = 0 through their normal dependency
rules and delays. All other events and repairs are kept.

Eligibility: every node of the model, or an explicit non-empty list of known,
unique node IDs. Results are specific to this model and scenario.

Under the v1 rules a node outage cannot raise any capacity, so K_i >= 0. A
negative score is an invariant violation and raises KeystoneInvariantError;
it is never clamped. Scores are classified ZERO or POSITIVE.

Ranking: descending K_i, then ascending node ID; ranks are 1..n, one per node.
"""

from dataclasses import dataclass, replace
from typing import Any

from engine.errors import AnalysisInputError, KeystoneInvariantError, ValidationIssue
from engine.graph import DependencyGraph
from engine.metrics import AnalyzedRun, analyze_run
from engine.scenario import DamageEvent, DamageMode, Scenario
from engine.simulation import RESULT_LABEL

OUTAGE_EVENT_PREFIX = "KEYSTONE-OUTAGE-"
OUTAGE_EVENT_TYPE = "KEYSTONE_OUTAGE"
SCOPE_NOTE = ("Scenario-specific simulated impact for this model and scenario only; "
              "not a universal or real-world criticality ranking.")


@dataclass(frozen=True)
class KeystoneEntry:
    rank: int
    node_id: str
    node_kind: str
    impact_score: int  # K_i, weight·bp
    impact_class: str  # "POSITIVE" or "ZERO"
    baseline_total_service_loss: int
    comparison_total_service_loss: int
    injected_event_id: str
    comparison_run_id: str
    comparison_result_hash: str


@dataclass(frozen=True)
class KeystoneReport:
    label: str
    scope_note: str
    horizon_steps: int
    baseline_run_id: str
    baseline_result_hash: str
    baseline_total_service_loss: int
    entries: tuple[KeystoneEntry, ...]  # ranked

    def to_canonical(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "scope_note": self.scope_note,
            "horizon_steps": self.horizon_steps,
            "baseline_run_id": self.baseline_run_id,
            "baseline_result_hash": self.baseline_result_hash,
            "baseline_total_service_loss": self.baseline_total_service_loss,
            "outage_definition": {
                "damage_mode": DamageMode.TEMPORARY.value, "remaining_capacity_bp": 0, "start_step": 1,
                "duration_steps": self.horizon_steps, "event_id_prefix": OUTAGE_EVENT_PREFIX,
                "event_type": OUTAGE_EVENT_TYPE,
            },
            "entries": [entry.__dict__.copy() for entry in self.entries],
        }


def outage_scenario(scenario: Scenario, node_id: str) -> Scenario:
    """A new scenario: the baseline plus the outage event for `node_id`. The baseline is not changed."""
    event = DamageEvent(
        id=OUTAGE_EVENT_PREFIX + node_id, event_type=OUTAGE_EVENT_TYPE, start_step=1,
        duration_steps=scenario.horizon_steps, target_ids=(node_id,), remaining_capacity_bp=0,
        damage_mode=DamageMode.TEMPORARY,
    )
    events = tuple(sorted(scenario.events + (event,), key=lambda e: (e.start_step, e.id)))
    return replace(scenario, events=events)


def _eligible(graph: DependencyGraph, scenario: Scenario, node_ids: Any) -> list[str]:
    issues = []
    if node_ids is None:
        chosen = sorted(graph.nodes)
    elif not isinstance(node_ids, (list, tuple)) or not node_ids:
        raise AnalysisInputError([ValidationIssue("node_ids", "invalid_candidates",
                                                  "must be None (all nodes) or a non-empty list of node IDs")])
    else:
        chosen = []
        for node_id in node_ids:
            if not isinstance(node_id, str) or node_id not in graph.nodes:
                issues.append(ValidationIssue("node_ids", "unknown_reference", f"no node with ID {node_id!r}"))
            elif node_id in chosen:
                issues.append(ValidationIssue("node_ids", "duplicate_id", f"node {node_id!r} is listed more than once"))
            else:
                chosen.append(node_id)
    existing = {event.id for event in scenario.events}
    for node_id in chosen:
        if OUTAGE_EVENT_PREFIX + node_id in existing:
            issues.append(ValidationIssue(f"scenario.events[{OUTAGE_EVENT_PREFIX + node_id}]", "reserved_id",
                                          "event ID is reserved for the keystone outage of node " + repr(node_id)))
    if issues:
        raise AnalysisInputError(issues)
    return sorted(chosen)


def keystone_analysis(graph: DependencyGraph, scenario: Scenario, node_ids: Any = None) -> KeystoneReport:
    """Rank nodes by simulated outage impact for this model and scenario."""
    candidates = _eligible(graph, scenario, node_ids)
    baseline: AnalyzedRun = analyze_run(graph, scenario)
    base_loss = baseline.metrics.total_service_loss
    scored = []
    for node_id in candidates:
        run = analyze_run(graph, outage_scenario(scenario, node_id))
        score = run.metrics.total_service_loss - base_loss
        if score < 0:
            raise KeystoneInvariantError(
                f"outage of {node_id!r} lowered cumulative service loss ({run.metrics.total_service_loss} < "
                f"{base_loss}); v1 semantics guarantee K_i >= 0, so this indicates an engine defect")
        scored.append((score, node_id, run))
    scored.sort(key=lambda item: (-item[0], item[1]))
    entries = tuple(
        KeystoneEntry(
            rank=rank, node_id=node_id, node_kind=graph.nodes[node_id].kind.value, impact_score=score,
            impact_class="POSITIVE" if score > 0 else "ZERO", baseline_total_service_loss=base_loss,
            comparison_total_service_loss=run.metrics.total_service_loss,
            injected_event_id=OUTAGE_EVENT_PREFIX + node_id, comparison_run_id=run.run_id,
            comparison_result_hash=run.result_hash,
        )
        for rank, (score, node_id, run) in enumerate(scored, start=1)
    )
    return KeystoneReport(RESULT_LABEL, SCOPE_NOTE, scenario.horizon_steps, baseline.run_id,
                          baseline.result_hash, base_loss, entries)
