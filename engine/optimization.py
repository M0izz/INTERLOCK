"""Intervention optimization (SEMANTICS.md §14.1) — milestone 10.

Exhaustive search over every subset of at most MAX_CANDIDATES declared
candidate interventions. Every feasible subset is run through the
deterministic engine (counterfactual.build_variant + analyze_run); no outcome
is estimated.

Candidates (strict fields; cost is an integer >= 0 in minor units, §3.3):
    {"id", "type": "REPAIR", "cost", "target_id", "start_step", "duration_steps", "restoration_capacity_bp"}
        -> adds the repair action {id, target_id, start_step, duration_steps, restoration_capacity_bp, cost} (§10)
    {"id", "type": "BACKUP_ENDURANCE_EXTENSION", "cost", "node_id", "backup_endurance_steps"}
        -> sets backup_endurance_steps on an existing backup-enabled node; must exceed the current value

Feasibility: total cost <= budget, and at most one endurance extension per node
(two would set the same parameter: "conflicting"). The empty subset is always
feasible and equals the baseline.

Objective (owner decision), compared lexicographically, lowest first:
    1. total service loss L_total (§13.3)
    2. failed-service steps, sum of F(t) for t = 1..T (§13.4)
    3. total cost
    4. number of interventions
    5. sorted intervention IDs (Unicode code point order)
Relative improvement is floor(avoided_loss * 10000 / L_baseline) in bp, and
null when L_baseline = 0 (undefined).
"""

import copy
from dataclasses import dataclass, replace
from typing import Any

from engine.counterfactual import build_variant
from engine.errors import AnalysisInputError, ValidationIssue
from engine.graph import build_graph
from engine.metrics import AnalyzedRun, analyze_run, compute_service_metrics
from engine.simulation import simulate
from engine.model import parse_model
from engine.scenario import parse_scenario
from engine.simulation import RESULT_LABEL

MAX_CANDIDATES = 12  # 2^12 = 4096 simulations: exhaustive and still fast for small synthetic models
RANKING_SIZE = 10
OBJECTIVE = ("minimise total service loss, then failed-service steps (sum of F(t), t = 1..T); "
             "each combination is simulated by the engine")
TIE_BREAK = "equal objective: lower total cost, then fewer interventions, then sorted intervention IDs"
DISCLAIMER = ("Optimal only among the declared candidates, budget and this synthetic model; "
              "not a real-world recommendation.")
FIELDS = {
    "REPAIR": {"id", "type", "cost", "target_id", "start_step", "duration_steps", "restoration_capacity_bp"},
    "BACKUP_ENDURANCE_EXTENSION": {"id", "type", "cost", "node_id", "backup_endurance_steps"},
}


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass(frozen=True)
class Evaluation:
    intervention_ids: tuple[str, ...]
    total_cost: int
    total_service_loss: int
    failed_service_steps: int
    run_id: str  # run identity of this combination (§17.3)


@dataclass(frozen=True)
class OptimizationReport:
    label: str
    disclaimer: str
    objective: str
    tie_break: str
    status: str  # NO_CANDIDATES | NO_FEASIBLE_INTERVENTIONS | NO_IMPROVEMENT | IMPROVED
    budget: int
    candidate_count: int
    combinations_total: int
    combinations_evaluated: int  # feasible subsets actually simulated, including the empty one
    combinations_over_budget: int
    combinations_conflicting: int
    selected: tuple[dict, ...]  # candidate definitions, sorted by ID (copies)
    total_cost: int
    budget_remaining: int
    baseline: AnalyzedRun
    optimized: AnalyzedRun
    avoided_service_loss: int
    avoided_failed_service_steps: int
    relative_improvement_bp: int | None
    ranking: tuple[Evaluation, ...]

    def to_canonical(self) -> dict[str, Any]:
        def side(run: AnalyzedRun) -> dict:
            return {"run_id": run.run_id, "result_hash": run.result_hash, "metrics": run.metrics.to_canonical(),
                    "failed_service_steps": _failed_steps(run)}

        return {
            "label": self.label, "disclaimer": self.disclaimer, "objective": self.objective,
            "tie_break": self.tie_break, "status": self.status, "budget": self.budget,
            "candidate_count": self.candidate_count, "combinations_total": self.combinations_total,
            "combinations_evaluated": self.combinations_evaluated,
            "combinations_over_budget": self.combinations_over_budget,
            "combinations_conflicting": self.combinations_conflicting,
            "selected": [copy.deepcopy(c) for c in self.selected], "total_cost": self.total_cost,
            "budget_remaining": self.budget_remaining, "baseline": side(self.baseline),
            "optimized": side(self.optimized), "avoided_service_loss": self.avoided_service_loss,
            "avoided_failed_service_steps": self.avoided_failed_service_steps,
            "relative_improvement_bp": self.relative_improvement_bp,
            "ranking": [
                {"rank": rank, "intervention_ids": list(e.intervention_ids), "total_cost": e.total_cost,
                 "total_service_loss": e.total_service_loss, "failed_service_steps": e.failed_service_steps,
                 "run_id": e.run_id}
                for rank, e in enumerate(self.ranking, start=1)
            ],
        }


