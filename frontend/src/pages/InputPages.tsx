import { useMemo, useState } from "react";
import { ErrorPanel, Identity, JsonEditor, Kpis, ResultLabel, RunButton, Table, show } from "../components/ui/Engine";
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
  delay?: number;
}

interface ScenarioEvent {
  id?: string;
  target_id?: string;
  node_id?: string;
  step?: number;
  damage_mode?: string;
  magnitude_bp?: number;
  [key: string]: unknown;
}

function safeParse<T>(raw: string): { ok: true; data: T } | { ok: false; error: string } {
  try {
    return { ok: true, data: JSON.parse(raw) as T };
  } catch (err) {
    return { ok: false, error: err instanceof Error ? err.message : "Invalid JSON" };
  }
}

function TopologyDag({ nodes, edges }: { nodes: ModelNode[]; edges: ModelEdge[] }) {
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

    const colW = 190;
    const rowH = 96;
    const positions = new Map<string, { x: number; y: number }>();
    let maxCol = 0;
    let maxRow = 1;

    columns.forEach((colNodes, col) => {
      maxCol = Math.max(maxCol, col);
      maxRow = Math.max(maxRow, colNodes.length);
      colNodes.forEach((n, rowIdx) => {
        positions.set(n.id, {
          x: 24 + col * colW,
          y: 24 + rowIdx * rowH,
        });
      });
    });

    return {
      positions,
      width: Math.max(640, (maxCol + 1) * colW + 40),
      height: Math.max(150, maxRow * rowH + 36),
    };
  }, [nodes, edges]);

  if (nodes.length === 0) return null;

  const nodeW = 144;
  const nodeH = 62;
  const selectedNode = nodes.find((n) => n.id === selectedId) ?? null;

  return (
    <div style={{ margin: "1rem 0", border: "1px solid var(--border, #2c3135)", borderRadius: "8px", padding: "0.75rem", background: "var(--surface-2, #14171a)" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.5rem" }}>
        <strong>Infrastructure Dependency Graph (Click a node to inspect)</strong>
        <span style={{ fontSize: "0.82rem", opacity: 0.75 }}>{nodes.length} nodes · {edges.length} edges</span>
      </div>
      <div style={{ overflowX: "auto" }}>
        <svg width={layout.width} height={layout.height} style={{ display: "block" }}>
          <defs>
            <marker id="dag-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
              <path d="M0,0 L0,6 L7,3 z" fill="#00a67d" />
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
            return (
              <g key={`${e.source_id}-${e.target_id}-${i}`}>
                <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#00a67d" strokeWidth="1.75" markerEnd="url(#dag-arrow)" />
                <text x={midX} y={midY} textAnchor="middle" fontSize="10" fill="#9aa4ad">
                  {e.rule_type ?? "dep"}{e.delay ? ` (+${e.delay}s)` : ""}
                </text>
              </g>
            );
          })}
          {nodes.map((n) => {
            const pos = layout.positions.get(n.id);
            if (!pos) return null;
            const isSelected = n.id === selectedId;
            const capPct = Math.min(100, Math.round(((n.nominal_capacity_bp ?? 10000) / 10000) * 100));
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
                  fill={isSelected ? "#1d2b28" : "#1c2024"}
                  stroke={isSelected ? "#00a67d" : "#3a4046"}
                  strokeWidth={isSelected ? "2" : "1"}
                />
                <text x="10" y="19" fontSize="12" fontWeight="700" fill="#f0f4f8">
                  {n.id}
                </text>
                <text x="10" y="34" fontSize="10.5" fill="#9aa4ad">
                  {n.name ?? n.kind ?? "node"}
                </text>
                <rect x="10" y="44" width={nodeW - 20} height="6" rx="3" fill="#2c3135" />
                <rect x="10" y="44" width={((nodeW - 20) * capPct) / 100} height="6" rx="3" fill="#00a67d" />
              </g>
            );
          })}
        </svg>
      </div>
      {selectedNode && (
        <div style={{ marginTop: "0.5rem", paddingTop: "0.5rem", borderTop: "1px solid #2c3135", fontSize: "0.85rem", display: "flex", gap: "1.25rem", flexWrap: "wrap" }}>
          <span><strong>ID:</strong> {selectedNode.id}</span>
          <span><strong>Name:</strong> {selectedNode.name ?? "—"}</span>
          <span><strong>Kind:</strong> {selectedNode.kind ?? "—"}</span>
          <span><strong>Nominal Capacity:</strong> {selectedNode.nominal_capacity_bp ?? "—"} bp</span>
          <span><strong>Threshold:</strong> {selectedNode.operating_threshold_bp ?? "—"} bp</span>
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
      setError(new ApiError(400, "INVALID_JSON", parsed.error));
      return;
    }
    setBusy(true);
    setError(null);
    apiPost<ModelValidationResponse>("/api/v1/models/validate", { model: parsed.data })
      .then((res) => setReport(res))
      .catch((err: unknown) => setError(err instanceof ApiError ? err : new ApiError(0, "REQUEST_FAILED", String(err))))
      .finally(() => setBusy(false));
  };

  return (
    <section className="page">
      <header className="page__header">
        <div>
          <h1>Infrastructure Model</h1>
          <p>System-of-systems topology, node thresholds, backup posture, and directed dependency rules.</p>
        </div>
        <RunButton onClick={validate} busy={busy} label="Validate model" testId="validate-model-btn" />
      </header>

      <ErrorPanel error={error} />

      {report && (
        <div className="panel" style={{ marginBottom: "1rem" }}>
          <ResultLabel label={report.label} />
          <Identity items={[["Model Hash", report.model_hash], ["Status", report.valid ? "Valid" : "Invalid"]]} />
        </div>
      )}

      <Kpis
        items={[
          { label: "Nodes", value: nodes.length, testId: "kpi-node-count" },
          { label: "Edges", value: edges.length, testId: "kpi-edge-count" },
          { label: "Backup Nodes", value: nodes.filter((n) => n.backup_enabled).length, testId: "kpi-backup-count" },
        ]}
      />

      <TopologyDag nodes={nodes} edges={edges} />

      <h3>Infrastructure Nodes</h3>
      <Table
        testId="model-nodes-table"
        head={["ID", "Name", "Kind", "Nominal (bp)", "Threshold (bp)", "Backup"]}
        rows={nodes.map((n) => [
          <strong key="id">{n.id}</strong>,
          show(n.name ?? null),
          show(n.kind ?? null),
          show(n.nominal_capacity_bp ?? null),
          show(n.operating_threshold_bp ?? null),
          show(Boolean(n.backup_enabled)),
        ])}
      />

      <h3 style={{ marginTop: "1.25rem" }}>Dependency Edges</h3>
      <Table
        testId="model-edges-table"
        head={["Source → Target", "Rule Type", "Propagation Delay"]}
        rows={edges.map((e) => [
          <code key="edge">{e.source_id} → {e.target_id}</code>,
          show(e.rule_type ?? null),
          e.delay !== undefined ? `${e.delay} steps` : "0 steps",
        ])}
      />

      <details style={{ marginTop: "1.5rem" }}>
        <summary style={{ cursor: "pointer", fontWeight: 600 }}>Advanced / Raw Model JSON</summary>
        <div style={{ marginTop: "0.75rem" }}>
          <JsonEditor inputKey="model" label="Infrastructure Model JSON" rows={16} />
        </div>
      </details>
    </section>
  );
}

