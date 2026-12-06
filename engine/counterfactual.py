"""Model-based counterfactual analysis (SEMANTICS.md §15) — milestone 9.

A counterfactual is the baseline model and scenario with an explicit, ordered
list of modifications. Supported modifications (only fields and actions the
v1 engine already simulates):

    {"op": "add_event", "event": {complete damage event, §9}}
    {"op": "remove_event", "event_id": ID}
    {"op": "change_event", "event_id": ID, "changes": {start_step | duration_steps | remaining_capacity_bp}}
    {"op": "add_repair", "repair": {complete repair action, §10}}
    {"op": "remove_repair", "repair_id": ID}
    {"op": "change_repair", "repair_id": ID, "changes": {start_step | duration_steps | restoration_capacity_bp}}
    {"op": "change_backup_endurance", "node_id": ID, "backup_endurance_steps": N}  (backup_enabled nodes only)

Nothing else may change: no new backups, no backup capacity or threshold
changes, no dependency, node, service-definition or horizon changes.
Modifications are applied in order to deep copies of the baseline input data,
then the result passes full engine validation and is run by the same engine
and §13 metrics. The baseline input data, scenario, snapshots and records are
never mutated.

Comparison (ΔL = L_b - L_c, §15): positive avoided loss means the
counterfactual performed better. Runs are comparable only with identical
horizon and identical model except backup_endurance_steps (hence identical
graph, initial capacities and service definitions); anything else raises
IncompatibleComparisonError. Results are model-based and do not show what
would have happened in the real world.
"""

import copy
import json
from dataclasses import dataclass
from typing import Any

from engine.errors import (
    AnalysisInputError,
    IncompatibleComparisonError,
    ModelValidationError,
    ScenarioValidationError,
    ValidationIssue,
)
from engine.graph import build_graph
from engine.identity import canonical_model
from engine.metrics import AnalyzedRun, analyze_run
from engine.model import parse_model
from engine.scenario import parse_scenario
from engine.simulation import RESULT_LABEL, canonical_json

DISCLAIMER = ("Model-based counterfactual: compares simulated outcomes of declared inputs only; "
              "it does not show what would have happened in the real world.")

EVENT_FIELDS = ("start_step", "duration_steps", "remaining_capacity_bp")
REPAIR_FIELDS = ("start_step", "duration_steps", "restoration_capacity_bp")
OPS = {
    "add_event": ("event",),
    "remove_event": ("event_id",),
    "change_event": ("event_id", "changes"),
    "add_repair": ("repair",),
    "remove_repair": ("repair_id",),
    "change_repair": ("repair_id", "changes"),
    "change_backup_endurance": ("node_id", "backup_endurance_steps"),
}
_MAY_DIFFER = ("backup_endurance_steps",)


@dataclass(frozen=True)
class StepComparison:
    step: int
    baseline_service_loss: int
    counterfactual_service_loss: int
    avoided_service_loss: int  # baseline - counterfactual
    baseline_failed_service_count: int
    counterfactual_failed_service_count: int
    avoided_failed_services: int  # baseline - counterfactual


@dataclass(frozen=True)
class CounterfactualComparison:
    counterfactual_id: str
    modifications_json: str  # canonical JSON of the declared modifications, in applied order
    baseline_run_id: str
    baseline_result_hash: str
    counterfactual_run_id: str
    counterfactual_result_hash: str
    baseline_total_service_loss: int
    counterfactual_total_service_loss: int
    avoided_service_loss: int  # ΔL = L_b - L_c
    absolute_service_loss_difference: int  # |ΔL|
    outcome: str  # IMPROVED (ΔL > 0), UNCHANGED (ΔL = 0), WORSENED (ΔL < 0)
    baseline_failed_service_steps: int  # sum of F(t), t = 1..T
    counterfactual_failed_service_steps: int
    avoided_failed_service_steps: int
    baseline_final_failed_service_ids: tuple[str, ...]
    counterfactual_final_failed_service_ids: tuple[str, ...]
    baseline_full_recovery_step: int | None
    counterfactual_full_recovery_step: int | None
    steps: tuple[StepComparison, ...]

    def to_canonical(self) -> dict[str, Any]:
        out = {k: v for k, v in self.__dict__.items() if k not in ("modifications_json", "steps")}
        out["modifications"] = json.loads(self.modifications_json)
        out["baseline_final_failed_service_ids"] = list(self.baseline_final_failed_service_ids)
        out["counterfactual_final_failed_service_ids"] = list(self.counterfactual_final_failed_service_ids)
        out["steps"] = [s.__dict__.copy() for s in self.steps]
        return out


