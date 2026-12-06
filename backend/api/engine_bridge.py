"""Thin bridge between HTTP routes and the engine.

Imports the engine lazily so the API (and /api/health) still starts and reports
`degraded` when the engine cannot be imported. Engine validation errors become
EngineRequestError (422 with per-issue details); every other engine exception
propagates to the 500 handler and is logged, never swallowed.
"""

import importlib
from typing import Any

from api.errors import EngineRequestError

_ISSUE_ERRORS = {
    "ModelValidationError": "model_validation_error",
    "ScenarioValidationError": "scenario_validation_error",
    "EvaluationInputError": "evaluation_input_error",
    "AnalysisInputError": "analysis_input_error",
    "EvidenceValidationError": "evidence_validation_error",
    "IncompatibleComparisonError": "incompatible_comparison",
}


def engine() -> Any:
    try:
        return importlib.import_module("engine")
    except Exception as exc:
        raise EngineRequestError(503, "engine_unavailable", f"Engine cannot be imported: {type(exc).__name__}: {exc}")


def call(func_name: str, *args: Any, **kwargs: Any) -> Any:
    eng = engine()
    try:
        return getattr(eng, func_name)(*args, **kwargs)
    except Exception as exc:
        name = type(exc).__name__
        if name in _ISSUE_ERRORS and isinstance(exc, getattr(eng.errors, name)):
            details = [{"path": i.path, "code": i.code, "message": i.message} for i in exc.issues]
            raise EngineRequestError(422, _ISSUE_ERRORS[name], f"{name}: {len(details)} issue(s)", details) from exc
        if isinstance(exc, eng.UnexplainedTransitionError):
            raise EngineRequestError(422, "unexplained_transition", str(exc)) from exc
        raise


def prepare(model: dict, scenario: dict, evidence: dict | None, intervention_ids: tuple = ()) -> tuple[Any, Any, Any]:
    """Validate model, scenario and evidence register (in that order) before anything runs."""
    graph = call("validate_model", model)
    parsed = call("parse_scenario", scenario, graph)
    summary = call("evidence_summary", graph, parsed, evidence, intervention_ids)
    return graph, parsed, summary
