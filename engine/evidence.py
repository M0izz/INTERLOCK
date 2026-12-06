"""Evidence, assumptions and uncertainty (SEMANTICS.md §20A) — milestone 11.

Evidence register (optional; strict fields):
    {"claims": [{"id", "subject_type", "subject_id", "status", "references": [{"source", "reference"}], "note"?}],
     "gaps":   [{"id", "subject_type", "subject_id", "reason", "note"?}]}
subject_type: NODE, EDGE (model: DECLARED information), EVENT, REPAIR (scenario:
CONFIGURED information), INTERVENTION (optimizer candidates: CONFIGURED).
status: VERIFIED, ASSUMED, SYNTHETIC. A VERIFIED claim needs >= 1 reference
with a non-empty `source` and `reference`; ASSUMED and SYNTHETIC claims may have
none. A node or edge whose declared evidence_status is VERIFIED needs a VERIFIED
claim with references. Otherwise the register is rejected
(EvidenceValidationError); nothing is downgraded.
gap reason: NO_RECORD, COLLECTION_FAILED, OUT_OF_SCOPE, NOT_OBSERVED_IN_WINDOW.

Per subject, the effective status is the single distinct status among the
declared evidence_status (nodes, edges) and its claims; CONFLICTING if they
disagree; MISSING if there is none. MISSING never means the item does not exist
or does not work: `absence_confirmed` is always false. Simulation results are
SIMULATED_OUTCOME information. Uncertainty is never quantified (no
probabilities or confidence); it is reported as UNQUANTIFIED.

Sensitivity (`evidence_sensitivity`): for every non-VERIFIED subject, the loss
change from a permitted deterministic variation: NODE -> keystone outage
(K_i, §16), EVENT -> event removal, REPAIR -> repair removal (both
L_variant - L_baseline). EDGE and INTERVENTION have no permitted variation
(dependencies cannot be changed, §15) and are reported UNQUANTIFIED.
material = loss_change != 0.
"""

import copy
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

from engine.errors import EvidenceValidationError, ValidationIssue
from engine.graph import DependencyGraph
from engine.keystone import keystone_analysis
from engine.metrics import analyze_run
from engine.scenario import Scenario

SUBJECT_TYPES = ("NODE", "EDGE", "EVENT", "REPAIR", "INTERVENTION")
STATUSES = ("VERIFIED", "ASSUMED", "SYNTHETIC")
GAP_REASONS = ("NO_RECORD", "COLLECTION_FAILED", "OUT_OF_SCOPE", "NOT_OBSERVED_IN_WINDOW")
ORIGIN = {"NODE": "DECLARED", "EDGE": "DECLARED", "EVENT": "CONFIGURED", "REPAIR": "CONFIGURED",
          "INTERVENTION": "CONFIGURED"}
UNCERTAINTY = {"status": "UNQUANTIFIED",
               "reason": "No evidence supports a probability or confidence value; none is reported."}
OUTCOME_CLASS = "SIMULATED_OUTCOME"


def _subjects(graph: DependencyGraph, scenario: Scenario, intervention_ids: Iterable[str]) -> dict[tuple[str, str], Any]:
    out: dict[tuple[str, str], Any] = {}
    for node in graph.model.nodes:
        out[("NODE", node.id)] = node.evidence_status.value
    for edge in graph.model.edges:
        out[("EDGE", edge.id)] = edge.evidence_status.value
    for event in scenario.events:
        out[("EVENT", event.id)] = None
    for repair in scenario.repairs:
        out[("REPAIR", repair.id)] = None
    for cid in intervention_ids:
        out[("INTERVENTION", cid)] = None
    return out


def _valid_reference(ref: Any) -> bool:
    return (isinstance(ref, dict) and set(ref) == {"source", "reference"}
            and all(isinstance(ref[k], str) and ref[k].strip() for k in ("source", "reference")))