@dataclass(frozen=True)
class CounterfactualReport:
    label: str
    disclaimer: str
    horizon_steps: int
    baseline_run_id: str
    baseline_result_hash: str
    baseline_total_service_loss: int
    comparisons: tuple[CounterfactualComparison, ...]  # sorted by counterfactual ID

    def to_canonical(self) -> dict[str, Any]:
        return {
            "label": self.label, "disclaimer": self.disclaimer, "horizon_steps": self.horizon_steps,
            "baseline_run_id": self.baseline_run_id, "baseline_result_hash": self.baseline_result_hash,
            "baseline_total_service_loss": self.baseline_total_service_loss,
            "comparisons": [c.to_canonical() for c in self.comparisons],
        }


def _check_compatible(baseline: AnalyzedRun, counterfactual: AnalyzedRun) -> None:
    issues = []
    if baseline.scenario.horizon_steps != counterfactual.scenario.horizon_steps:
        issues.append(ValidationIssue("scenario.horizon_steps", "horizon_mismatch",
                                      f"baseline horizon {baseline.scenario.horizon_steps} != counterfactual "
                                      f"horizon {counterfactual.scenario.horizon_steps}"))
    base, other = canonical_model(baseline.graph), canonical_model(counterfactual.graph)
    base_nodes = {n["id"]: n for n in base["nodes"]}
    other_nodes = {n["id"]: n for n in other["nodes"]}
    if sorted(base_nodes) != sorted(other_nodes):
        issues.append(ValidationIssue("model.nodes", "model_mismatch", "node IDs differ"))
    else:
        for node_id in sorted(base_nodes):
            for key in sorted(base_nodes[node_id]):
                if key in _MAY_DIFFER or base_nodes[node_id][key] == other_nodes[node_id][key]:
                    continue
                code = "service_definition_mismatch" if key in ("kind", "service_weight") else "model_mismatch"
                issues.append(ValidationIssue(f"model.nodes[{node_id}].{key}", code,
                                              "differs between baseline and counterfactual"))
    if base["edges"] != other["edges"]:
        issues.append(ValidationIssue("model.edges", "model_mismatch", "edges differ"))
    if issues:
        raise IncompatibleComparisonError(issues)


def compare_runs(baseline: AnalyzedRun, counterfactual: AnalyzedRun, counterfactual_id: str,
                 modifications_json: str = "[]") -> CounterfactualComparison:
    """Compare two analyzed runs. Raises IncompatibleComparisonError if they are not comparable."""
    _check_compatible(baseline, counterfactual)
    b, c = baseline.metrics, counterfactual.metrics
    avoided = b.total_service_loss - c.total_service_loss
    steps = tuple(
        StepComparison(bs.step, bs.service_loss, cs.service_loss, bs.service_loss - cs.service_loss,
                       bs.failed_service_count, cs.failed_service_count,
                       bs.failed_service_count - cs.failed_service_count)
        for bs, cs in zip(b.steps, c.steps)
    )
    b_failed = sum(s.failed_service_count for s in b.steps)
    c_failed = sum(s.failed_service_count for s in c.steps)
    return CounterfactualComparison(
        counterfactual_id=counterfactual_id, modifications_json=modifications_json,
        baseline_run_id=baseline.run_id, baseline_result_hash=baseline.result_hash,
        counterfactual_run_id=counterfactual.run_id, counterfactual_result_hash=counterfactual.result_hash,
        baseline_total_service_loss=b.total_service_loss, counterfactual_total_service_loss=c.total_service_loss,
        avoided_service_loss=avoided, absolute_service_loss_difference=abs(avoided),
        outcome="IMPROVED" if avoided > 0 else "WORSENED" if avoided < 0 else "UNCHANGED",
        baseline_failed_service_steps=b_failed, counterfactual_failed_service_steps=c_failed,
        avoided_failed_service_steps=b_failed - c_failed,
        baseline_final_failed_service_ids=b.steps[-1].failed_service_ids if b.steps else (),
        counterfactual_final_failed_service_ids=c.steps[-1].failed_service_ids if c.steps else (),
        baseline_full_recovery_step=b.full_recovery_step,
        counterfactual_full_recovery_step=c.full_recovery_step,
        steps=steps,
    )


