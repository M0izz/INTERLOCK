import { useMemo, useState } from "react";
import { apiPost } from "../lib/api";
import type { SimulationResponse } from "../lib/types";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { ErrorPanel, Identity, Kpis, ResultLabel, RunButton, Table, show } from "../components/ui/Engine";
import { useRunner } from "../hooks/useRunner";
import { useWorkspace } from "../state/Workspace";

const NODE_COLORS = ["#00a67d", "#3178c6", "#e06c75", "#e5c07b", "#c678dd", "#56b6c2", "#d19a66"];

function CapacityAndLossCharts({ sim }: { sim: SimulationResponse }) {
  const [hiddenNodes, setHiddenNodes] = useState<Record<string, boolean>>({});

  const { steps, nodeIds, seriesByNode, maxLoss } = useMemo(() => {
    const stepList = sim.result.steps.map((s) => s.step);
    const ids = Array.from(new Set(sim.result.steps.flatMap((s) => s.nodes.map((n) => n.node_id))));
    const byNode: Record<string, { step: number; cap: number }[]> = {};
    ids.forEach((id) => {
      byNode[id] = [];
    });
    sim.result.steps.forEach((s) => {
      s.nodes.forEach((n) => {
        if (byNode[n.node_id]) {
          byNode[n.node_id].push({ step: s.step, cap: n.capacity_bp });
        }
      });
    });
    const peakLoss = Math.max(1, ...sim.metrics.steps.map((s) => s.service_loss));
    return { steps: stepList, nodeIds: ids, seriesByNode: byNode, maxLoss: peakLoss };
  }, [sim]);

  if (steps.length === 0) return null;

  const w = Math.max(460, steps.length * 88 + 80);
  const h = 190;
  const padL = 52;
  const padR = 24;
  const padT = 18;
  const padB = 28;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const xForIdx = (i: number) => padL + (steps.length === 1 ? plotW / 2 : (i / (steps.length - 1)) * plotW);
  const yForCap = (cap: number) => padT + plotH - (Math.max(0, Math.min(10000, cap)) / 10000) * plotH;

  const toggleNode = (id: string) => setHiddenNodes((prev) => ({ ...prev, [id]: !prev[id] }));

  return (
    <div style={{ display: "grid", gap: "1rem", gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))", marginBottom: "1rem" }}>
      <Panel title="Node Capacity Trajectories (bp)" testId="capacity-chart-panel">
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", marginBottom: "0.5rem" }}>
          {nodeIds.map((id, idx) => {
            const color = NODE_COLORS[idx % NODE_COLORS.length];
            const hidden = Boolean(hiddenNodes[id]);
            return (
              <button
                key={id}
                type="button"
                onClick={() => toggleNode(id)}
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "0.35rem",
                  padding: "0.2rem 0.5rem",
                  borderRadius: "4px",
                  border: "1px solid #3a4046",
                  background: hidden ? "transparent" : "#1c2024",
                  opacity: hidden ? 0.45 : 1,
                  color: "#f0f4f8",
                  fontSize: "0.78rem",
                  cursor: "pointer",
                }}
              >
                <span style={{ width: 9, height: 9, borderRadius: "50%", background: color }} />
                {id}
              </button>
            );
          })}
        </div>
        <div style={{ overflowX: "auto" }}>
          <svg width={w} height={h} style={{ display: "block" }}>
            {[0, 5000, 10000].map((tick) => {
              const y = yForCap(tick);
              return (
                <g key={tick}>
                  <line x1={padL} y1={y} x2={w - padR} y2={y} stroke="#2c3135" strokeDasharray="3 3" />
                  <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="10" fill="#9aa4ad">
                    {tick}
                  </text>
                </g>
              );
            })}
            {steps.map((st, idx) => (
              <text key={st} x={xForIdx(idx)} y={h - 8} textAnchor="middle" fontSize="10" fill="#9aa4ad">
                t={st}
              </text>
            ))}
            {nodeIds.map((id, idx) => {
              if (hiddenNodes[id]) return null;
              const color = NODE_COLORS[idx % NODE_COLORS.length];
              const pts = seriesByNode[id] ?? [];
              const pathD = pts
                .map((p, i) => {
                  const stepIdx = steps.indexOf(p.step);
                  return `${i === 0 ? "M" : "L"} ${xForIdx(stepIdx)} ${yForCap(p.cap)}`;
                })
                .join(" ");
              return (
                <g key={id}>
                  <path d={pathD} fill="none" stroke={color} strokeWidth="2.2" />
                  {pts.map((p) => {
                    const stepIdx = steps.indexOf(p.step);
                    return <circle key={p.step} cx={xForIdx(stepIdx)} cy={yForCap(p.cap)} r="3.5" fill={color} />;
                  })}
                </g>
              );
            })}
          </svg>
        </div>
      </Panel>

      <Panel title="Service Loss per Step L(t)" testId="loss-chart-panel">
        <div style={{ overflowX: "auto" }}>
          <svg width={w} height={h} style={{ display: "block" }}>
            {[0, Math.round(maxLoss / 2), maxLoss].map((tick, idx) => {
              const y = padT + plotH - (tick / maxLoss) * plotH;
              return (
                <g key={`${tick}-${idx}`}>
                  <line x1={padL} y1={y} x2={w - padR} y2={y} stroke="#2c3135" strokeDasharray="3 3" />
                  <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="10" fill="#9aa4ad">
                    {tick}
                  </text>
                </g>
              );
            })}
            {sim.metrics.steps.map((m, idx) => {
              const stepIdx = steps.indexOf(m.step);
              const cx = xForIdx(stepIdx >= 0 ? stepIdx : idx);
              const barW = Math.min(36, Math.max(16, plotW / (steps.length * 1.8)));
              const barH = (m.service_loss / maxLoss) * plotH;
              const y = padT + plotH - barH;
              return (
                <g key={m.step}>
                  <rect x={cx - barW / 2} y={y} width={barW} height={Math.max(2, barH)} rx="3" fill={m.service_loss > 0 ? "#e06c75" : "#00a67d"} />
                  <text x={cx} y={h - 8} textAnchor="middle" fontSize="10" fill="#9aa4ad">
                    t={m.step}
                  </text>
                  {m.service_loss > 0 && (
                    <text x={cx} y={Math.max(12, y - 4)} textAnchor="middle" fontSize="10" fill="#f0f4f8">
                      {m.service_loss}
                    </text>
                  )}
                </g>
              );
            })}
          </svg>
        </div>
      </Panel>
    </div>
  );
}

