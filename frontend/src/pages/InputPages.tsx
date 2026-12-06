import { useMemo, useState } from "react";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { ErrorPanel, Identity, JsonEditor, Kpis, ResultLabel, RunButton, Table, show } from "../components/ui/Engine";
import { SYNTHETIC_LABEL } from "../components/ui/SyntheticBadge";
import { ApiError, apiPost } from "../lib/api";
import type { ModelValidationResponse } from "../lib/types";
import { useWorkspace } from "../state/Workspace";

interface ModelNode {
  id: string;
  name?: string;
  kind?: string;
  nominal_capacity_bp?: number;
  operating_threshold_bp?: number;
  backup_enabled?: boolean;
}

interface ModelEdge {
  source_id: string;
  target_id: string;
  rule_type?: string;
  propagation_delay_steps?: number;
}

interface ScenarioEvent {
  id: string;
  event_type?: string;
  target_ids?: string[];
  start_step?: number;
  duration_steps?: number;
  damage_mode?: "TEMPORARY" | "PERSISTENT";
  damage_effect?: {
    remaining_capacity_bp?: number;
  };
  [key: string]: unknown;
}

interface ScenarioRepair {
  id?: string;
  target_id?: string;
  start_step?: number;
  duration_steps?: number;
  restoration_capacity_bp?: number;
  cost?: number;
  [key: string]: unknown;
}

function fmtPct(bp?: number | null): string {
  if (bp === undefined || bp === null) return "—";
  return `${Math.round(bp / 100)}% (${bp} bp)`;
}

function safeParse<T>(raw: string): { ok: true; data: T } | { ok: false; error: string } {
  try {
    return { ok: true, data: JSON.parse(raw) as T };
  } catch (err) {
    return { ok: false, error: err instanceof Error ? err.message : "Invalid JSON" };
  }
}