def _find(items: Any, item_id: Any) -> dict | None:
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and item.get("id") == item_id:
                return item
    return None


def _apply(model: dict, scenario: dict, index: int, mod: Any, path: str, issues: list) -> None:
    here = f"{path}.modifications[{index}]"
    if not isinstance(mod, dict) or mod.get("op") not in OPS:
        issues.append(ValidationIssue(here, "unknown_modification",
                                      "must be an object whose op is one of " + ", ".join(sorted(OPS))))
        return
    op = mod["op"]
    expected = {"op", *OPS[op]}
    if set(mod) != expected:
        issues.append(ValidationIssue(here, "invalid_fields", f"{op} needs exactly the fields {sorted(expected)}"))
        return

    def changes(allowed):
        value = mod["changes"]
        if not isinstance(value, dict) or not value or not set(value) <= set(allowed):
            issues.append(ValidationIssue(f"{here}.changes", "invalid_changes",
                                          f"must be a non-empty object with fields from {list(allowed)}"))
            return None
        return value

    if op == "add_event":
        if not isinstance(scenario.get("events"), list):
            issues.append(ValidationIssue(here, "invalid_scenario", "scenario.events must be a list"))
        else:
            scenario["events"].append(copy.deepcopy(mod["event"]))
    elif op in ("remove_event", "change_event"):
        event = _find(scenario.get("events"), mod["event_id"])
        if event is None:
            issues.append(ValidationIssue(f"{here}.event_id", "unknown_reference", f"no event with ID {mod['event_id']!r}"))
        elif op == "remove_event":
            scenario["events"].remove(event)
        elif (value := changes(EVENT_FIELDS)) is not None:
            for key, item in value.items():
                if key == "remaining_capacity_bp":
                    if not isinstance(event.get("damage_effect"), dict):
                        issues.append(ValidationIssue(f"{here}.changes", "invalid_event", "event has no damage_effect"))
                        continue
                    event["damage_effect"]["remaining_capacity_bp"] = item
                else:
                    event[key] = item
    elif op in ("remove_repair", "change_repair"):
        repair = _find(scenario.get("repairs"), mod["repair_id"])
        if repair is None:
            issues.append(ValidationIssue(f"{here}.repair_id", "unknown_reference", f"no repair with ID {mod['repair_id']!r}"))
        elif op == "remove_repair":
            scenario["repairs"].remove(repair)
        elif (value := changes(REPAIR_FIELDS)) is not None:
            repair.update(value)
    elif op == "add_repair":
        if not isinstance(scenario.get("repairs"), list):
            issues.append(ValidationIssue(here, "invalid_scenario", "scenario.repairs must be a list"))
        else:
            scenario["repairs"].append(copy.deepcopy(mod["repair"]))
    else:  # change_backup_endurance
        node = _find(model.get("nodes"), mod["node_id"])
        if node is None:
            issues.append(ValidationIssue(f"{here}.node_id", "unknown_reference", f"no node with ID {mod['node_id']!r}"))
        elif node.get("backup_enabled") is not True:
            issues.append(ValidationIssue(f"{here}.node_id", "backup_not_enabled",
                                          f"node {mod['node_id']!r} has no enabled backup; v1 cannot add one"))
        else:
            node["backup_endurance_steps"] = mod["backup_endurance_steps"]


def _prefixed(error: Exception, path: str) -> list[ValidationIssue]:
    return [ValidationIssue(f"{path}.{issue.path}", issue.code, issue.message) for issue in error.issues]