def _parse(register: Any, subjects: dict) -> tuple[list[dict], list[dict]]:
    if register is None:
        register = {"claims": [], "gaps": []}
    if not isinstance(register, dict) or set(register) != {"claims", "gaps"}:
        raise EvidenceValidationError([ValidationIssue("evidence", "invalid_fields",
                                                       "needs exactly the fields ['claims', 'gaps']")])
    issues, seen = [], set()
    for kind, required, optional in (("claims", {"id", "subject_type", "subject_id", "status", "references"}, {"note"}),
                                     ("gaps", {"id", "subject_type", "subject_id", "reason"}, {"note"})):
        items = register[kind]
        if not isinstance(items, list):
            issues.append(ValidationIssue(f"evidence.{kind}", "not_list", "must be a list"))
            continue
        for index, item in enumerate(items):
            path = f"evidence.{kind}[{index}]"
            if not isinstance(item, dict) or not required <= set(item) <= required | optional:
                issues.append(ValidationIssue(path, "invalid_fields", f"needs fields {sorted(required)} (optional: note)"))
                continue
            iid = item["id"]
            if not isinstance(iid, str) or not iid.strip():
                issues.append(ValidationIssue(f"{path}.id", "invalid_id", "must be a non-empty string"))
                continue
            path = f"evidence.{kind}[{iid}]"
            if iid in seen:
                issues.append(ValidationIssue(f"{path}.id", "duplicate_id", f"evidence ID {iid!r} is used more than once"))
                continue
            seen.add(iid)
            if item["subject_type"] not in SUBJECT_TYPES:
                issues.append(ValidationIssue(f"{path}.subject_type", "invalid_enum", "one of " + ", ".join(SUBJECT_TYPES)))
                continue
            if not isinstance(item["subject_id"], str) or (item["subject_type"], item["subject_id"]) not in subjects:
                issues.append(ValidationIssue(f"{path}.subject_id", "unknown_reference",
                                              f"no {item['subject_type']} with ID {item['subject_id']!r}"))
            if "note" in item and not isinstance(item["note"], str):
                issues.append(ValidationIssue(f"{path}.note", "invalid_type", "must be a string"))
            if kind == "gaps":
                if item["reason"] not in GAP_REASONS:
                    issues.append(ValidationIssue(f"{path}.reason", "invalid_enum", "one of " + ", ".join(GAP_REASONS)))
                continue
            if item["status"] not in STATUSES:
                issues.append(ValidationIssue(f"{path}.status", "invalid_enum", "one of " + ", ".join(STATUSES)))
                continue
            refs = item["references"]
            where = f"claim {iid!r} ({item['subject_type']} {item['subject_id']!r})"
            if not isinstance(refs, list):
                issues.append(ValidationIssue(f"{path}.references", "malformed_reference", f"{where}: must be a list"))
            elif not all(_valid_reference(r) for r in refs):
                issues.append(ValidationIssue(f"{path}.references", "malformed_reference",
                                              f"{where}: each reference needs a non-empty 'source' and 'reference'"))
            elif item["status"] == "VERIFIED" and not refs:
                issues.append(ValidationIssue(f"{path}.references", "verified_without_reference",
                                              f"{where} is VERIFIED but has no documented reference; VERIFIED claims "
                                              f"require documented supporting evidence"))
    if issues:
        raise EvidenceValidationError(issues)
    claims, gaps = register["claims"], register["gaps"]
    for (stype, sid), declared in sorted(subjects.items()):
        if declared == "VERIFIED" and not any(c["subject_type"] == stype and c["subject_id"] == sid
                                              and c["status"] == "VERIFIED" for c in claims):
            issues.append(ValidationIssue(
                f"model.{'nodes' if stype == 'NODE' else 'edges'}[{sid}].evidence_status", "verified_without_reference",
                f"{stype} {sid!r} is declared VERIFIED but the evidence register has no VERIFIED claim with a "
                f"documented reference for it"))
    if issues:
        raise EvidenceValidationError(issues)
    return claims, gaps


@dataclass(frozen=True)
class EvidenceSummary:
    data: dict  # canonical summary; treat as read-only (to_canonical returns a copy)

    def to_canonical(self) -> dict[str, Any]:
        return copy.deepcopy(self.data)


