"""Factories for explicit, fully specified model data used by the engine tests.

All data here is synthetic test input. Every field is written out; the
factories only save repetition and never fill values the engine would need
to guess.
"""

def make_node(node_id, **overrides):
    node = {
        "id": node_id,
        "name": f"Node {node_id}",
        "kind": "ASSET",
        "nominal_capacity_bp": 10000,
        "initial_capacity_bp": 10000,
        "failure_threshold_bp": 1000,
        "operating_threshold_bp": 8000,
        "service_weight": 0,
        "backup_enabled": False,
        "backup_capacity_bp": 0,
        "backup_endurance_steps": 0,
        "backup_activation_threshold_bp": 0,
        "repairable": True,
        "evidence_status": "SYNTHETIC",
    }
    node.update(overrides)
    return node


def make_edge(edge_id, source, target, rule="AND", group="G1", weight=1, delay=0, required=None, **overrides):
    edge = {
        "id": edge_id,
        "source_id": source,
        "target_id": target,
        "rule_type": rule,
        "input_group": group,
        "weight": weight,
        "propagation_delay_steps": delay,
        "evidence_status": "SYNTHETIC",
    }
    if required is not None:
        edge["required_capacity_bp"] = required
    edge.update(overrides)
    return edge


def golden_model():
    """SEMANTICS.md §18.1, §18.2 and §18.4, transcribed by hand."""
    return {
        "nodes": [
            make_node("GRID", name="Grid supply", kind="SOURCE"),
            make_node("SUB", name="Substation", kind="ASSET"),
            make_node("PUMP", name="Water pump", kind="ASSET", backup_enabled=True, backup_capacity_bp=10000,
                      backup_endurance_steps=2, backup_activation_threshold_bp=10000),
            make_node("WATER", name="Water service", kind="SERVICE", failure_threshold_bp=2000, service_weight=1),
            make_node("HOSP", name="Hospital service", kind="FACILITY", failure_threshold_bp=3000, service_weight=2),
        ],
        "edges": [
            make_edge("E1", "GRID", "SUB", rule="CAPACITY_RATIO", required=10000),
            make_edge("E2", "SUB", "PUMP", rule="CAPACITY_RATIO", required=10000),
            make_edge("E3", "PUMP", "WATER", rule="CAPACITY_RATIO", required=10000),
            make_edge("E4", "WATER", "HOSP", rule="CAPACITY_RATIO", required=10000),
        ],
    }

def make_event(event_id, targets, start, duration, remaining, mode="PERSISTENT", event_type="TEST"):
    return {
        "id": event_id,
        "event_type": event_type,
        "start_step": start,
        "duration_steps": duration,
        "target_ids": list(targets),
        "damage_effect": {"remaining_capacity_bp": remaining},
        "damage_mode": mode,
    }


def make_repair(repair_id, target, start, duration, restoration, cost=0):
    return {
        "id": repair_id,
        "target_id": target,
        "start_step": start,
        "duration_steps": duration,
        "restoration_capacity_bp": restoration,
        "cost": cost,
    }


def make_scenario(horizon, events=(), repairs=()):
    return {"horizon_steps": horizon, "events": list(events), "repairs": list(repairs)}


def make_model(nodes, edges=()):
    return {"nodes": list(nodes), "edges": list(edges)}
