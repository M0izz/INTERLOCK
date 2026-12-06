import { apiPost } from "../lib/api";
import type { SimulationResponse } from "../lib/types";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { ErrorPanel, Identity, Kpis, ResultLabel, RunButton, Table, show } from "../components/ui/Engine";
import { useRunner } from "../hooks/useRunner";
import { useWorkspace } from "../state/Workspace";

export function SimulationsPage() {
  const { results, setResult } = useWorkspace();
  const { busy, error, run } = useRunner();
  const simulate = () =>
    run(
      (input) => apiPost<SimulationResponse>("/api/v1/simulations", { model: input("model"), scenario: input("scenario"), evidence: input("evidence") }),
      (r) => setResult("simulation", r),
    );
  const sim = results.simulation;
  return (
    <div data-testid="page-simulations">
      <PageHeader eyebrow="INTERLOCK workspace" title="Simulations" description="Runs the deterministic engine on the current model, scenario and evidence register. Capacities are basis points (10000 = full)." />
      <Panel title="Run" testId="simulation-run-panel" actions={<RunButton onClick={simulate} busy={busy} label="Run simulation" testId="run-simulation-btn" />}>
        <ErrorPanel error={error} />
        {!sim && !error && <p className="muted">No simulation run yet.</p>}
        {sim && (
          <div data-testid="simulation-result">
            <ResultLabel label={sim.label} />
            <Identity items={[["run_id", sim.run_id], ["result_hash", sim.result_hash], ["model_id", sim.result.model_id]]} />
            <Kpis
              items={[
                { label: "Total service loss (weight·bp)", value: sim.metrics.total_service_loss, testId: "kpi-total-service-loss" },
                { label: "Services", value: sim.metrics.service_node_ids.join(", ") || "none", testId: "kpi-services" },
                { label: "Full recovery step", value: show(sim.metrics.full_recovery_step), testId: "kpi-full-recovery" },
                { label: "Causal records", value: sim.result.steps.reduce((n, s) => n + s.records.length, 0), testId: "kpi-record-count" },
              ]}
            />
          </div>
        )}
      </Panel>
      {sim && (
        <>
          <Panel title="Service metrics per step (§13)" testId="metrics-panel">
            <Table
              testId="metrics-table"
              head={["step", "L(t)", "cumulative", "F(t)", "failed services"]}
              rows={sim.metrics.steps.map((s) => [s.step, s.service_loss, s.cumulative_service_loss, s.failed_service_count, s.failed_service_ids.join(", ") || "—"])}
            />
          </Panel>
          <Panel title="Node states per step" testId="node-states-panel">
            <Table
              testId="node-states-table"
              head={["step", "node", "capacity", "state", "dependency", "damage level", "base", "backup", "endurance"]}
              rows={sim.result.steps.flatMap((s) =>
                s.nodes.map((n) => [s.step, n.node_id, n.capacity_bp, n.operating_state, n.dependency_bp, n.damage_level_bp, n.base_capacity_bp, n.backup_state, show(n.backup_remaining_endurance_steps)]),
              )}
            />
          </Panel>
        </>
      )}
    </div>
  );
}

export function CausalExplorerPage() {
  const sim = useWorkspace().results.simulation;
  return (
    <div data-testid="page-causal-explorer">
      <PageHeader eyebrow="INTERLOCK workspace" title="Causal Explorer" description="Causal records produced by the engine for the latest simulation (§12). Parent links are the engine's own." />
      <Panel title="Causal records" testId="causal-records-panel">
        {!sim ? (
          <p className="muted">Run a simulation first.</p>
        ) : (
          <>
            <ResultLabel label={sim.label} />
            <Table
              testId="causal-records-table"
              head={["record", "step", "node", "transition", "explanation", "parents", "events", "edges"]}
              rows={sim.result.steps.flatMap((s) =>
                s.records.map((r) => [
                  <code key="id">{r.record_id}</code>, r.step, r.node_id, r.transition_type, r.explanation_code,
                  r.parent_record_ids.join(", ") || "—", r.triggering_event_ids.join(", ") || "—", r.dependency_edge_ids.join(", ") || "—",
                ]),
              )}
            />
          </>
        )}
      </Panel>
    </div>
  );
}