export function TopologyDag({
  nodes,
  edges,
  liveStates,
}: {
  nodes: ModelNode[];
  edges: ModelEdge[];
  liveStates?: Record<string, { capacity_bp: number; operating_state: string }>;
}) {
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const layout = useMemo(() => {
    const incoming = new Map<string, number>();
    const adj = new Map<string, string[]>();
    nodes.forEach((n) => {
      incoming.set(n.id, 0);
      adj.set(n.id, []);
    });
    edges.forEach((e) => {
      if (incoming.has(e.target_id) && adj.has(e.source_id)) {
        incoming.set(e.target_id, (incoming.get(e.target_id) ?? 0) + 1);
        adj.get(e.source_id)!.push(e.target_id);
      }
    });

    const depth = new Map<string, number>();
    const queue = nodes.filter((n) => (incoming.get(n.id) ?? 0) === 0).map((n) => n.id);
    queue.forEach((id) => depth.set(id, 0));

    while (queue.length > 0) {
      const curr = queue.shift()!;
      const d = depth.get(curr) ?? 0;
      for (const nxt of adj.get(curr) ?? []) {
        depth.set(nxt, Math.max(depth.get(nxt) ?? 0, d + 1));
        queue.push(nxt);
      }
    }
    nodes.forEach((n, idx) => {
      if (!depth.has(n.id)) depth.set(n.id, idx);
    });

    const columns = new Map<number, ModelNode[]>();
    nodes.forEach((n) => {
      const col = depth.get(n.id) ?? 0;
      if (!columns.has(col)) columns.set(col, []);
      columns.get(col)!.push(n);
    });

    const colW = 195;
    const rowH = 102;
    const positions = new Map<string, { x: number; y: number }>();
    let maxCol = 0;
    let maxRow = 1;

    columns.forEach((colNodes, col) => {
      maxCol = Math.max(maxCol, col);
      maxRow = Math.max(maxRow, colNodes.length);
      colNodes.forEach((n, rowIdx) => {
        positions.set(n.id, {
          x: 20 + col * colW,
          y: 20 + rowIdx * rowH,
        });
      });
    });

    return {
      positions,
      width: Math.max(660, (maxCol + 1) * colW + 30),
      height: Math.max(150, maxRow * rowH + 30),
    };
  }, [nodes, edges]);

  if (nodes.length === 0) return null;

  const nodeW = 152;
  const nodeH = 68;
  const selectedNode = nodes.find((n) => n.id === selectedId) ?? null;

  const stateColor = (st?: string) => {
    if (st === "FAILED") return "var(--color-critical, #ef4444)";
    if (st === "DEGRADED") return "var(--color-warning, #f59e0b)";
    return "var(--color-healthy, #10b981)";
  };

  return (
    <div
      style={{
        margin: "0.75rem 0",
        border: "1px solid var(--color-border)",
        borderRadius: "var(--radius-md, 8px)",
        padding: "0.85rem",
        background: "var(--color-surface-2)",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.6rem" }}>
        <span style={{ fontWeight: 600, fontSize: "0.9rem" }}>Dependency Topology (Click node for specs)</span>
        <span className="muted" style={{ fontSize: "0.8rem" }}>{nodes.length} nodes · {edges.length} links</span>
      </div>
      <div style={{ overflowX: "auto" }}>
        <svg width={layout.width} height={layout.height} style={{ display: "block" }}>
          <defs>
            <marker id="dag-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
              <path d="M0,0 L0,6 L7,3 z" fill="var(--color-accent, #3b82f6)" />
            </marker>
          </defs>
          {edges.map((e, i) => {
            const src = layout.positions.get(e.source_id);
            const dst = layout.positions.get(e.target_id);
            if (!src || !dst) return null;
            const x1 = src.x + nodeW;
            const y1 = src.y + nodeH / 2;
            const x2 = dst.x - 4;
            const y2 = dst.y + nodeH / 2;
            const midX = (x1 + x2) / 2;
            const midY = (y1 + y2) / 2 - 6;
            const delay = e.propagation_delay_steps ?? 0;
            return (
              <g key={`${e.source_id}-${e.target_id}-${i}`}>
                <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="var(--color-accent, #3b82f6)" strokeWidth="1.75" markerEnd="url(#dag-arrow)" />
                <text x={midX} y={midY} textAnchor="middle" fontSize="10" fill="var(--color-text-muted, #94a3b8)">
                  {e.rule_type ?? "dep"}{delay > 0 ? ` (+${delay}s)` : ""}
                </text>
              </g>
            );
          })}
          {nodes.map((n) => {
            const pos = layout.positions.get(n.id);
            if (!pos) return null;
            const isSelected = n.id === selectedId;
            const live = liveStates?.[n.id];
            const capBp = live ? live.capacity_bp : (n.nominal_capacity_bp ?? 10000);
            const capPct = Math.min(100, Math.max(0, Math.round((capBp / 10000) * 100)));
            const barColor = stateColor(live?.operating_state);

            return (
              <g
                key={n.id}
                transform={`translate(${pos.x}, ${pos.y})`}
                onClick={() => setSelectedId(isSelected ? null : n.id)}
                style={{ cursor: "pointer" }}
              >
                <rect
                  width={nodeW}
                  height={nodeH}
                  rx="6"
                  fill="var(--color-surface-1, #0f172a)"
                  stroke={isSelected ? "var(--color-accent, #3b82f6)" : barColor}
                  strokeWidth={isSelected ? "2" : "1.25"}
                />
                <text x="10" y="19" fontSize="12" fontWeight="700" fill="var(--color-text, #f8fafc)">
                  {n.id}
                </text>
                <text x={nodeW - 10} y="19" textAnchor="end" fontSize="10.5" fontWeight="600" fill={barColor}>
                  {capPct}%
                </text>
                <text x="10" y="35" fontSize="10.5" fill="var(--color-text-muted, #94a3b8)">
                  {n.name ?? n.kind ?? "node"}
                </text>
                <rect x="10" y="47" width={nodeW - 20} height="6" rx="3" fill="var(--color-border, #334155)" />
                <rect x="10" y="47" width={((nodeW - 20) * capPct) / 100} height="6" rx="3" fill={barColor} />
              </g>
            );
          })}
        </svg>
      </div>
      {selectedNode && (
        <div
          style={{
            marginTop: "0.65rem",
            paddingTop: "0.65rem",
            borderTop: "1px solid var(--color-border)",
            fontSize: "0.85rem",
            display: "flex",
            gap: "1.25rem",
            flexWrap: "wrap",
          }}
        >
          <span><strong>Node:</strong> {selectedNode.id} ({selectedNode.name ?? "—"})</span>
          <span><strong>Kind:</strong> {selectedNode.kind ?? "—"}</span>
          <span><strong>Nominal:</strong> {fmtPct(selectedNode.nominal_capacity_bp)}</span>
          <span><strong>Threshold:</strong> {fmtPct(selectedNode.operating_threshold_bp)}</span>
          <span><strong>Backup:</strong> {selectedNode.backup_enabled ? "Enabled" : "None"}</span>
        </div>
      )}
    </div>
  );
}

export function InfrastructurePage() {
  const { texts } = useWorkspace();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [report, setReport] = useState<ModelValidationResponse | null>(null);

  const parsed = useMemo(() => safeParse<{ nodes?: ModelNode[]; edges?: ModelEdge[]; name?: string }>(texts.model), [texts.model]);
  const nodes = parsed.ok && Array.isArray(parsed.data.nodes) ? parsed.data.nodes : [];
  const edges = parsed.ok && Array.isArray(parsed.data.edges) ? parsed.data.edges : [];

  const validate = () => {
    if (!parsed.ok) {
      setError(new ApiError(400, "INVALID_JSON", parsed.error, []));
      return;
    }
    setBusy(true);
    setError(null);
    apiPost<ModelValidationResponse>("/api/v1/models/validate", { model: parsed.data })
      .then((res) => setReport(res))
      .catch((err: unknown) => setError(err instanceof ApiError ? err : new ApiError(0, "REQUEST_FAILED", String(err), [])))
      .finally(() => setBusy(false));
  };

  return (
    <div data-testid="page-infrastructure">
      <PageHeader
        eyebrow="INTERLOCK workspace"
        title="Infrastructure Model"
        description="System-of-systems topology, node thresholds, backup posture, and directed dependency rules."
      />

      <Panel
        title="Topology & Validation"
        testId="infrastructure-panel"
        actions={<RunButton onClick={validate} busy={busy} label="Validate model" testId="validate-model-btn" />}
      >
        <ErrorPanel error={error} />

        <Kpis
          items={[
            { label: "Nodes", value: nodes.length, testId: "kpi-node-count" },
            { label: "Edges", value: edges.length, testId: "kpi-edge-count" },
            { label: "Backup Nodes", value: nodes.filter((n) => n.backup_enabled).length, testId: "kpi-backup-count" },
          ]}
        />

        <TopologyDag nodes={nodes} edges={edges} />

        {report && (
          <details style={{ marginTop: "0.75rem" }}>
            <summary style={{ cursor: "pointer", fontSize: "0.84rem", fontWeight: 600 }}>
              Validation Provenance ({report.evaluation_order.join(" → ")})
            </summary>
            <div style={{ marginTop: "0.5rem" }}>
              <ResultLabel label={SYNTHETIC_LABEL} />
              <Identity
                items={[
                  ["Model ID", report.model_id],
                  ["Evaluation Order", report.evaluation_order.join(" → ")],
                ]}
              />
            </div>
          </details>
        )}
      </Panel>

      <Panel title="Infrastructure Nodes" testId="model-nodes-panel">
        <Table
          testId="model-nodes-table"
          head={["ID", "Name", "Kind", "Nominal Capacity", "Operating Threshold", "Backup"]}
          rows={nodes.map((n) => [
            <strong key="id">{n.id}</strong>,
            show(n.name ?? null),
            show(n.kind ?? null),
            fmtPct(n.nominal_capacity_bp),
            fmtPct(n.operating_threshold_bp),
            n.backup_enabled ? "Enabled" : "None",
          ])}
        />
      </Panel>

      <Panel title="Dependency Edges" testId="model-edges-panel">
        <Table
          testId="model-edges-table"
          head={["Source → Target", "Rule Type", "Propagation Delay"]}
          rows={edges.map((e) => [
            <strong key="edge">{e.source_id} → {e.target_id}</strong>,
            show(e.rule_type ?? null),
            `${e.propagation_delay_steps ?? 0} steps`,
          ])}
        />
      </Panel>

      <Panel title="Advanced / Raw Model JSON" testId="model-raw-panel">
        <details>
          <summary style={{ cursor: "pointer", fontWeight: 600 }}>Toggle raw JSON editor</summary>
          <div style={{ marginTop: "0.75rem" }}>
            <JsonEditor inputKey="model" label="Infrastructure Model JSON" rows={16} />
          </div>
        </details>
      </Panel>
    </div>
  );
}

const controlStyle = {
  background: "var(--color-surface-1)",
  color: "var(--color-text)",
  border: "1px solid var(--color-border)",
  borderRadius: "var(--radius-sm, 6px)",
  padding: "0.35rem 0.5rem",
  fontSize: "0.85rem",
};

export function ScenariosPage() {
  const { texts, setText } = useWorkspace();
  const [newTarget, setNewTarget] = useState("PUMP");
  const [newStartStep, setNewStartStep] = useState(1);
  const [newDuration, setNewDuration] = useState(2);
  const [newMode, setNewMode] = useState<"TEMPORARY" | "PERSISTENT">("TEMPORARY");
  const [newRemainingCap, setNewRemainingCap] = useState(2000);

  const parsedScenario = useMemo(
    () => safeParse<{ name?: string; horizon_steps?: number; events?: ScenarioEvent[]; repairs?: ScenarioRepair[] }>(texts.scenario),
    [texts.scenario]
  );

  const events = parsedScenario.ok && Array.isArray(parsedScenario.data.events) ? parsedScenario.data.events : [];
  const repairs = parsedScenario.ok && Array.isArray(parsedScenario.data.repairs) ? parsedScenario.data.repairs : [];

  const updateEvents = (nextEvents: ScenarioEvent[]) => {
    if (!parsedScenario.ok) return;
    setText("scenario", JSON.stringify({ ...parsedScenario.data, events: nextEvents }, null, 2));
  };

  const addEvent = () => {
    const id = `EVT-${String(events.length + 1).padStart(2, "0")}`;
    const nextEvent: ScenarioEvent = {
      id,
      event_type: "CAPACITY_DEGRADATION",
      target_ids: [newTarget.trim() || "SUB"],
      start_step: Number(newStartStep) || 0,
      duration_steps: Number(newDuration) || 1,
      damage_mode: newMode,
      damage_effect: {
        remaining_capacity_bp: Number(newRemainingCap) || 0,
      },
    };
    updateEvents([...events, nextEvent]);
  };

  const removeEvent = (index: number) => {
    updateEvents(events.filter((_, i) => i !== index));
  };

  return (
    <div data-testid="page-scenarios">
      <PageHeader
        eyebrow="INTERLOCK workspace"
        title="Scenario Studio"
        description="Configure exogenous shock events, target components, damage modes, and recovery schedules."
      />

      <Panel title="Scenario Overview" testId="scenario-overview-panel">
        <Kpis
          items={[
            { label: "Horizon Steps", value: parsedScenario.ok ? (parsedScenario.data.horizon_steps ?? "—") : "—", testId: "kpi-horizon" },
            { label: "Shock Events", value: events.length, testId: "kpi-events" },
            { label: "Scheduled Repairs", value: repairs.length, testId: "kpi-repairs" },
          ]}
        />
      </Panel>

      <Panel title="Shock Events" testId="scenario-events-panel">
        <div style={{ display: "grid", gap: "0.75rem", gridTemplateColumns: "repeat(auto-fit, minmax(250px, 1fr))", marginBottom: "1rem" }}>
          {events.map((ev, idx) => {
            const targets = Array.isArray(ev.target_ids) ? ev.target_ids.join(", ") : "—";
            const remCap = ev.damage_effect?.remaining_capacity_bp;
            return (
              <div
                key={ev.id ?? idx}
                style={{
                  border: "1px solid var(--color-border)",
                  borderRadius: "var(--radius-md, 8px)",
                  padding: "0.85rem",
                  background: "var(--color-surface-2)",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong>{ev.id ?? `Event #${idx + 1}`}</strong>
                  <button type="button" className="button" style={{ padding: "0.2rem 0.5rem", fontSize: "0.75rem" }} onClick={() => removeEvent(idx)}>
                    Remove
                  </button>
                </div>
                <p style={{ margin: "0.45rem 0 0", fontSize: "0.85rem" }}>
                  Targets: <strong>{targets}</strong> · Starts at <strong>t={ev.start_step ?? 0}</strong> ({ev.duration_steps ?? 1} steps)
                </p>
                <p className="muted" style={{ margin: "0.25rem 0 0", fontSize: "0.82rem" }}>
                  {ev.damage_mode ?? "TEMPORARY"}
                  {remCap !== undefined ? ` · Remaining capacity: ${fmtPct(remCap)}` : ""}
                </p>
              </div>
            );
          })}
        </div>

        {parsedScenario.ok && (
          <div
            style={{
              display: "flex",
              gap: "0.6rem",
              flexWrap: "wrap",
              alignItems: "center",
              padding: "0.75rem",
              border: "1px dashed var(--color-border)",
              borderRadius: "var(--radius-md, 8px)",
              background: "var(--color-surface-2)",
            }}
          >
            <input value={newTarget} onChange={(e) => setNewTarget(e.target.value)} placeholder="Target Node" style={{ ...controlStyle, width: "110px" }} />
            <label style={{ fontSize: "0.82rem" }}>
              Start:{" "}
              <input type="number" min={0} value={newStartStep} onChange={(e) => setNewStartStep(Number(e.target.value))} style={{ ...controlStyle, width: "64px" }} />
            </label>
            <label style={{ fontSize: "0.82rem" }}>
              Duration:{" "}
              <input type="number" min={1} value={newDuration} onChange={(e) => setNewDuration(Number(e.target.value))} style={{ ...controlStyle, width: "64px" }} />
            </label>
            <select value={newMode} onChange={(e) => setNewMode(e.target.value as "TEMPORARY" | "PERSISTENT")} style={controlStyle}>
              <option value="TEMPORARY">TEMPORARY</option>
              <option value="PERSISTENT">PERSISTENT</option>
            </select>
            <label style={{ fontSize: "0.82rem" }}>
              Remaining bp:{" "}
              <input type="number" min={0} max={10000} step={500} value={newRemainingCap} onChange={(e) => setNewRemainingCap(Number(e.target.value))} style={{ ...controlStyle, width: "90px" }} />
            </label>
            <button type="button" className="button" onClick={addEvent}>+ Add Shock Event</button>
          </div>
        )}
      </Panel>

      {repairs.length > 0 && (
        <Panel title="Scheduled Repairs" testId="scenario-repairs-panel">
          <Table
            testId="scenario-repairs-table"
            head={["ID", "Target", "Start Step", "Duration", "Restored Capacity", "Cost"]}
            rows={repairs.map((r, i) => [
              <strong key="id">{r.id ?? `REP-${i + 1}`}</strong>,
              String(r.target_id ?? "—"),
              show(r.start_step ?? null),
              r.duration_steps !== undefined ? `${r.duration_steps} steps` : "—",
              fmtPct(r.restoration_capacity_bp),
              r.cost !== undefined ? String(r.cost) : "—",
            ])}
          />
        </Panel>
      )}

      <Panel title="Advanced / Raw Scenario & Evidence JSON" testId="scenario-raw-panel">
        <details>
          <summary style={{ cursor: "pointer", fontWeight: 600 }}>Toggle raw JSON editors</summary>
          <div style={{ display: "grid", gap: "1rem", marginTop: "0.75rem" }}>
            <JsonEditor inputKey="scenario" label="Scenario JSON" rows={14} />
            <JsonEditor inputKey="evidence" label="Evidence Register JSON" rows={12} />
          </div>
        </details>
      </Panel>
    </div>
  );
}