def evidence_summary(graph: DependencyGraph, scenario: Scenario, register: Any = None,
                     intervention_ids: Iterable[str] = ()) -> EvidenceSummary:
    """Validate the register against these inputs and summarise coverage. Raises EvidenceValidationError."""
    subjects = _subjects(graph, scenario, tuple(intervention_ids))
    claims, gaps = _parse(register, subjects)
    order = {t: i for i, t in enumerate(SUBJECT_TYPES)}
    rows, counts = [], {"VERIFIED": 0, "ASSUMED": 0, "SYNTHETIC": 0, "CONFLICTING": 0, "MISSING": 0}
    missing_by_reason = {reason: 0 for reason in GAP_REASONS + ("NOT_DOCUMENTED",)}
    for (stype, sid) in sorted(subjects, key=lambda k: (order[k[0]], k[1])):
        declared = subjects[(stype, sid)]
        own = sorted((c for c in claims if (c["subject_type"], c["subject_id"]) == (stype, sid)), key=lambda c: c["id"])
        own_gaps = sorted((g for g in gaps if (g["subject_type"], g["subject_id"]) == (stype, sid)), key=lambda g: g["id"])
        statuses = sorted({c["status"] for c in own} | ({declared} if declared else set()))
        effective = statuses[0] if len(statuses) == 1 else "CONFLICTING" if statuses else "MISSING"
        counts[effective] += 1
        if effective == "MISSING":
            for reason in sorted({g["reason"] for g in own_gaps}) or ["NOT_DOCUMENTED"]:
                missing_by_reason[reason] += 1
        rows.append({
            "subject_type": stype, "subject_id": sid, "information_origin": ORIGIN[stype],
            "declared_status": declared, "claim_ids": [c["id"] for c in own],
            "claim_statuses": [c["status"] for c in own], "effective_status": effective,
            "references": [dict(r) for c in own for r in c["references"]],
            "gaps": [{"gap_id": g["id"], "reason": g["reason"]} for g in own_gaps],
            "absence_confirmed": False,
        })
    unverified = [f"{r['subject_type']}:{r['subject_id']}" for r in rows if r["effective_status"] != "VERIFIED"]
    return EvidenceSummary({
        "subjects": rows,
        "coverage": {"total_subjects": len(rows), **{k.lower(): v for k, v in counts.items()},
                     "missing_by_reason": missing_by_reason},
        "results_depend_on_unverified_inputs": bool(unverified),
        "unverified_subjects": unverified,
        "outcome_information_class": OUTCOME_CLASS,
        "missing_evidence_note": "Missing evidence is not evidence of absence: no missing item is treated as "
                                 "non-existent or non-functional.",
        "uncertainty": dict(UNCERTAINTY),
    })


def evidence_sensitivity(graph: DependencyGraph, scenario: Scenario, summary: EvidenceSummary) -> list[dict]:
    """Deterministic loss change per non-VERIFIED subject (see module docstring)."""
    rows = [r for r in summary.data["subjects"] if r["effective_status"] != "VERIFIED"]
    baseline = analyze_run(graph, scenario).metrics.total_service_loss
    nodes = [r["subject_id"] for r in rows if r["subject_type"] == "NODE"]
    keystone = {e.node_id: e.impact_score for e in keystone_analysis(graph, scenario, nodes).entries} if nodes else {}
    out = []
    for r in rows:
        stype, sid = r["subject_type"], r["subject_id"]
        if stype == "NODE":
            method, change = "NODE_OUTAGE", keystone[sid]
        elif stype == "EVENT":
            variant = replace(scenario, events=tuple(e for e in scenario.events if e.id != sid))
            method, change = "EVENT_REMOVAL", analyze_run(graph, variant).metrics.total_service_loss - baseline
        elif stype == "REPAIR":
            variant = replace(scenario, repairs=tuple(x for x in scenario.repairs if x.id != sid))
            method, change = "REPAIR_REMOVAL", analyze_run(graph, variant).metrics.total_service_loss - baseline
        else:
            method, change = "UNQUANTIFIED", None
        out.append({"subject_type": stype, "subject_id": sid, "effective_status": r["effective_status"],
                    "method": method, "loss_change": change, "material": None if change is None else change != 0})
    return out
