"""The engine must import and run with no backend, web, database or LLM packages."""

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

SCRIPT = r"""
import sys

BLOCKED = {"fastapi", "starlette", "pydantic", "uvicorn", "httpx", "dotenv", "motor", "pymongo",
           "sqlalchemy", "openai", "anthropic", "emergentintegrations", "langchain", "api", "server"}

class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in BLOCKED:
            raise ImportError(f"blocked: {name}")
        return None

sys.meta_path.insert(0, Block())

import engine
base = {"name": "n", "kind": "ASSET", "nominal_capacity_bp": 10000, "initial_capacity_bp": 10000,
        "failure_threshold_bp": 1000, "operating_threshold_bp": 8000, "service_weight": 0,
        "backup_enabled": False, "backup_capacity_bp": 0, "backup_endurance_steps": 0,
        "backup_activation_threshold_bp": 0, "repairable": True, "evidence_status": "SYNTHETIC"}
graph = engine.validate_model({
    "nodes": [dict(base, id="A"), dict(base, id="B")],
    "edges": [{"id": "E1", "source_id": "A", "target_id": "B", "rule_type": "CAPACITY_RATIO",
               "input_group": "G1", "weight": 1, "propagation_delay_steps": 0,
               "evidence_status": "SYNTHETIC", "required_capacity_bp": 8000}],
})
print(engine.evaluate_dependencies(graph, 1, {"A": 6000}, {}).dependency_bp("B"))
result = engine.run_simulation(
    {"nodes": [dict(base, id="A")], "edges": []},
    {"horizon_steps": 2, "repairs": [], "events": [
        {"id": "F", "event_type": "FLOOD", "start_step": 1, "duration_steps": 1, "target_ids": ["A"],
         "damage_effect": {"remaining_capacity_bp": 0}, "damage_mode": "PERSISTENT"}]},
)
print(result.steps[2].node("A").capacity_bp, len(result.records), len(engine.canonical_json(result)) > 0)
model = {"nodes": [dict(base, id="A"), dict(base, id="S", kind="SERVICE", service_weight=1)],
         "edges": [{"id": "E1", "source_id": "A", "target_id": "S", "rule_type": "AND", "input_group": "G1",
                    "weight": 1, "propagation_delay_steps": 0, "evidence_status": "SYNTHETIC"}]}
scenario = {"horizon_steps": 2, "events": [], "repairs": []}
g = engine.validate_model(model)
ks = engine.keystone_analysis(g, engine.parse_scenario(scenario, g))
cf = engine.run_counterfactuals(model, scenario, [{"id": "CF", "modifications": []}])
print([(e.node_id, e.impact_score) for e in ks.entries], cf.comparisons[0].avoided_service_loss)
opt = engine.optimize_interventions(model, scenario, {"budget": 0, "candidates": []})
ev = engine.evidence_summary(g, engine.parse_scenario(scenario, g))
print(opt.status, ev.to_canonical()["coverage"]["synthetic"], engine.load_example("flood_cascade")["label"][:9])
"""


def test_engine_and_simulation_run_without_external_packages():
    result = subprocess.run([sys.executable, "-c", SCRIPT], cwd=REPO_ROOT, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert result.stdout.split("\n")[:4] == ["7500", "0 2 True", "[('A', 20000), ('S', 20000)] 0", "NO_CANDIDATES 3 SIMULATED"]  # floor(6000*10000/8000); A damaged: 2 records at step 1