export function ScenariosPage() {
  const { texts, setText } = useWorkspace();
  const [newTarget, setNewTarget] = useState("PUMP");
  const [newStep, setNewStep] = useState(1);
  const [newMode, setNewMode] = useState("degrade");
  const [newMag, setNewMag] = useState(5000);

  const parsedScenario = useMemo(
    () => safeParse<{ name?: string; horizon_steps?: number; events?: ScenarioEvent[]; repairs?: Record<string, unknown>[] }>(texts.scenario),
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
    updateEvents([
      ...events,
      { id, target_id: newTarget.trim() || "SUB", step: Number(newStep) || 0, damage_mode: newMode, magnitude_bp: Number(newMag) || 0 },
    ]);
  };

  const removeEvent = (index: number) => {
    updateEvents(events.filter((_, i) => i !== index));
  };

  return (
    <section className="page">
      <header className="page__header">
        <div>
          <h1>Scenario Studio</h1>
          <p>Configure exogenous shock events, target components, damage modes, and recovery schedules.</p>
        </div>
      </header>

      <Kpis
        items={[
          { label: "Horizon Steps", value: parsedScenario.ok ? (parsedScenario.data.horizon_steps ?? "—") : "—", testId: "kpi-horizon" },
          { label: "Shock Events", value: events.length, testId: "kpi-events" },
          { label: "Scheduled Repairs", value: repairs.length, testId: "kpi-repairs" },
        ]}
      />

      <h3 style={{ marginTop: "1rem" }}>Shock Events</h3>
      <div style={{ display: "grid", gap: "0.75rem", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", margin: "0.75rem 0" }}>
        {events.map((ev, idx) => {
          const target = ev.target_id ?? ev.node_id ?? "UNKNOWN";
          return (
            <div key={ev.id ?? idx} style={{ border: "1px solid #2c3135", borderRadius: "8px", padding: "0.75rem", background: "#14171a" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong>{ev.id ?? `Event #${idx + 1}`}</strong>
                <button type="button" className="button" style={{ padding: "0.2rem 0.5rem", fontSize: "0.75rem" }} onClick={() => removeEvent(idx)}>
                  Remove
                </button>
              </div>
              <p style={{ margin: "0.4rem 0 0", fontSize: "0.85rem", opacity: 0.85 }}>
                Target: <code>{String(target)}</code> · Step: <strong>{ev.step ?? 0}</strong>
              </p>
              <p style={{ margin: "0.25rem 0 0", fontSize: "0.85rem", opacity: 0.85 }}>
                Mode: <code>{String(ev.damage_mode ?? "shock")}</code>
                {ev.magnitude_bp !== undefined ? ` (${ev.magnitude_bp} bp)` : ""}
              </p>
            </div>
          );
        })}
      </div>

      {parsedScenario.ok && (
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center", padding: "0.75rem", border: "1px dashed #3a4046", borderRadius: "8px", marginBottom: "1rem" }}>
          <input value={newTarget} onChange={(e) => setNewTarget(e.target.value)} placeholder="Target Node ID" style={{ width: "120px" }} />
          <input type="number" min={0} value={newStep} onChange={(e) => setNewStep(Number(e.target.value))} placeholder="Step" style={{ width: "80px" }} />
          <select value={newMode} onChange={(e) => setNewMode(e.target.value)}>
            <option value="fail">fail</option>
            <option value="degrade">degrade</option>
            <option value="offline">offline</option>
          </select>
          <input type="number" min={0} max={10000} step={500} value={newMag} onChange={(e) => setNewMag(Number(e.target.value))} placeholder="Magnitude (bp)" style={{ width: "120px" }} />
          <button type="button" className="button" onClick={addEvent}>+ Add Shock Event</button>
        </div>
      )}

      {repairs.length > 0 && (
        <>
          <h3>Scheduled Repairs</h3>
          <Table
            testId="scenario-repairs-table"
            head={["Target", "Step", "Details"]}
            rows={repairs.map((r) => [
              <code key="t">{String(r.target_id ?? r.node_id ?? "—")}</code>,
              show((r.step as number) ?? null),
              JSON.stringify(r),
            ])}
          />
        </>
      )}

      <details style={{ marginTop: "1.5rem" }}>
        <summary style={{ cursor: "pointer", fontWeight: 600 }}>Advanced / Raw Scenario & Evidence JSON</summary>
        <div style={{ display: "grid", gap: "1rem", marginTop: "0.75rem" }}>
          <JsonEditor inputKey="scenario" label="Scenario JSON" rows={14} />
          <JsonEditor inputKey="evidence" label="Evidence Register JSON" rows={12} />
        </div>
      </details>
    </section>
  );
}
