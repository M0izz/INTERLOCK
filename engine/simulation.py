"""Deterministic simulation run (SEMANTICS.md §7–§12, §17).

Step 0 is declared: C = P = B = initial_capacity_bp, states classified from C,
backup initialised per §8.1, and D(0) computed from C(0) [CONFIRM-5]. Each step
t = 1..T then applies, per node in the validation-time topological order:
persistent damage and repairs via P(t) = min(max(P(t-1), r(t)), d(t)),
temporary effects, B(t), D(t), the §8.2 backup rules, C(t) and the operating
state, emitting causal records in the §12.3 order. A node reads only other
nodes' effective capacities; all state is committed together at the end of the
step. Service-loss metrics are not computed here.
"""

import json
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from engine.errors import EvaluationInputError
from engine.evaluation import _evaluate
from engine.graph import DependencyGraph
from engine.model import BP_MAX, Node
from engine.provenance import (
    BackupRecord,
    BackupState,
    CapacityStateChangeRecord,
    CausalRecord,
    DependencyChangeRecord,
    EventDamageRecord,
    ExplanationCode,
    OperatingState,
    RepairCompletedRecord,
    TransitionType,
)
from engine.scenario import DamageMode, Scenario

RESULT_LABEL = "SIMULATED — SYNTHETIC INFRASTRUCTURE MODEL"


@dataclass(frozen=True)
class NodeState:
    node_id: str
    capacity_bp: int  # effective capacity C
    operating_state: OperatingState
    dependency_bp: int  # D
    damage_level_bp: int  # persistent damage level P
    base_capacity_bp: int  # B
    backup_state: BackupState
    backup_remaining_endurance_steps: int | None  # None when DISABLED


@dataclass(frozen=True)
class StepSnapshot:
    step: int
    nodes: tuple[NodeState, ...]  # sorted by node ID
    records: tuple[CausalRecord, ...]  # sorted per §17.1

    def node(self, node_id: str) -> NodeState:
        for state in self.nodes:
            if state.node_id == node_id:
                return state
        raise KeyError(node_id)


@dataclass(frozen=True)
class SimulationResult:
    label: str
    horizon_steps: int
    order: tuple[str, ...]
    steps: tuple[StepSnapshot, ...]  # steps 0..T
    model_id: str  # identity of the exact model that produced this result (engine.identity.model_id)

    @property
    def records(self) -> tuple[CausalRecord, ...]:
        return tuple(record for snapshot in self.steps for record in snapshot.records)

    def to_canonical(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "model_id": self.model_id,
            "horizon_steps": self.horizon_steps,
            "order": list(self.order),
            "steps": [
                {
                    "step": snapshot.step,
                    "nodes": [
                        {
                            "node_id": s.node_id,
                            "capacity_bp": s.capacity_bp,
                            "operating_state": s.operating_state.value,
                            "dependency_bp": s.dependency_bp,
                            "damage_level_bp": s.damage_level_bp,
                            "base_capacity_bp": s.base_capacity_bp,
                            "backup_state": s.backup_state.value,
                            "backup_remaining_endurance_steps": s.backup_remaining_endurance_steps,
                        }
                        for s in snapshot.nodes
                    ],
                    "records": [record.to_dict() for record in snapshot.records],
                }
                for snapshot in self.steps
            ],
        }


