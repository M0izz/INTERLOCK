import { useCallback, useEffect, useMemo, useState } from "react";
import { apiPost } from "../lib/api";
import type { SimulationResponse } from "../lib/types";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { ErrorPanel, Identity, Kpis, ResultLabel, RunButton, Table, show } from "../components/ui/Engine";
import { TopologyDag } from "./InputPages";
import { CausalChain, FixtureNotice, StepScrubber, ancestorsOf, clampStep, nodeStepAt, severityOf, useView } from "../components/dashboard/Fixture";
import { DependencyGraph } from "../components/graph/DependencyGraph";
import { formatBp } from "../data/floodFixture";
import { useRunner } from "../hooks/useRunner";
import { useWorkspace } from "../state/Workspace";

const NODE_COLORS = [
  "var(--color-accent, #3b82f6)",
  "var(--color-healthy, #10b981)",
  "var(--color-warning, #f59e0b)",
  "var(--color-critical, #ef4444)",
  "#a855f7",
  "#06b6d4",
];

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
      <Panel title="Node Capacity Over Time (%)" testId="capacity-chart-panel">
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", marginBottom: "0.6rem" }}>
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
                  padding: "0.2rem 0.55rem",
                  borderRadius: "var(--radius-sm, 6px)",
                  border: "1px solid var(--color-border)",
                  background: hidden ? "transparent" : "var(--color-surface-2)",
                  opacity: hidden ? 0.45 : 1,
                  color: "var(--color-text)",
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
                  <line x1={padL} y1={y} x2={w - padR} y2={y} stroke="var(--color-border)" strokeDasharray="3 3" />
                  <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="10" fill="var(--color-text-muted)">
                    {Math.round(tick / 100)}%
                  </text>
                </g>
              );
            })}
            {steps.map((st, idx) => (
              <text key={st} x={xForIdx(idx)} y={h - 8} textAnchor="middle" fontSize="10" fill="var(--color-text-muted)">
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

      <Panel title="Service Loss per Step" testId="loss-chart-panel">
        <div style={{ overflowX: "auto" }}>
          <svg width={w} height={h} style={{ display: "block" }}>
            {[0, Math.round(maxLoss / 2), maxLoss].map((tick, idx) => {
              const y = padT + plotH - (tick / maxLoss) * plotH;
              return (
                <g key={`${tick}-${idx}`}>
                  <line x1={padL} y1={y} x2={w - padR} y2={y} stroke="var(--color-border)" strokeDasharray="3 3" />
                  <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="10" fill="var(--color-text-muted)">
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
                  <rect
                    x={cx - barW / 2}
                    y={y}
                    width={barW}
                    height={Math.max(2, barH)}
                    rx="3"
                    fill={m.service_loss > 0 ? "var(--color-critical, #ef4444)" : "var(--color-healthy, #10b981)"}
                  />
                  <text x={cx} y={h - 8} textAnchor="middle" fontSize="10" fill="var(--color-text-muted)">
                    t={m.step}
                  </text>
                  {m.service_loss > 0 && (
                    <text x={cx} y={Math.max(12, y - 4)} textAnchor="middle" fontSize="10" fill="var(--color-text)">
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

  const boxW = 168;
  const boxH = 52;

  return (
    <div
      style={{
        marginBottom: "1rem",
        border: "1px solid var(--color-border)",
        borderRadius: "var(--radius-md, 8px)",
        padding: "0.75rem",
        background: "var(--color-surface-2)",
        overflowX: "auto",
      }}
    >
      <svg width={layout.width} height={layout.height} style={{ display: "block" }}>
        <defs>
          <marker id="causal-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
            <path d="M0,0 L0,6 L7,3 z" fill="var(--color-warning, #f59e0b)" />
          </marker>
        </defs>
        {layout.sortedSteps.map((st, idx) => (
          <text key={st} x={20 + idx * 210 + boxW / 2} y="16" textAnchor="middle" fontSize="11" fontWeight="700" fill="var(--color-text-muted)">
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
                stroke="var(--color-warning, #f59e0b)"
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
              <rect width={boxW} height={boxH} rx="6" fill="var(--color-surface-1)" stroke="var(--color-border)" />
              <text x="10" y="18" fontSize="11.5" fontWeight="700" fill="var(--color-text)">
                {rec.node_id} · {rec.transition_type}
              </text>
              <text x="10" y="34" fontSize="10" fill="var(--color-text-muted)">
                {rec.explanation_code}
              </text>
              <text x="10" y="46" fontSize="9.5" fill="var(--color-text-muted)">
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
  const { texts, results, setResult } = useWorkspace();
  const { busy, error, run } = useRunner();
  const [selectedStep, setSelectedStep] = useState(0);
  const [playing, setPlaying] = useState(false);

  const simulate = () =>
    run(
      (input) =>
        apiPost<SimulationResponse>("/api/v1/simulations", {
          model: input("model"),
          scenario: input("scenario"),
          evidence: input("evidence"),
        }),
      (r) => {
        setResult("simulation", r);
        setSelectedStep(0);
      },
    );

  const sim = results.simulation;
  const maxStep = sim && sim.result.steps.length > 0 ? sim.result.steps[sim.result.steps.length - 1].step : 0;

  useEffect(() => {
    if (!playing || !sim) return;
    const id = window.setInterval(() => {
      setSelectedStep((prev) => (prev >= maxStep ? 0 : prev + 1));
    }, 1000);
    return () => window.clearInterval(id);
  }, [playing, sim, maxStep]);

  const parsedModel = useMemo(() => {
    try {
      return JSON.parse(texts.model) as {
        nodes?: { id: string; name?: string; kind?: string; nominal_capacity_bp?: number; operating_threshold_bp?: number; backup_enabled?: boolean }[];
        edges?: { source_id: string; target_id: string; rule_type?: string; propagation_delay_steps?: number }[];
      };
    } catch {
      return {};
    }
  }, [texts.model]);

  const parsedScenario = useMemo(() => {
    try {
      return JSON.parse(texts.scenario) as unknown;
    } catch {
      return undefined;
    }
  }, [texts.scenario]);
  const view = useView({ sim, model: parsedModel, scenario: parsedScenario });
  const step = clampStep(view, selectedStep);
  const pickStep = useCallback((t: number) => {
    setPlaying(false);
    setSelectedStep(t);
  }, []);

  const liveStates = useMemo(() => {
    if (!sim) return undefined;
    const stepObj = sim.result.steps.find((s) => s.step === selectedStep) ?? sim.result.steps[0];
    if (!stepObj) return undefined;
    const map: Record<string, { capacity_bp: number; operating_state: string }> = {};
    stepObj.nodes.forEach((n) => {
      map[n.node_id] = { capacity_bp: n.capacity_bp, operating_state: n.operating_state };
    });
    return map;
  }, [sim, selectedStep]);

  return (
    <div className="page" data-testid="page-simulations">
      <PageHeader
        eyebrow="INTERLOCK workspace"
        title="Simulations"
        description="Deterministic cascade propagation across the infrastructure topology, service loss impact, and recovery timeline."
      />

      <Panel
        title="Simulation Summary"
        testId="simulation-run-panel"
        actions={<RunButton onClick={simulate} busy={busy} label="Run simulation" testId="run-simulation-btn" />}
      >
        <ErrorPanel error={error} />
        {!sim && !error && <p className="muted">No simulation run yet.</p>}
        {sim && (
          <div data-testid="simulation-result">
            <ResultLabel label={sim.label} />
            <Kpis
              items={[
                { label: "Total service loss", value: sim.metrics.total_service_loss, testId: "kpi-total-service-loss" },
                { label: "Monitored services", value: sim.metrics.service_node_ids.join(", ") || "none", testId: "kpi-services" },
                { label: "Full recovery step", value: show(sim.metrics.full_recovery_step), testId: "kpi-full-recovery" },
                { label: "Causal transitions", value: sim.result.steps.reduce((n, s) => n + s.records.length, 0), testId: "kpi-record-count" },
              ]}
            />
            <details style={{ marginTop: "0.75rem" }}>
              <summary style={{ cursor: "pointer", fontSize: "0.82rem", fontWeight: 600 }}>
                Deterministic Run Provenance ({sim.run_id.slice(0, 12)}…)
              </summary>
              <div style={{ marginTop: "0.5rem" }}>
                <Identity items={[["run_id", sim.run_id], ["result_hash", sim.result_hash], ["model_id", sim.result.model_id]]} />
              </div>
            </details>
          </div>
        )}
      </Panel>

      {sim && (
        <>
          <Panel
            title={`Interactive Cascade Replay — Step t = ${selectedStep}`}
            testId="cascade-replay-panel"
            actions={
              <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                <button type="button" className="button" onClick={() => setPlaying((p) => !p)}>
                  {playing ? "Pause" : "Play Cascade"}
                </button>
                <input
                  type="range"
                  min={0}
                  max={maxStep}
                  value={selectedStep}
                  onChange={(e) => {
                    setPlaying(false);
                    setSelectedStep(Number(e.target.value));
                  }}
                />
              </div>
            }
          >
            <TopologyDag nodes={parsedModel.nodes ?? []} edges={parsedModel.edges ?? []} liveStates={liveStates} />
          </Panel>

          <CapacityAndLossCharts sim={sim} />

          <Panel title="Service Metrics per Step" testId="metrics-panel">
            <Table
              testId="metrics-table"
              head={["Step", "Service Loss", "Cumulative Loss", "Failed Services", "Affected Service IDs"]}
              rows={sim.metrics.steps.map((s) => [
                `t=${s.step}`,
                s.service_loss,
                s.cumulative_service_loss,
                s.failed_service_count,
                s.failed_service_ids.join(", ") || "—",
              ])}
            />
          </Panel>

          <Panel eyebrow="Engine output" title="State matrix" testId="runs-matrix-panel">
            <div className="table-wrap">
              <table className="matrix" data-testid="runs-state-matrix">
                <thead>
                  <tr>
                    <th>Node</th>
                    {view.steps.map((s) => (
                      <th key={s.t} data-current={s.t === step}>t{s.t}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {view.nodes.map((n) => (
                    <tr key={n.id}>
                      <th scope="row"><code>{n.id}</code></th>
                      {view.steps.map((s) => {
                        const cell = nodeStepAt(view, n.id, s.t);
                        return (
                          <td key={s.t} data-severity={severityOf(cell)} data-current={s.t === step} data-testid={`matrix-${n.id}-${s.t}`}>
                            <span className="matrix__value">{formatBp(cell.capacity)}</span>
                            <span className="matrix__state">{cell.state}</span>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                  <tr className="matrix__metric">
                    <th scope="row">L(t)</th>
                    {view.steps.map((s) => <td key={s.t}>{s.loss === null ? "—" : formatBp(s.loss)}</td>)}
                  </tr>
                  <tr className="matrix__metric">
                    <th scope="row">L_total</th>
                    {view.steps.map((s) => <td key={s.t}>{s.cumulative === null ? "—" : formatBp(s.cumulative)}</td>)}
                  </tr>
                  {view.nodes.filter((n) => n.backup.enabled).map((n) => (
                    <tr className="matrix__metric" key={n.id}>
                      <th scope="row">{n.id} backup</th>
                      {view.steps.map((s) => {
                        const cell = nodeStepAt(view, n.id, s.t);
                        return <td key={s.t}>{cell.backupState} · {show(cell.backupEndurance)}</td>;
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <StepScrubber step={step} onChange={pickStep} sim={sim} model={parsedModel} scenario={parsedScenario} />
          </Panel>
        </>
      )}
    </div>
  );
}

export function CausalExplorerPage() {
  const { texts, results, setResult } = useWorkspace();
  const { busy, error, run } = useRunner();
  const sim = results.simulation;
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

  const model = useMemo(() => {
    try {
      return JSON.parse(texts.model) as unknown;
    } catch {
      return undefined;
    }
  }, [texts.model]);
  const scenario = useMemo(() => {
    try {
      return JSON.parse(texts.scenario) as unknown;
    } catch {
      return undefined;
    }
  }, [texts.scenario]);
  const live = { sim, model, scenario };
  const view = useView(live);

  const [activeId, setActiveId] = useState<string | null>(null);
  // Selected record, or the last record of the run until one is picked.
  const active = view.records.find((r) => r.id === activeId) ?? view.records[view.records.length - 1];
  // Ancestors are derived from parent_record_ids of the records being shown.
  const ancestors = useMemo(() => (active ? ancestorsOf(view.records, active.id) : new Set<string>()), [view.records, active]);

  return (
    <div className="page" data-testid="page-causal-explorer">
      <PageHeader
        eyebrow="INTERLOCK workspace"
        title="Causal Explorer"
        description="Causal records of the latest simulation, parents before children. Select a record to trace its ancestors back to the triggering event."
      />
      <FixtureNotice sim={sim} />

      <Panel
        title="Causal Propagation"
        testId="causal-propagation-panel"
        actions={<RunButton onClick={simulate} busy={busy} label="Run simulation" testId="run-simulation-btn" />}
      >
        <ErrorPanel error={error} />
        {sim ? <CausalChainGraph sim={sim} /> : <p className="muted">Showing the reference fixture until a simulation has run.</p>}
      </Panel>

      <div className="explorer">
        <Panel eyebrow={`${view.records.length} records`} title="Records · causal order" testId="causal-records-panel">
          <CausalChain records={view.records} activeId={active?.id} highlight={ancestors} onSelect={(r) => setActiveId(r.id)} testId="causal-explorer-chain" />
        </Panel>
        {active && (
          <div className="explorer__side">
            <Panel eyebrow="Selected record" title={active.id} testId="causal-detail-panel">
              <dl className="kv kv--wide">
                <div><dt>Type</dt><dd>{active.type}</dd></div>
                <div><dt>Step · node</dt><dd>t{active.step} · {active.nodeId}</dd></div>
                <div><dt>Change</dt><dd>{active.change}</dd></div>
                <div><dt>Rule type</dt><dd>{active.ruleType ?? "null"}</dd></div>
                <div><dt>Parents</dt><dd>{active.parents.join(", ") || "—"}</dd></div>
                <div><dt>Edges</dt><dd>{active.edges.join(", ") || "—"}</dd></div>
                <div><dt>Triggering event</dt><dd>{active.triggeringEvents.join(", ") || "—"}</dd></div>
                <div><dt>Explanation code</dt><dd>{active.code}</dd></div>
              </dl>
              <div className="trace" data-testid="causal-ancestor-trace">
                <span className="overline">Ancestor trace · {ancestors.size} records</span>
                <ol>
                  {view.records.filter((r) => ancestors.has(r.id) || r.id === active.id).map((r) => (
                    <li key={r.id} data-self={r.id === active.id}>
                      <code>{r.id}</code>
                      <span className="mono-muted">{r.type}</span>
                    </li>
                  ))}
                </ol>
              </div>
            </Panel>
            <Panel eyebrow="Location" title={`Graph at t${active.step}`} testId="causal-graph-panel">
              <DependencyGraph step={active.step} selectedId={active.nodeId} testId="causal-graph" {...live} />
            </Panel>
          </div>
        )}
      </div>
    </div>
  );
}
