"""Causal records (SEMANTICS.md §12). Each record type carries only its own fields."""

from dataclasses import dataclass, fields
from enum import Enum
from typing import Any

from engine.model import RuleType


class TransitionType(str, Enum):
    EVENT_DAMAGE = "EVENT_DAMAGE"
    EVENT_EFFECT_REMOVED = "EVENT_EFFECT_REMOVED"
    REPAIR_COMPLETED = "REPAIR_COMPLETED"
    DEPENDENCY_CHANGE = "DEPENDENCY_CHANGE"
    BACKUP_ACTIVATED = "BACKUP_ACTIVATED"
    BACKUP_CONTINUED = "BACKUP_CONTINUED"
    BACKUP_DEACTIVATED = "BACKUP_DEACTIVATED"
    BACKUP_EXHAUSTED = "BACKUP_EXHAUSTED"
    CAPACITY_STATE_CHANGE = "CAPACITY_STATE_CHANGE"


class ExplanationCode(str, Enum):
    """[CONFIRM-4] provisional list."""

    EVENT_PERSISTENT_DAMAGE = "EVENT_PERSISTENT_DAMAGE"
    EVENT_TEMPORARY_DAMAGE = "EVENT_TEMPORARY_DAMAGE"
    EVENT_TEMPORARY_EFFECT_ENDED = "EVENT_TEMPORARY_EFFECT_ENDED"
    REPAIR_COMPLETED = "REPAIR_COMPLETED"
    UPSTREAM_CAPACITY_CHANGED = "UPSTREAM_CAPACITY_CHANGED"
    BACKUP_ACTIVATED = "BACKUP_ACTIVATED"
    BACKUP_CONTINUED = "BACKUP_CONTINUED"
    BACKUP_DEACTIVATED = "BACKUP_DEACTIVATED"
    BACKUP_EXHAUSTED = "BACKUP_EXHAUSTED"
    CAPACITY_STATE_CHANGED = "CAPACITY_STATE_CHANGED"
    INITIAL_DEPENDENCY_BELOW_THRESHOLD = "INITIAL_DEPENDENCY_BELOW_THRESHOLD"


class OperatingState(str, Enum):
    OPERATIONAL = "OPERATIONAL"
    DEGRADED = "DEGRADED"
    FAILED = "FAILED"


class BackupState(str, Enum):
    DISABLED = "DISABLED"
    STANDBY = "STANDBY"
    ACTIVE = "ACTIVE"
    EXHAUSTED = "EXHAUSTED"


@dataclass(frozen=True)
class CausalRecord:
    record_id: str  # R-{step}-{node_id}-{n}
    step: int
    node_id: str
    n: int
    transition_type: TransitionType
    rule_type: RuleType | None
    triggering_event_ids: tuple[str, ...]
    parent_record_ids: tuple[str, ...]
    dependency_edge_ids: tuple[str, ...]
    explanation_code: ExplanationCode

    def sort_key(self) -> tuple[int, str, int]:
        """§17.1 [CONFIRM-6]: (step, node_id by code point, n)."""
        return (self.step, self.node_id, self.n)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for item in fields(self):
            if item.name == "n":
                continue
            value = getattr(self, item.name)
            if isinstance(value, Enum):
                value = value.value
            elif isinstance(value, tuple):
                value = list(value)
            out[item.name] = value
        return out


@dataclass(frozen=True)
class EventDamageRecord(CausalRecord):
    """EVENT_DAMAGE and EVENT_EFFECT_REMOVED."""

    event_id: str
    damage_mode: str
    previous_damage_level_bp: int
    new_damage_level_bp: int
    previous_base_capacity_bp: int
    new_base_capacity_bp: int


@dataclass(frozen=True)
class RepairCompletedRecord(CausalRecord):
    action_id: str
    repair_start_step: int
    completion_step: int
    previous_restoration_level_bp: int
    new_restoration_level_bp: int
    previous_base_capacity_bp: int
    new_base_capacity_bp: int


@dataclass(frozen=True)
class DependencyChangeRecord(CausalRecord):
    previous_dependency_bp: int
    new_dependency_bp: int


@dataclass(frozen=True)
class BackupRecord(CausalRecord):
    """BACKUP_ACTIVATED, BACKUP_CONTINUED, BACKUP_DEACTIVATED and BACKUP_EXHAUSTED."""

    previous_backup_state: BackupState
    new_backup_state: BackupState
    previous_remaining_endurance_steps: int
    new_remaining_endurance_steps: int


@dataclass(frozen=True)
class CapacityStateChangeRecord(CausalRecord):
    previous_capacity_bp: int  # effective capacity C
    new_capacity_bp: int
    previous_state: OperatingState
    new_state: OperatingState