def _reject_floats(value: Any, path: str = "$") -> None:
    if isinstance(value, float):
        raise TypeError(f"canonical output must not contain floating-point values (at {path})")
    if isinstance(value, dict):
        for key, item in value.items():
            _reject_floats(item, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _reject_floats(item, f"{path}[{index}]")


def canonical_json(data: Any) -> str:
    """Fixed canonical JSON (§17.2): sorted keys, no whitespace, UTF-8 text.
    Accepts a SimulationResult or plain data; floating-point values raise TypeError."""
    if isinstance(data, SimulationResult):
        data = data.to_canonical()
    _reject_floats(data)
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def classify(capacity_bp: int, node: Node) -> OperatingState:
    """§4.3: C < F is FAILED, F <= C < O is DEGRADED, C >= O is OPERATIONAL."""
    if capacity_bp < node.failure_threshold_bp:
        return OperatingState.FAILED
    if capacity_bp < node.operating_threshold_bp:
        return OperatingState.DEGRADED
    return OperatingState.OPERATIONAL


def backup_transition(
    state: BackupState, endurance: int | None, dependency_bp: int, threshold_bp: int
) -> tuple[BackupState, int | None, bool, TransitionType | None]:
    """§8.2 rules 1-7, first match wins. Returns (new state, new endurance,
    supports node this step, record type or None)."""
    if state is BackupState.DISABLED:
        return state, None, False, None  # rule 1
    if state is BackupState.EXHAUSTED:
        return state, 0, False, None  # rule 2
    if endurance is None:
        raise ValueError("an enabled backup needs remaining endurance")
    if dependency_bp >= threshold_bp:
        if state is BackupState.ACTIVE:
            return BackupState.STANDBY, endurance, False, TransitionType.BACKUP_DEACTIVATED  # rule 3
        return BackupState.STANDBY, endurance, False, None  # rule 4
    if endurance > 0:
        if state is BackupState.STANDBY:
            return BackupState.ACTIVE, endurance - 1, True, TransitionType.BACKUP_ACTIVATED  # rule 5
        return BackupState.ACTIVE, endurance - 1, True, TransitionType.BACKUP_CONTINUED  # rule 6
    return BackupState.EXHAUSTED, 0, False, TransitionType.BACKUP_EXHAUSTED  # rule 7


class UnexplainedTransitionError(RuntimeError):
    """A node's dependency, effective capacity or operating state changed with no causal parent.

    The engine never invents a cause (SEMANTICS.md §12, §19.4), so the run is rejected.
    For validated v1 input this happens only when the declared step-0 state is internally
    inconsistent: some node's initial_capacity_bp differs from the capacity its own base
    capacity and dependencies produce at step 1 with no event, repair or backup change, i.e.
    C_i(0) != floor(B_i(0) * D_i(0) / 10000) where D_i(0) comes from the declared C(0)
    [CONFIRM-5]. Example: upstream A initial 6000 on a zero-delay AND edge, downstream B
    initial 10000. Fix the declared initial capacities so that they are consistent."""


def _deps_at_step_zero(graph: DependencyGraph, capacities: dict[str, int]) -> dict[str, int]:
    issues: list = []
    result = {}
    for node_id in graph.order:
        evaluated = _evaluate(graph, node_id, 0, capacities, {}, issues)
        if evaluated is None:
            raise EvaluationInputError(issues)
        result[node_id] = evaluated.dependency_bp
    return result


def simulate(graph: DependencyGraph, scenario: Scenario) -> SimulationResult:
    """Run steps 0..scenario.horizon_steps. Inputs must come from build_graph/validate_model and parse_scenario."""
    nodes = graph.nodes
    inbound = {
        node_id: tuple(sorted(edge.id for group in graph.groups[node_id] for edge in group.edges))
        for node_id in nodes
    }

    # Schedules keyed by (step, node).
    persistent_at: dict[tuple[int, str], list] = defaultdict(list)
    temporary_start: dict[tuple[int, str], list] = defaultdict(list)
    temporary_end: dict[tuple[int, str], list] = defaultdict(list)
    repairs_at: dict[tuple[int, str], list] = defaultdict(list)
    for event in scenario.events:
        for target in event.target_ids:
            if event.damage_mode is DamageMode.PERSISTENT:
                persistent_at[(event.start_step, target)].append(event)
            else:
                temporary_start[(event.start_step, target)].append(event)
                temporary_end[(event.end_step, target)].append(event)
    for repair in scenario.repairs:
        repairs_at[(repair.completion_step, repair.target_id)].append(repair)

    # Step 0, declared.
    C = {node_id: node.initial_capacity_bp for node_id, node in nodes.items()}
    P = dict(C)
    B = dict(C)
    D = _deps_at_step_zero(graph, C)
    state = {node_id: classify(C[node_id], node) for node_id, node in nodes.items()}
    backup = {node_id: BackupState.STANDBY if node.backup_enabled else BackupState.DISABLED for node_id, node in nodes.items()}
    endurance = {node_id: node.backup_endurance_steps if node.backup_enabled else None for node_id, node in nodes.items()}
    temporary: dict[str, dict[str, tuple[int, str]]] = {node_id: {} for node_id in nodes}  # event -> (remaining, start record)
    history = {0: dict(C)}
    by_id: dict[str, CausalRecord] = {}
    capacity_record: dict[tuple[int, str], str] = {}  # (step, node) -> CAPACITY_STATE_CHANGE record
    last_dependency_record: dict[str, str] = {}
    last_consuming_record: dict[str, str] = {}

    snapshots = [_snapshot(0, nodes, C, state, D, P, B, backup, endurance, [])]

    for t in range(1, scenario.horizon_steps + 1):
        new = {"C": {}, "P": {}, "B": {}, "D": {}, "state": {}, "backup": {}, "endurance": {}, "temporary": {}}
        step_records: list[CausalRecord] = []
        pending_dependency: dict[str, str] = {}
        pending_consuming: dict[str, str] = {}

        for node_id in graph.order:
            node = nodes[node_id]
            rule = graph.governing_rule(node_id)
            records: list[CausalRecord] = []

            def common(transition, parents=(), edges=(), events=(), code=None, rule_type=None):
                n = len(records) + 1
                return dict(
                    record_id=f"R-{t}-{node_id}-{n}", step=t, node_id=node_id, n=n,
                    transition_type=transition, rule_type=rule_type,
                    triggering_event_ids=tuple(events),
                    parent_record_ids=tuple(sorted(parents, key=lambda rid: by_id[rid].sort_key())),
                    dependency_edge_ids=tuple(sorted(edges)),
                    explanation_code=code or ExplanationCode(transition.value),
                )

            def emit(record: CausalRecord) -> CausalRecord:
                records.append(record)
                by_id[record.record_id] = record
                return record

            # Phases 1-2: damage, repairs, base capacity (§9.3, §10, §7.1).
            p_prev, b_prev = P[node_id], B[node_id]
            # Repairs completing at t are processed in ascending repair ID. Each one that raises
            # the level gets its own record; the final level is the largest restoration [CONFIRM-1].
            raising, restored = [], p_prev
            for repair in sorted(repairs_at.get((t, node_id), []), key=lambda r: r.id):
                if repair.restoration_capacity_bp > restored:
                    raising.append((repair, restored, repair.restoration_capacity_bp))
                    restored = repair.restoration_capacity_bp
            persistent = persistent_at.get((t, node_id), [])
            p_new = min([restored] + [e.remaining_capacity_bp for e in persistent])
            effects = dict(temporary[node_id])
            ending = sorted(temporary_end.get((t, node_id), []), key=lambda e: (e.start_step, e.id))
            removed = [(event, effects.pop(event.id)) for event in ending if event.id in effects]
            starting = temporary_start.get((t, node_id), [])
            b_new = min([p_new] + [rem for rem, _ in effects.values()] + [e.remaining_capacity_bp for e in starting])

            # 1. EVENT_DAMAGE: persistent events below the post-repair level, and temporary effects that start.
            damaging = [e for e in persistent if e.remaining_capacity_bp < restored] + list(starting)
            for event in sorted(damaging, key=lambda e: (e.start_step, e.id)):
                if event.damage_mode is DamageMode.PERSISTENT:
                    levels = (restored, p_new)
                    code = ExplanationCode.EVENT_PERSISTENT_DAMAGE
                else:
                    levels = (BP_MAX, event.remaining_capacity_bp)
                    code = ExplanationCode.EVENT_TEMPORARY_DAMAGE
                record = emit(EventDamageRecord(
                    **common(TransitionType.EVENT_DAMAGE, events=[event.id], code=code),
                    event_id=event.id, damage_mode=event.damage_mode.value,
                    previous_damage_level_bp=levels[0], new_damage_level_bp=levels[1],
                    previous_base_capacity_bp=b_prev, new_base_capacity_bp=b_new,
                ))
                if event.damage_mode is DamageMode.TEMPORARY:
                    effects[event.id] = (event.remaining_capacity_bp, record.record_id)

            # 2. EVENT_EFFECT_REMOVED.
            for event, (remaining, start_record) in removed:
                emit(EventDamageRecord(
                    **common(TransitionType.EVENT_EFFECT_REMOVED, parents=[start_record], events=[event.id],
                             code=ExplanationCode.EVENT_TEMPORARY_EFFECT_ENDED),
                    event_id=event.id, damage_mode=event.damage_mode.value,
                    previous_damage_level_bp=remaining, new_damage_level_bp=BP_MAX,
                    previous_base_capacity_bp=b_prev, new_base_capacity_bp=b_new,
                ))

            # 3. REPAIR_COMPLETED: one per repair that raised the level, in ascending repair ID.
            #    Restoration levels are sequential; base capacity fields are B(t-1) and B(t) of the step.
            for repair, level_before, level_after in raising:
                    emit(RepairCompletedRecord(
                        **common(TransitionType.REPAIR_COMPLETED),
                        action_id=repair.id, repair_start_step=repair.start_step, completion_step=t,
                        previous_restoration_level_bp=level_before, new_restoration_level_bp=level_after,
                        previous_base_capacity_bp=b_prev, new_base_capacity_bp=b_new,
                    ))

            # Phase 4: dependency availability D(t) from upstream C(t) and committed history.
            issues: list = []
            evaluated = _evaluate(graph, node_id, t, new["C"], history, issues)
            if evaluated is None:
                raise EvaluationInputError(issues)
            d_new = evaluated.dependency_bp

            # 4. DEPENDENCY_CHANGE.
            dependency_record = None
            if d_new != D[node_id]:
                parents, edges = [], []
                for group in evaluated.groups:
                    for item in group.inputs:
                        previous_read = t - 1 if item.propagation_delay_steps == 0 else max(0, t - 1 - item.propagation_delay_steps)
                        if item.capacity_bp != history[previous_read][item.source_id]:
                            cause = capacity_record.get((item.read_step, item.source_id))
                            if cause is None:
                                raise UnexplainedTransitionError(f"input {item.edge_id} of {node_id} changed at step {t} without a record")
                            parents.append(cause)
                            edges.append(item.edge_id)
                if not parents:
                    raise UnexplainedTransitionError(f"dependency of {node_id} changed at step {t} without a changed input")
                dependency_record = emit(DependencyChangeRecord(
                    **common(TransitionType.DEPENDENCY_CHANGE, parents=parents, edges=edges,
                             code=ExplanationCode.UPSTREAM_CAPACITY_CHANGED, rule_type=rule),
                    previous_dependency_bp=D[node_id], new_dependency_bp=d_new,
                ))
                pending_dependency[node_id] = dependency_record.record_id

            # 5. Backup (§8.2), tentative until commit.
            b_state, b_endurance, supports, transition = backup_transition(
                backup[node_id], endurance[node_id], d_new, node.backup_activation_threshold_bp)
            backup_record = None
            if transition is not None:
                parents = [dependency_record.record_id] if dependency_record else []
                code = ExplanationCode(transition.value)
                if transition in (TransitionType.BACKUP_CONTINUED, TransitionType.BACKUP_EXHAUSTED):
                    parents.append(last_consuming_record[node_id])
                if (transition is TransitionType.BACKUP_ACTIVATED and dependency_record is None
                        and node_id not in last_dependency_record):
                    code = ExplanationCode.INITIAL_DEPENDENCY_BELOW_THRESHOLD  # [CONFIRM-7]
                backup_record = emit(BackupRecord(
                    **common(transition, parents=parents, edges=inbound[node_id], code=code, rule_type=rule),
                    previous_backup_state=backup[node_id], new_backup_state=b_state,
                    previous_remaining_endurance_steps=endurance[node_id], new_remaining_endurance_steps=b_endurance,
                ))
                if transition in (TransitionType.BACKUP_ACTIVATED, TransitionType.BACKUP_CONTINUED):
                    pending_consuming[node_id] = backup_record.record_id

            # Effective capacity (§7.3) and operating state (§4.3).
            supplied = max(d_new, node.backup_capacity_bp) if supports else d_new
            c_new = min(BP_MAX, max(0, b_new * supplied // BP_MAX))
            s_new = classify(c_new, node)

            # 6. CAPACITY_STATE_CHANGE.
            if c_new != C[node_id] or s_new is not state[node_id]:
                parents = [record.record_id for record in records]
                if backup_record is not None and dependency_record is None and node_id in last_dependency_record:
                    parents.append(last_dependency_record[node_id])
                if not parents:
                    raise UnexplainedTransitionError(
                        f"capacity of {node_id} changed at step {t} without a cause; check that the declared "
                        f"initial_capacity_bp values are consistent with their dependencies at step 0")
                edges = sorted({edge for rid in parents for edge in by_id[rid].dependency_edge_ids})
                record = emit(CapacityStateChangeRecord(
                    **common(TransitionType.CAPACITY_STATE_CHANGE, parents=parents, edges=edges,
                             code=ExplanationCode.CAPACITY_STATE_CHANGED, rule_type=rule),
                    previous_capacity_bp=C[node_id], new_capacity_bp=c_new,
                    previous_state=state[node_id], new_state=s_new,
                ))
                capacity_record[(t, node_id)] = record.record_id

            new["C"][node_id], new["P"][node_id], new["B"][node_id], new["D"][node_id] = c_new, p_new, b_new, d_new
            new["state"][node_id], new["backup"][node_id], new["endurance"][node_id] = s_new, b_state, b_endurance
            new["temporary"][node_id] = effects
            step_records.extend(records)

        # Phase 8: commit everything together.
        C, P, B, D = new["C"], new["P"], new["B"], new["D"]
        state, backup, endurance, temporary = new["state"], new["backup"], new["endurance"], new["temporary"]
        last_dependency_record.update(pending_dependency)
        last_consuming_record.update(pending_consuming)
        history[t] = dict(C)
        snapshots.append(_snapshot(t, nodes, C, state, D, P, B, backup, endurance, step_records))

    from engine.identity import model_id  # local import: identity depends on this module

    return SimulationResult(RESULT_LABEL, scenario.horizon_steps, graph.order, tuple(snapshots), model_id(graph))


def _snapshot(step, nodes, C, state, D, P, B, backup, endurance, records) -> StepSnapshot:
    return StepSnapshot(
        step=step,
        nodes=tuple(
            NodeState(node_id, C[node_id], state[node_id], D[node_id], P[node_id], B[node_id],
                      backup[node_id], endurance[node_id])
            for node_id in sorted(nodes)
        ),
        records=tuple(sorted(records, key=lambda record: record.sort_key())),
    )
