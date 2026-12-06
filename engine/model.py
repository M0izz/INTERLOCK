"""Typed infrastructure model and field-level validation (SEMANTICS.md §3, §4, §5).

`parse_model` turns plain data (e.g. decoded JSON) into immutable model objects,
or raises ModelValidationError listing every problem found. Structural checks
that need the whole graph (references, groups, composition, cycles) live in
`engine.graph.build_graph`.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any

from engine.errors import ModelValidationError, ValidationIssue

BP_MAX = 10000


class NodeKind(str, Enum):
    SOURCE = "SOURCE"
    ASSET = "ASSET"
    SERVICE = "SERVICE"
    FACILITY = "FACILITY"


class RuleType(str, Enum):
    AND = "AND"
    OR = "OR"
    WEIGHTED = "WEIGHTED"
    THRESHOLD = "THRESHOLD"
    CAPACITY_RATIO = "CAPACITY_RATIO"


class EvidenceStatus(str, Enum):
    """Declared by the model author. The engine never assigns or upgrades it."""

    SYNTHETIC = "SYNTHETIC"
    ASSUMED = "ASSUMED"
    VERIFIED = "VERIFIED"


SINGLE_EDGE_RULES = frozenset({RuleType.THRESHOLD, RuleType.CAPACITY_RATIO})

_EMPTY: Mapping[str, Any] = MappingProxyType({})


@dataclass(frozen=True)
class Node:
    id: str
    name: str
    kind: NodeKind
    nominal_capacity_bp: int
    initial_capacity_bp: int
    failure_threshold_bp: int
    operating_threshold_bp: int
    service_weight: int
    backup_enabled: bool
    backup_capacity_bp: int
    backup_endurance_steps: int
    backup_activation_threshold_bp: int
    repairable: bool
    evidence_status: EvidenceStatus
    # Conditional fields (§6); presence is checked against the graph in build_graph.
    composition_rule: RuleType | None = None
    group_weights: Mapping[str, int] | None = None
    composition_threshold_bp: int | None = None
    composition_required_bp: int | None = None
    # Descriptive only; never used in calculations.
    metadata: Mapping[str, str] = field(default_factory=lambda: _EMPTY)


@dataclass(frozen=True)
class Edge:
    """`source_id -> target_id`: the target depends on the source."""

    id: str
    source_id: str
    target_id: str
    rule_type: RuleType
    input_group: str
    weight: int
    propagation_delay_steps: int
    evidence_status: EvidenceStatus
    required_capacity_bp: int | None = None
    metadata: Mapping[str, str] = field(default_factory=lambda: _EMPTY)


@dataclass(frozen=True)
class InfrastructureModel:
    """Nodes and edges, each sorted by ID (§17.1)."""

    nodes: tuple[Node, ...]
    edges: tuple[Edge, ...]


NODE_REQUIRED = (
    "id", "name", "kind", "nominal_capacity_bp", "initial_capacity_bp",
    "failure_threshold_bp", "operating_threshold_bp", "service_weight",
    "backup_enabled", "backup_capacity_bp", "backup_endurance_steps",
    "backup_activation_threshold_bp", "repairable", "evidence_status",
)
NODE_OPTIONAL = (
    "composition_rule", "group_weights", "composition_threshold_bp",
    "composition_required_bp", "metadata",
)
EDGE_REQUIRED = (
    "id", "source_id", "target_id", "rule_type", "input_group", "weight",
    "propagation_delay_steps", "evidence_status",
)
EDGE_OPTIONAL = ("required_capacity_bp", "metadata")
MODEL_REQUIRED = ("nodes", "edges")


class _Checker:
    def __init__(self) -> None:
        self.issues: list[ValidationIssue] = []

    def add(self, path: str, code: str, message: str) -> None:
        self.issues.append(ValidationIssue(path, code, message))

    def mapping(self, value: Any, path: str) -> bool:
        if not isinstance(value, Mapping):
            self.add(path, "not_object", f"must be an object, got {type(value).__name__}")
            return False
        return True

    def keys(self, data: Mapping[str, Any], path: str, required: tuple[str, ...], optional: tuple[str, ...]) -> None:
        for key in required:
            if key not in data:
                self.add(f"{path}.{key}", "missing_field", "required field is missing")
        for key in sorted(set(data) - set(required) - set(optional), key=str):
            self.add(f"{path}.{key}", "unknown_field", "field is not part of the schema")

    def integer(self, data: Mapping[str, Any], key: str, path: str, lo: int, hi: int | None = None) -> int | None:
        if key not in data:
            return None
        value = data[key]
        if isinstance(value, bool) or not isinstance(value, int):
            self.add(f"{path}.{key}", "not_integer", f"must be an integer, got {type(value).__name__}")
            return None
        if value < lo or (hi is not None and value > hi):
            bounds = f"between {lo} and {hi}" if hi is not None else f">= {lo}"
            self.add(f"{path}.{key}", "out_of_range", f"must be {bounds}, got {value}")
            return None
        return value

    def boolean(self, data: Mapping[str, Any], key: str, path: str) -> bool | None:
        if key not in data:
            return None
        value = data[key]
        if not isinstance(value, bool):
            self.add(f"{path}.{key}", "not_boolean", f"must be true or false, got {type(value).__name__}")
            return None
        return value

    def string(self, data: Mapping[str, Any], key: str, path: str) -> str | None:
        if key not in data:
            return None
        value = data[key]
        if not isinstance(value, str) or not value.strip():
            self.add(f"{path}.{key}", "invalid_string", "must be a non-empty string")
            return None
        return value

    def enum(self, data: Mapping[str, Any], key: str, path: str, enum_type: type[Enum]) -> Any:
        if key not in data:
            return None
        value = data[key]
        allowed = [member.value for member in enum_type]
        if not isinstance(value, str) or value not in allowed:
            self.add(f"{path}.{key}", "invalid_choice", f"must be one of {', '.join(allowed)}, got {value!r}")
            return None
        return enum_type(value)

    def string_map(self, data: Mapping[str, Any], key: str, path: str) -> Mapping[str, str] | None:
        if key not in data:
            return _EMPTY
        value = data[key]
        if not isinstance(value, Mapping) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in value.items()
        ):
            self.add(f"{path}.{key}", "invalid_metadata", "must be an object of string values")
            return None
        return MappingProxyType(dict(sorted(value.items())))

    def weight_map(self, data: Mapping[str, Any], key: str, path: str) -> Mapping[str, int] | None:
        if key not in data:
            return None
        value = data[key]
        if not isinstance(value, Mapping):
            self.add(f"{path}.{key}", "not_object", f"must be an object, got {type(value).__name__}")
            return None
        ok = True
        for group, weight in value.items():
            if not isinstance(group, str) or not group.strip():
                self.add(f"{path}.{key}", "invalid_string", "group names must be non-empty strings")
                ok = False
            elif isinstance(weight, bool) or not isinstance(weight, int):
                self.add(f"{path}.{key}[{group}]", "not_integer", f"must be an integer, got {type(weight).__name__}")
                ok = False
            elif weight < 0:
                self.add(f"{path}.{key}[{group}]", "out_of_range", f"must be >= 0, got {weight}")
                ok = False
        return MappingProxyType(dict(sorted(value.items()))) if ok else None


def _entity_path(kind: str, index: int, raw: Any) -> str:
    if isinstance(raw, Mapping) and isinstance(raw.get("id"), str) and raw["id"].strip():
        return f"{kind}[{raw['id']}]"
    return f"{kind}[{index}]"


def _parse_node(raw: Any, path: str, check: _Checker) -> Node | None:
    if not check.mapping(raw, path):
        return None
    before = len(check.issues)
    check.keys(raw, path, NODE_REQUIRED, NODE_OPTIONAL)
    values = {
        "id": check.string(raw, "id", path),
        "name": check.string(raw, "name", path),
        "kind": check.enum(raw, "kind", path, NodeKind),
        "nominal_capacity_bp": check.integer(raw, "nominal_capacity_bp", path, 0, BP_MAX),
        "initial_capacity_bp": check.integer(raw, "initial_capacity_bp", path, 0, BP_MAX),
        "failure_threshold_bp": check.integer(raw, "failure_threshold_bp", path, 0, BP_MAX),
        "operating_threshold_bp": check.integer(raw, "operating_threshold_bp", path, 0, BP_MAX),
        "service_weight": check.integer(raw, "service_weight", path, 0),
        "backup_enabled": check.boolean(raw, "backup_enabled", path),
        "backup_capacity_bp": check.integer(raw, "backup_capacity_bp", path, 0, BP_MAX),
        "backup_endurance_steps": check.integer(raw, "backup_endurance_steps", path, 0),
        "backup_activation_threshold_bp": check.integer(raw, "backup_activation_threshold_bp", path, 0, BP_MAX),
        "repairable": check.boolean(raw, "repairable", path),
        "evidence_status": check.enum(raw, "evidence_status", path, EvidenceStatus),
        "composition_rule": check.enum(raw, "composition_rule", path, RuleType),
        "group_weights": check.weight_map(raw, "group_weights", path),
        "composition_threshold_bp": check.integer(raw, "composition_threshold_bp", path, 0, BP_MAX),
        "composition_required_bp": check.integer(raw, "composition_required_bp", path, 1, BP_MAX),
        "metadata": check.string_map(raw, "metadata", path),
    }

    nominal, initial = values["nominal_capacity_bp"], values["initial_capacity_bp"]
    if nominal is not None and initial is not None and initial > nominal:
        check.add(f"{path}.initial_capacity_bp", "initial_above_nominal",
                  f"must not exceed nominal_capacity_bp ({nominal}), got {initial}")
    failure, operating = values["failure_threshold_bp"], values["operating_threshold_bp"]
    if failure is not None and operating is not None and failure > operating:
        check.add(f"{path}.failure_threshold_bp", "threshold_order",
                  f"must not exceed operating_threshold_bp ({operating}), got {failure}")
    if values["backup_enabled"] is True and values["backup_endurance_steps"] == 0:
        check.add(f"{path}.backup_endurance_steps", "backup_without_endurance",
                  "must be greater than 0 when backup_enabled is true")
    if values["backup_enabled"] is False:
        for key in ("backup_capacity_bp", "backup_endurance_steps", "backup_activation_threshold_bp"):
            if values[key] not in (None, 0):
                check.add(f"{path}.{key}", "backup_disabled_nonzero",
                          f"must be 0 when backup_enabled is false, got {values[key]}")

    if len(check.issues) > before:
        return None
    return Node(**values)


def _parse_edge(raw: Any, path: str, check: _Checker) -> Edge | None:
    if not check.mapping(raw, path):
        return None
    before = len(check.issues)
    check.keys(raw, path, EDGE_REQUIRED, EDGE_OPTIONAL)
    values = {
        "id": check.string(raw, "id", path),
        "source_id": check.string(raw, "source_id", path),
        "target_id": check.string(raw, "target_id", path),
        "rule_type": check.enum(raw, "rule_type", path, RuleType),
        "input_group": check.string(raw, "input_group", path),
        "weight": check.integer(raw, "weight", path, 0),
        "propagation_delay_steps": check.integer(raw, "propagation_delay_steps", path, 0),
        "evidence_status": check.enum(raw, "evidence_status", path, EvidenceStatus),
        "required_capacity_bp": check.integer(raw, "required_capacity_bp", path, 1, BP_MAX),
        "metadata": check.string_map(raw, "metadata", path),
    }
    rule = values["rule_type"]
    if rule in SINGLE_EDGE_RULES and "required_capacity_bp" not in raw:
        check.add(f"{path}.required_capacity_bp", "missing_field", f"required for {rule.value} edges")
    # [CONFIRM-3] provisional: not permitted on AND, OR or WEIGHTED edges.
    if rule is not None and rule not in SINGLE_EDGE_RULES and "required_capacity_bp" in raw:
        check.add(f"{path}.required_capacity_bp", "forbidden_field", f"not permitted on {rule.value} edges")

    if len(check.issues) > before:
        return None
    return Edge(**values)


def _check_duplicates(raws: list[Any], kind: str, check: _Checker) -> None:
    seen: set[str] = set()
    reported: set[str] = set()
    for raw in raws:
        if isinstance(raw, Mapping) and isinstance(raw.get("id"), str) and raw["id"].strip():
            entity_id = raw["id"]
            if entity_id in seen and entity_id not in reported:
                check.add(f"{kind}[{entity_id}]", "duplicate_id", f"{kind[:-1]} ID {entity_id!r} is declared more than once")
                reported.add(entity_id)
            seen.add(entity_id)


def parse_model(data: Any) -> InfrastructureModel:
    """Validate field types, ranges and required fields. Raises ModelValidationError."""
    check = _Checker()
    if not check.mapping(data, "model"):
        raise ModelValidationError(check.issues)
    check.keys(data, "model", MODEL_REQUIRED, ())

    nodes: list[Node] = []
    edges: list[Edge] = []
    for kind, parse, out in (("nodes", _parse_node, nodes), ("edges", _parse_edge, edges)):
        if kind not in data:
            continue
        raws = data[kind]
        if not isinstance(raws, (list, tuple)):
            check.add(f"model.{kind}", "not_list", f"must be a list, got {type(raws).__name__}")
            continue
        _check_duplicates(raws, kind, check)
        for index, raw in enumerate(raws):
            parsed = parse(raw, _entity_path(kind, index, raw), check)
            if parsed is not None:
                out.append(parsed)

    if check.issues:
        raise ModelValidationError(check.issues)
    return InfrastructureModel(
        nodes=tuple(sorted(nodes, key=lambda node: node.id)),
        edges=tuple(sorted(edges, key=lambda edge: edge.id)),
    )