def _parse_counterfactuals(data: Any) -> list[tuple[str, list]]:
    if not isinstance(data, (list, tuple)) or not data:
        raise AnalysisInputError([ValidationIssue("counterfactuals", "invalid_counterfactuals",
                                                  "must be a non-empty list")])
    issues, parsed, seen = [], [], set()
    for index, item in enumerate(data):
        path = f"counterfactuals[{index}]"
        if not isinstance(item, dict) or set(item) != {"id", "modifications"}:
            issues.append(ValidationIssue(path, "invalid_fields", "needs exactly the fields ['id', 'modifications']"))
            continue
        cf_id, mods = item["id"], item["modifications"]
        if not isinstance(cf_id, str) or not cf_id.strip():
            issues.append(ValidationIssue(f"{path}.id", "invalid_id", "must be a non-empty string"))
            continue
        if cf_id in seen:
            issues.append(ValidationIssue(f"{path}.id", "duplicate_id", f"counterfactual ID {cf_id!r} is used more than once"))
            continue
        seen.add(cf_id)
        if not isinstance(mods, (list, tuple)):
            issues.append(ValidationIssue(f"counterfactuals[{cf_id}].modifications", "not_list", "must be a list"))
            continue
        parsed.append((cf_id, list(mods)))
    if issues:
        raise AnalysisInputError(issues)
    return parsed


def build_variant(model_data: Any, scenario_data: Any, mods: list, path: str) -> tuple[Any, Any, str]:
    """Apply modifications to copies of validated baseline data and re-validate.

    Returns (graph, scenario, canonical modifications JSON); raises AnalysisInputError with paths under `path`."""
    issues: list[ValidationIssue] = []
    model, scenario = copy.deepcopy(model_data), copy.deepcopy(scenario_data)
    for index, mod in enumerate(mods):
        _apply(model, scenario, index, mod, path, issues)
    if issues:
        raise AnalysisInputError(issues)
    try:
        graph = build_graph(parse_model(model))
    except ModelValidationError as error:
        raise AnalysisInputError(_prefixed(error, f"{path}.model")) from None
    try:
        variant = parse_scenario(scenario, graph)
    except ScenarioValidationError as error:
        raise AnalysisInputError(_prefixed(error, f"{path}.scenario")) from None
    try:
        mods_json = canonical_json(copy.deepcopy(mods))
    except (TypeError, ValueError) as error:
        raise AnalysisInputError([ValidationIssue(f"{path}.modifications", "not_canonical", str(error))]) from None
    return graph, variant, mods_json


def run_counterfactuals(model_data: Any, scenario_data: Any, counterfactuals: Any) -> CounterfactualReport:
    """Validate and run the baseline and every counterfactual; return comparisons sorted by counterfactual ID.

    Raises ModelValidationError / ScenarioValidationError for an invalid baseline, AnalysisInputError for
    invalid counterfactual definitions (paths prefixed counterfactuals[ID]) and IncompatibleComparisonError."""
    model_copy, scenario_copy = copy.deepcopy(model_data), copy.deepcopy(scenario_data)
    graph = build_graph(parse_model(model_copy))
    baseline = analyze_run(graph, parse_scenario(scenario_copy, graph))
    definitions = _parse_counterfactuals(counterfactuals)

    issues, runs = [], []
    for cf_id, mods in definitions:
        try:
            cf_graph, cf_scenario, mods_json = build_variant(model_copy, scenario_copy, mods, f"counterfactuals[{cf_id}]")
        except AnalysisInputError as error:
            issues.extend(error.issues)
            continue
        runs.append((cf_id, mods_json, analyze_run(cf_graph, cf_scenario, json.loads(mods_json))))
    if issues:
        raise AnalysisInputError(issues)

    comparisons = tuple(compare_runs(baseline, run, cf_id, mods_json)
                        for cf_id, mods_json, run in sorted(runs, key=lambda item: item[0]))
    return CounterfactualReport(RESULT_LABEL, DISCLAIMER, baseline.scenario.horizon_steps, baseline.run_id,
                                baseline.result_hash, baseline.metrics.total_service_loss, comparisons)
