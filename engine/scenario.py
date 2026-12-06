"""Scenario input: horizon, disruption events and repair actions (SEMANTICS.md §9, §10).

`parse_scenario` validates a scenario against an already validated graph and
raises ScenarioValidationError listing every problem found.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any

from engine.errors import ScenarioValidationError
from engine.graph import DependencyGraph
from engine.model import BP_MAX, _check_duplicates, _Checker, _entity_path


class DamageMode(str, Enum):
    TEMPORARY = "TEMPORARY"
    PERSISTENT = "PERSISTENT"


@dataclass(frozen=True)
class DamageEvent:
    id: str
    event_type: str
    start_step: int
    duration_steps: int
    target_ids: tuple[str, ...]  # sorted
    remaining_capacity_bp: int  # damage_effect.remaining_capacity_bp: absolute remaining base capacity
    damage_mode: DamageMode

    @property
    def end_step(self) -> int:
        """First step after the event window (§9.1)."""
        return self.start_step + self.duration_steps


@dataclass(frozen=True)
class RepairAction:
    id: str
    target_id: str
    start_step: int
    duration_steps: int
    restoration_capacity_bp: int
    cost: int  # integer minor units

    @property
    def completion_step(self) -> int:
        return self.start_step + self.duration_steps


@dataclass(frozen=True)
class Scenario:
    horizon_steps: int
    events: tuple[DamageEvent, ...]  # sorted by (start_step, id)
    repairs: tuple[RepairAction, ...]  # sorted by (start_step, id)


SCENARIO_REQUIRED = ("horizon_steps", "events", "repairs")
EVENT_REQUIRED = ("id", "event_type", "start_step", "duration_steps", "target_ids", "damage_effect", "damage_mode")
REPAIR_REQUIRED = ("id", "target_id", "start_step", "duration_steps", "restoration_capacity_bp", "cost")


def _parse_event(raw: Any, path: str, graph: DependencyGraph, check: _Checker) -> DamageEvent | None:
    if not check.mapping(raw, path):
        return None
    before = len(check.issues)
    check.keys(raw, path, EVENT_REQUIRED, ())
    event_id = check.string(raw, "id", path)
    event_type = check.string(raw, "event_type", path)
    start = check.integer(raw, "start_step", path, 1)
    duration = check.integer(raw, "duration_steps", path, 1)
    mode = check.enum(raw, "damage_mode", path, DamageMode)

    remaining = None
    if "damage_effect" in raw and check.mapping(raw["damage_effect"], f"{path}.damage_effect"):
        effect_path = f"{path}.damage_effect"
        check.keys(raw["damage_effect"], effect_path, ("remaining_capacity_bp",), ())
        remaining = check.integer(raw["damage_effect"], "remaining_capacity_bp", effect_path, 0, BP_MAX)

    targets: list[str] = []
    if "target_ids" in raw:
        value = raw["target_ids"]
        if not isinstance(value, (list, tuple)) or not value:
            check.add(f"{path}.target_ids", "invalid_targets", "must be a non-empty list of node IDs")
        else:
            for target in value:
                if not isinstance(target, str) or target not in graph.nodes:
                    check.add(f"{path}.target_ids", "unknown_reference", f"no node with ID {target!r}")
                elif target in targets:
                    check.add(f"{path}.target_ids", "duplicate_id", f"target {target!r} is listed more than once")
                else:
                    targets.append(target)

    if len(check.issues) > before:
        return None
    return DamageEvent(event_id, event_type, start, duration, tuple(sorted(targets)), remaining, mode)


def _parse_repair(raw: Any, path: str, graph: DependencyGraph, check: _Checker) -> RepairAction | None:
    if not check.mapping(raw, path):
        return None
    before = len(check.issues)
    check.keys(raw, path, REPAIR_REQUIRED, ())
    repair_id = check.string(raw, "id", path)
    target_id = check.string(raw, "target_id", path)
    start = check.integer(raw, "start_step", path, 1)
    duration = check.integer(raw, "duration_steps", path, 1)
    cost = check.integer(raw, "cost", path, 0)
    restoration = check.integer(raw, "restoration_capacity_bp", path, 0, BP_MAX)

    if target_id is not None:
        target = graph.nodes.get(target_id)
        if target is None:
            check.add(f"{path}.target_id", "unknown_reference", f"no node with ID {target_id!r}")
        else:
            if not target.repairable:
                check.add(f"{path}.target_id", "not_repairable", f"node {target_id!r} has repairable = false")
            if restoration is not None and restoration > target.nominal_capacity_bp:
                check.add(f"{path}.restoration_capacity_bp", "above_nominal",
                          f"must not exceed the target's nominal_capacity_bp ({target.nominal_capacity_bp}), got {restoration}")

    if len(check.issues) > before:
        return None
    return RepairAction(repair_id, target_id, start, duration, restoration, cost)


def parse_scenario(data: Any, graph: DependencyGraph) -> Scenario:
    """Validate a scenario for `graph`. Raises ScenarioValidationError.

    Events and repairs may lie partly or wholly beyond the horizon; they then
    have no effect within the run."""
    check = _Checker()
    if not check.mapping(data, "scenario"):
        raise ScenarioValidationError(check.issues)
    check.keys(data, "scenario", SCENARIO_REQUIRED, ())
    horizon = check.integer(data, "horizon_steps", "scenario", 1)

    parsed: dict[str, list] = {"events": [], "repairs": []}
    for kind, parse in (("events", _parse_event), ("repairs", _parse_repair)):
        if kind not in data:
            continue
        raws = data[kind]
        if not isinstance(raws, (list, tuple)):
            check.add(f"scenario.{kind}", "not_list", f"must be a list, got {type(raws).__name__}")
            continue
        _check_duplicates(list(raws), kind, check)
        for index, raw in enumerate(raws):
            item = parse(raw, _entity_path(kind, index, raw), graph, check)
            if item is not None:
                parsed[kind].append(item)

    if check.issues:
        raise ScenarioValidationError(check.issues)
    by_start = lambda item: (item.start_step, item.id)  # noqa: E731
    return Scenario(
        horizon_steps=horizon,
        events=tuple(sorted(parsed["events"], key=by_start)),
        repairs=tuple(sorted(parsed["repairs"], key=by_start)),
    )