def _failed_steps(run: AnalyzedRun) -> int:
    return sum(step.failed_service_count for step in run.metrics.steps)


def _modification(candidate: dict) -> dict:
    if candidate["type"] == "REPAIR":
        repair = {k: candidate[k] for k in ("id", "target_id", "start_step", "duration_steps",
                                             "restoration_capacity_bp", "cost")}
        return {"op": "add_repair", "repair": repair}
    return {"op": "change_backup_endurance", "node_id": candidate["node_id"],
            "backup_endurance_steps": candidate["backup_endurance_steps"]}


def _parse_request(request: Any, model: dict, scenario: dict) -> tuple[int, list[dict]]:
    if not isinstance(request, dict) or set(request) != {"budget", "candidates"}:
        raise AnalysisInputError([ValidationIssue("optimization", "invalid_fields",
                                                  "needs exactly the fields ['budget', 'candidates']")])
    issues = []
    budget, candidates = request["budget"], request["candidates"]
    if not _is_int(budget) or budget < 0:
        issues.append(ValidationIssue("optimization.budget", "invalid_budget", "must be an integer >= 0 (minor units)"))
    if not isinstance(candidates, list):
        issues.append(ValidationIssue("optimization.candidates", "not_list", "must be a list"))
        raise AnalysisInputError(issues)
    if len(candidates) > MAX_CANDIDATES:
        issues.append(ValidationIssue(
            "optimization.candidates", "too_many_candidates",
            f"{len(candidates)} candidates; exhaustive search supports at most {MAX_CANDIDATES} "
            f"({2 ** MAX_CANDIDATES} combinations). No approximate search is used."))
        raise AnalysisInputError(issues)
    existing_repairs = {r.get("id") for r in scenario.get("repairs", []) if isinstance(r, dict)}
    nodes = {n.get("id"): n for n in model.get("nodes", []) if isinstance(n, dict)}
    seen, parsed = set(), []
    for index, cand in enumerate(candidates):
        path = f"optimization.candidates[{index}]"
        if not isinstance(cand, dict) or cand.get("type") not in FIELDS:
            issues.append(ValidationIssue(path, "invalid_type", "type must be one of " + ", ".join(sorted(FIELDS))))
            continue
        if set(cand) != FIELDS[cand["type"]]:
            issues.append(ValidationIssue(path, "invalid_fields",
                                          f"{cand['type']} needs exactly the fields {sorted(FIELDS[cand['type']])}"))
            continue
        cid = cand["id"]
        if not isinstance(cid, str) or not cid.strip():
            issues.append(ValidationIssue(f"{path}.id", "invalid_id", "must be a non-empty string"))
            continue
        path = f"optimization.candidates[{cid}]"
        if cid in seen:
            issues.append(ValidationIssue(f"{path}.id", "duplicate_id", f"candidate ID {cid!r} is used more than once"))
            continue
        seen.add(cid)
        if not _is_int(cand["cost"]) or cand["cost"] < 0:
            issues.append(ValidationIssue(f"{path}.cost", "invalid_cost", "must be an integer >= 0 (minor units)"))
            continue
        if cand["type"] == "REPAIR" and cid in existing_repairs:
            issues.append(ValidationIssue(f"{path}.id", "duplicate_id", f"scenario already has a repair {cid!r}"))
            continue
        if cand["type"] == "BACKUP_ENDURANCE_EXTENSION":
            node = nodes.get(cand["node_id"])
            if node is None:
                issues.append(ValidationIssue(f"{path}.node_id", "unknown_reference", f"no node {cand['node_id']!r}"))
                continue
            if node.get("backup_enabled") is not True:
                issues.append(ValidationIssue(f"{path}.node_id", "backup_not_enabled",
                                              "only an existing enabled backup can be extended"))
                continue
            value = cand["backup_endurance_steps"]
            if not _is_int(value) or value <= node["backup_endurance_steps"]:
                issues.append(ValidationIssue(f"{path}.backup_endurance_steps", "not_an_extension",
                                              f"must be an integer > current {node['backup_endurance_steps']}"))
                continue
        try:  # each candidate on its own must pass full engine validation
            build_variant(model, scenario, [_modification(cand)], path)
        except AnalysisInputError as error:
            issues.extend(error.issues)
            continue
        parsed.append(copy.deepcopy(cand))
    if issues:
        raise AnalysisInputError(issues)
    return budget, sorted(parsed, key=lambda c: c["id"])