function CausalChainGraph({ sim }: { sim: SimulationResponse }) {
  const layout = useMemo(() => {
    const byStep = new Map<number, SimulationResponse["result"]["steps"][number]["records"]>();
    sim.result.steps.forEach((s) => {
      if (s.records.length > 0) {
        byStep.set(s.step, s.records);
      }
    });
    const sortedSteps = Array.from(byStep.keys()).sort((a, b) => a - b);
    const colW = 210;
    const rowH = 74;
    const positions = new Map<string, { x: number; y: number }>();
    let maxRows = 1;

    sortedSteps.forEach((step, colIdx) => {
      const recs = byStep.get(step) ?? [];
      maxRows = Math.max(maxRows, recs.length);
      recs.forEach((r, rowIdx) => {
        positions.set(r.record_id, { x: 20 + colIdx * colW, y: 32 + rowIdx * rowH });
      });
    });

    const allRecords = sortedSteps.flatMap((st) => byStep.get(st) ?? []);
    return {
      sortedSteps,
      allRecords,
      positions,
      width: Math.max(520, sortedSteps.length * colW + 30),
      height: Math.max(140, maxRows * rowH + 46),
    };
  }, [sim]);

  if (layout.allRecords.length === 0) return null;

  const boxW = 164;
  const boxH = 52;

  return (
    <div style={{ marginBottom: "1rem", border: "1px solid #2c3135", borderRadius: "8px", padding: "0.75rem", background: "#14171a", overflowX: "auto" }}>
      <svg width={layout.width} height={layout.height} style={{ display: "block" }}>
        <defs>
          <marker id="causal-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
            <path d="M0,0 L0,6 L7,3 z" fill="#e5c07b" />
          </marker>
        </defs>
        {layout.sortedSteps.map((st, idx) => (
          <text key={st} x={20 + idx * 210 + boxW / 2} y="16" textAnchor="middle" fontSize="11" fontWeight="700" fill="#9aa4ad">
            Step {st}
          </text>
        ))}
        {layout.allRecords.flatMap((rec) =>
          rec.parent_record_ids.map((pid) => {
            const src = layout.positions.get(pid);
            const dst = layout.positions.get(rec.record_id);
            if (!src || !dst) return null;
            return (
              <line
                key={`${pid}->${rec.record_id}`}
                x1={src.x + boxW}
                y1={src.y + boxH / 2}
                x2={dst.x - 4}
                y2={dst.y + boxH / 2}
                stroke="#e5c07b"
                strokeWidth="1.6"
                markerEnd="url(#causal-arrow)"
              />
            );
          })
        )}
        {layout.allRecords.map((rec) => {
          const pos = layout.positions.get(rec.record_id);
          if (!pos) return null;
          return (
            <g key={rec.record_id} transform={`translate(${pos.x}, ${pos.y})`}>
              <rect width={boxW} height={boxH} rx="6" fill="#1c2024" stroke="#3a4046" />
              <text x="10" y="18" fontSize="11.5" fontWeight="700" fill="#f0f4f8">
                {rec.node_id} · {rec.transition_type}
              </text>
              <text x="10" y="34" fontSize="10" fill="#9aa4ad">
                {rec.explanation_code}
              </text>
              <text x="10" y="46" fontSize="9.5" fill="#6c757d">
                {rec.record_id}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function SimulationsPage() {
  const { results, setResult } = useWorkspace();
  const { busy, error, run } = useRunner();

  const simulate = () =>
    run(
      (input) =>
        apiPost<SimulationResponse>("/api/v1/simulations", {
          model: input("model"),
          scenario: input("scenario"),
          evidence: input("evidence"),
        }),
      (r) => setResult("simulation", r),
    );

  const sim = results.simulation;

  return (
    <div data-testid="page-simulations">
      <PageHeader
        eyebrow="INTERLOCK workspace"
        title="Simulations"
        description="Runs the deterministic engine on the current model, scenario and evidence register. Capacities are basis points (10000 = full)."
      />

      <Panel
        title="Run"
        testId="simulation-run-panel"
        actions={<RunButton onClick={simulate} busy={busy} label="Run simulation" testId="run-simulation-btn" />}
      >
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
          <CapacityAndLossCharts sim={sim} />

          <Panel title="Service metrics per step (§13)" testId="metrics-panel">
            <Table
              testId="metrics-table"
              head={["step", "L(t)", "cumulative", "F(t)", "failed services"]}
              rows={sim.metrics.steps.map((s) => [
                s.step,
                s.service_loss,
                s.cumulative_service_loss,
                s.failed_service_count,
                s.failed_service_ids.join(", ") || "—",
              ])}
            />
          </Panel>

          <Panel title="Node states per step" testId="node-states-panel">
            <Table
              testId="node-states-table"
              head={["step", "node", "capacity", "state", "dependency", "damage level", "base", "backup", "endurance"]}
              rows={sim.result.steps.flatMap((s) =>
                s.nodes.map((n) => [
                  s.step,
                  n.node_id,
                  n.capacity_bp,
                  n.operating_state,
                  n.dependency_bp,
                  n.damage_level_bp,
                  n.base_capacity_bp,
                  n.backup_state,
                  show(n.backup_remaining_endurance_steps),
                ]),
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
      <PageHeader
        eyebrow="INTERLOCK workspace"
        title="Causal Explorer"
        description="Causal records produced by the engine for the latest simulation (§12). Parent links are the engine's own."
      />

      <Panel title="Causal records" testId="causal-records-panel">
        {!sim ? (
          <p className="muted">Run a simulation first.</p>
        ) : (
          <>
            <ResultLabel label={sim.label} />
            <CausalChainGraph sim={sim} />
            <Table
              testId="causal-records-table"
              head={["record", "step", "node", "transition", "explanation", "parents", "events", "edges"]}
              rows={sim.result.steps.flatMap((s) =>
                s.records.map((r) => [
                  <code key="id">{r.record_id}</code>,
                  r.step,
                  r.node_id,
                  r.transition_type,
                  r.explanation_code,
                  r.parent_record_ids.join(", ") || "—",
                  r.triggering_event_ids.join(", ") || "—",
                  r.dependency_edge_ids.join(", ") || "—",
                ]),
              )}
            />
          </>
        )}
      </Panel>
    </div>
  );
}
