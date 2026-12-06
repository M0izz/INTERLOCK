"""Structured validation errors raised by the engine."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class ValidationIssue:
    """One problem with an input. `path` names the entity and field, e.g.
    `nodes[SUB].initial_capacity_bp` or `edges[E1].source_id`."""

    path: str
    code: str
    message: str


class _IssuesError(ValueError):
    def __init__(self, issues: Iterable[ValidationIssue]):
        self.issues: tuple[ValidationIssue, ...] = tuple(
            sorted(issues, key=lambda issue: (issue.path, issue.code, issue.message))
        )
        super().__init__("; ".join(f"{issue.path}: {issue.message}" for issue in self.issues))


class ModelValidationError(_IssuesError):
    """The infrastructure model is invalid (fields, references, groups or cycles)."""


class ScenarioValidationError(_IssuesError):
    """The scenario (horizon, events, repairs) is invalid for the model."""


class EvaluationInputError(_IssuesError):
    """Inputs supplied to dependency evaluation are missing or invalid."""


class AnalysisInputError(_IssuesError):
    """Inputs to metrics, keystone or counterfactual analysis are invalid."""


class IncompatibleComparisonError(_IssuesError):
    """Two runs cannot be compared: horizons, graphs, initial conditions or service definitions differ."""


class KeystoneInvariantError(RuntimeError):
    """A keystone score was negative, which v1 semantics rule out. Indicates an engine defect."""


class CycleError(ValueError):
    """The dependency graph contains a cycle. `cycle` lists it in dependency
    direction, starting and ending at the smallest node ID."""

    def __init__(self, cycle: Iterable[str]):
        self.cycle: tuple[str, ...] = tuple(cycle)
        super().__init__("dependency cycle: " + " -> ".join(self.cycle))