def optimize_interventions(model_data: Any, scenario_data: Any, request: Any) -> OptimizationReport:
    """Exhaustively choose the best feasible subset of candidates. Inputs are never mutated."""
    model, scenario = copy.deepcopy(model_data), copy.deepcopy(scenario_data)
    graph = build_graph(parse_model(model))
    baseline = analyze_run(graph, parse_scenario(scenario, graph))
    budget, candidates = _parse_request(copy.deepcopy(request), model, scenario)

    base_scenario = baseline.scenario
    graphs = {(): graph}
    parsed_repairs = {}
    for c in candidates:
        if c["type"] == "REPAIR":
            variant = build_variant(model, scenario, [_modification(c)], "optimization")[1]
            parsed_repairs[c["id"]] = next(r for r in variant.repairs if r.id == c["id"])
    over_budget = conflicting = 0
    evaluated: list[tuple[tuple, Any, Any, tuple[dict, ...]]] = []
    for mask in range(2 ** len(candidates)):
        chosen = tuple(c for bit, c in enumerate(candidates) if mask >> bit & 1)
        endurance_nodes = [c["node_id"] for c in chosen if c["type"] == "BACKUP_ENDURANCE_EXTENSION"]
        if len(endurance_nodes) != len(set(endurance_nodes)):
            conflicting += 1
            continue
        cost = sum(c["cost"] for c in chosen)
        if cost > budget:
            over_budget += 1
            continue
        if chosen:
            # Equivalent to build_variant(model, scenario, [_modification(c) for c in chosen]) but reuses the
            # candidates validated once in _parse_request: endurance variants are cached graphs, repairs are
            # the parsed Repair objects merged in §17.1 order.
            endurance = tuple(c["id"] for c in chosen if c["type"] == "BACKUP_ENDURANCE_EXTENSION")
            if endurance not in graphs:
                mods = [_modification(c) for c in chosen if c["id"] in endurance]
                graphs[endurance] = build_variant(model, scenario, mods, "optimization")[0]
            repairs = base_scenario.repairs + tuple(parsed_repairs[c["id"]] for c in chosen if c["type"] == "REPAIR")
            variant = replace(base_scenario, repairs=tuple(sorted(repairs, key=lambda r: (r.start_step, r.id))))
            g = graphs[endurance]
            metrics = compute_service_metrics(g, simulate(g, variant))
        else:
            g, variant, metrics = graph, base_scenario, baseline.metrics
        ids = tuple(c["id"] for c in chosen)
        failed = sum(step.failed_service_count for step in metrics.steps)
        key = (metrics.total_service_loss, failed, cost, len(ids), ids)
        evaluated.append((key, g, variant, chosen))
    evaluated.sort(key=lambda item: item[0])

    def full_run(item) -> AnalyzedRun:  # identities only for reported combinations
        _, g, variant, chosen = item
        return analyze_run(g, variant, [copy.deepcopy(c) for c in chosen]) if chosen else baseline

    ranked = [(item, full_run(item)) for item in evaluated[:RANKING_SIZE]]
    ranking = tuple(Evaluation(item[0][4], item[0][2], item[0][0], item[0][1], run.run_id) for item, run in ranked)
    best_eval, best_run, best = ranking[0], ranked[0][1], evaluated[0][3]

    if not candidates:
        status = "NO_CANDIDATES"
    elif len(evaluated) == 1:
        status = "NO_FEASIBLE_INTERVENTIONS"
    elif not best:
        status = "NO_IMPROVEMENT"
    else:
        status = "IMPROVED"
    base_loss = baseline.metrics.total_service_loss
    avoided = base_loss - best_run.metrics.total_service_loss
    return OptimizationReport(
        label=RESULT_LABEL, disclaimer=DISCLAIMER, objective=OBJECTIVE, tie_break=TIE_BREAK, status=status,
        budget=budget, candidate_count=len(candidates), combinations_total=2 ** len(candidates),
        combinations_evaluated=len(evaluated), combinations_over_budget=over_budget,
        combinations_conflicting=conflicting, selected=best, total_cost=best_eval.total_cost,
        budget_remaining=budget - best_eval.total_cost, baseline=baseline, optimized=best_run,
        avoided_service_loss=avoided,
        avoided_failed_service_steps=_failed_steps(baseline) - best_eval.failed_service_steps,
        relative_improvement_bp=(avoided * 10000 // base_loss) if base_loss > 0 else None,
        ranking=ranking,
    )
