import { useEffect, useMemo, useState } from "react";
import {
  EDGES,
  EVENT,
  FIXTURE_LABEL,
  FIXTURE_SOURCE,
  NODES,
  RECORDS,
  STEPS,
  formatBp,
  percent,
  type Severity,
} from "../../data/floodFixture";
import type { CausalRecord as ApiRecord, SimulationResponse } from "../../lib/types";
import { Icon } from "../icons/Icon";

// Dashboard building blocks (display only). Every block renders a FixtureView: built from the
// live SimulationResponse plus the submitted model/scenario when a run exists, and from the
// transcribed golden fixture (data/floodFixture.ts) only while no run is available.

export interface LiveProps {
  /** Latest engine response (results.simulation). Absent while loading: the fixture is shown. */
  sim?: SimulationResponse;
  /** Parsed model JSON that produced `sim` (node names, thresholds, edges). */
  model?: unknown;
  /** Parsed scenario JSON that produced `sim` (events). */
  scenario?: unknown;
}

export interface ViewNode {
  id: string;
  name: string;
  kind: string;
  failureThreshold: number;
  operatingThreshold: number;
  serviceWeight: number;
  backup: { enabled: boolean; capacity: number; endurance: number; threshold: number };
  evidence: string;
}

export interface ViewEdge {
  id: string;
  source: string;
  target: string;
}

export interface ViewNodeStep {
  capacity: number;
  state: string;
  dependency: number;
  backupState: string;
  backupEndurance: number | null;
  backupRule: string | null;
}

export interface ViewStep {
  t: number;
  nodes: Record<string, ViewNodeStep>;
  /** L(t); null at t = 0 (not counted, §13.3). */
  loss: number | null;
  cumulative: number | null;
  failedServices: number;
  note: string;
  marker: string;
}

export interface ViewRecord {
  id: string;
  step: number;
  nodeId: string;
  type: string;
  ruleType: string | null;
  change: string;
  parents: string[];
  edges: string[];
  triggeringEvents: string[];
  code: string;
}

export interface ViewEvent {
  id: string;
  startStep: number;
  durationSteps: number;
  targets: string[];
}

export interface FixtureView {
  live: boolean;
  label: string;
  source: string;
  nodes: ViewNode[];
  edges: ViewEdge[];
  steps: ViewStep[];
  /** Causal records, parents always before children. */
  records: ViewRecord[];
  events: ViewEvent[];
  serviceCount: number;
}

// ---------------------------------------------------------------- View construction

const FIXTURE_MARKERS = ["Initial state", "FLOOD-01 · backup on", "Last backup step", "Backup exhausted · cascade", "Horizon T = 4"];

const FIXTURE_VIEW: FixtureView = {
  live: false,
  label: FIXTURE_LABEL,
  source: FIXTURE_SOURCE,
  nodes: NODES.map((n) => ({ ...n })),
  edges: EDGES.map((e) => ({ id: e.id, source: e.source, target: e.target })),
  steps: STEPS.map((s) => ({
    t: s.t,
    nodes: Object.fromEntries(
      NODES.map((n) => [
        n.id,
        {
          ...s.nodes[n.id],
          backupState: n.id === "PUMP" ? s.pumpBackup.state : "DISABLED",
          backupEndurance: n.id === "PUMP" ? s.pumpBackup.endurance : null,
          backupRule: n.id === "PUMP" ? s.pumpBackup.rule : null,
        },
      ]),
    ),
    loss: s.loss,
    cumulative: s.cumulative,
    failedServices: s.failedServices,
    note: s.note,
    marker: FIXTURE_MARKERS[s.t] ?? `t${s.t}`,
  })),
  records: RECORDS.map((r) => ({ ...r })),
  events: [{ id: EVENT.id, startStep: EVENT.startStep, durationSteps: EVENT.durationSteps, targets: [...EVENT.targets] }],
  serviceCount: NODES.filter((n) => n.serviceWeight > 0).length,
};

const list = (v: unknown): Record<string, unknown>[] => (Array.isArray(v) ? (v as Record<string, unknown>[]) : []);
const num = (v: unknown, fallback: number): number => (typeof v === "number" ? v : fallback);
const str = (v: unknown, fallback: string): string => (typeof v === "string" ? v : fallback);

/** "capacity 10000→0 · state OPERATIONAL→FAILED", read from the record's previous_* / new_* pairs. */
function describeChange(r: ApiRecord): string {
  const parts: string[] = [];
  for (const key of Object.keys(r)) {
    if (!key.startsWith("previous_")) continue;
    const suffix = key.slice("previous_".length);
    const next = r[`new_${suffix}`];
    if (next === undefined) continue;
    parts.push(`${suffix.replace(/_bp$/, "").replace(/_/g, " ")} ${String(r[key])}→${String(next)}`);
  }
  return parts.join(" · ") || r.explanation_code;
}

/** Orders records so each one follows all of its parents (the API orders by node id within a step). */
function parentsFirst(records: ViewRecord[]): ViewRecord[] {
  const byId = new Map(records.map((r) => [r.id, r]));
  const done = new Set<string>();
  const out: ViewRecord[] = [];
  const visit = (r: ViewRecord) => {
    if (done.has(r.id)) return;
    done.add(r.id);
    r.parents.forEach((p) => {
      const parent = byId.get(p);
      if (parent) visit(parent);
    });
    out.push(r);
  };
  records.forEach(visit);
  return out;
}

export function buildView({ sim, model, scenario }: LiveProps): FixtureView {
  if (!sim) return FIXTURE_VIEW;

  const m = (model ?? {}) as { nodes?: unknown; edges?: unknown };
  const sc = (scenario ?? {}) as { events?: unknown };
  const modelNodes = new Map(list(m.nodes).map((n) => [str(n.id, ""), n]));
  const ids = sim.result.order.length > 0 ? sim.result.order : (sim.result.steps[0]?.nodes.map((n) => n.node_id) ?? []);

  const nodes: ViewNode[] = ids.map((id) => {
    const raw = modelNodes.get(id);
    // Node metadata fallback: the fixture's entry for this id, when the model JSON is unavailable.
    const fx = NODES.find((n) => n.id === id);
    if (!raw) {
      return fx
        ? { ...fx }
        : { id, name: id, kind: "NODE", failureThreshold: 0, operatingThreshold: 10000, serviceWeight: 0, backup: { enabled: false, capacity: 0, endurance: 0, threshold: 0 }, evidence: "—" };
    }
    return {
      id,
      name: str(raw.name, id),
      kind: str(raw.kind, "NODE"),
      failureThreshold: num(raw.failure_threshold_bp, 0),
      operatingThreshold: num(raw.operating_threshold_bp, 10000),
      serviceWeight: num(raw.service_weight, 0),
      backup: {
        enabled: raw.backup_enabled === true,
        capacity: num(raw.backup_capacity_bp, 0),
        endurance: num(raw.backup_endurance_steps, 0),
        threshold: num(raw.backup_activation_threshold_bp, 0),
      },
      evidence: str(raw.evidence_status, "—"),
    };
  });

  const known = new Set(ids);
  const rawEdges = list(m.edges);
  const edges: ViewEdge[] = (
    rawEdges.length > 0
      ? rawEdges.map((e) => ({ id: str(e.id, ""), source: str(e.source_id, ""), target: str(e.target_id, "") }))
      : EDGES.map((e) => ({ id: e.id, source: e.source as string, target: e.target as string }))
  ).filter((e) => known.has(e.source) && known.has(e.target));

  const events: ViewEvent[] = list(sc.events).map((e) => ({
    id: str(e.id, "event"),
    startStep: num(e.start_step, 0),
    durationSteps: num(e.duration_steps, 1),
    targets: Array.isArray(e.target_ids) ? (e.target_ids as string[]) : [],
  }));

  const metricsByStep = new Map(sim.metrics.steps.map((s) => [s.step, s]));
  const lastStep = sim.result.steps.length - 1;
  const steps: ViewStep[] = sim.result.steps.map((s) => {
    const met = metricsByStep.get(s.step);
    const starting = events.filter((e) => e.startStep === s.step).map((e) => e.id);
    const failed = met?.failed_service_ids ?? [];
    const marker =
      s.step === 0
        ? "Initial state"
        : starting.length > 0
          ? starting.join(", ")
          : failed.length > 0
            ? `${failed.length} service${failed.length === 1 ? "" : "s"} failed`
            : s.step === lastStep
              ? `Horizon T = ${sim.result.horizon_steps}`
              : `${s.records.length} record${s.records.length === 1 ? "" : "s"}`;
    const note =
      s.step === 0
        ? "Declared initial state."
        : [
            starting.length > 0 ? `Event ${starting.join(", ")} starts.` : null,
            `${s.records.length} causal record${s.records.length === 1 ? "" : "s"} at this step.`,
            failed.length > 0 ? `Failed services: ${failed.join(", ")}.` : "No failed services.",
          ]
            .filter(Boolean)
            .join(" ");
    return {
      t: s.step,
      nodes: Object.fromEntries(
        s.nodes.map((n) => [
          n.node_id,
          {
            capacity: n.capacity_bp,
            state: n.operating_state,
            dependency: n.dependency_bp,
            backupState: n.backup_state,
            backupEndurance: n.backup_remaining_endurance_steps,
            backupRule: s.records.find((r) => r.node_id === n.node_id && r.transition_type.startsWith("BACKUP"))?.explanation_code ?? null,
          },
        ]),
      ),
      loss: met ? met.service_loss : null,
      cumulative: met ? met.cumulative_service_loss : null,
      failedServices: met ? met.failed_service_count : 0,
      note,
      marker,
    };
  });

  const records = parentsFirst(
    sim.result.steps.flatMap((s) =>
      s.records.map((r) => ({
        id: r.record_id,
        step: r.step,
        nodeId: r.node_id,
        type: r.transition_type,
        ruleType: typeof r.rule_type === "string" ? r.rule_type : null,
        change: describeChange(r),
        parents: r.parent_record_ids,
        edges: r.dependency_edge_ids,
        triggeringEvents: r.triggering_event_ids,
        code: r.explanation_code,
      })),
    ),
  );

  return {
    live: true,
    label: sim.label,
    source: `engine run ${sim.run_id.slice(0, 16)}…`,
    nodes,
    edges,
    steps,
    records,
    events,
    serviceCount: sim.metrics.service_node_ids.length,
  };
}

export function useView({ sim, model, scenario }: LiveProps): FixtureView {
  return useMemo(() => buildView({ sim, model, scenario }), [sim, model, scenario]);
}

// ---------------------------------------------------------------- Presentation helpers

export const clampStep = (view: FixtureView, step: number): number => Math.max(0, Math.min(step, view.steps.length - 1));

const EMPTY_NODE_STEP: ViewNodeStep = { capacity: 0, state: "UNKNOWN", dependency: 0, backupState: "DISABLED", backupEndurance: null, backupRule: null };

export const nodeStepAt = (view: FixtureView, id: string, step: number): ViewNodeStep =>
  view.steps[clampStep(view, step)]?.nodes[id] ?? EMPTY_NODE_STEP;

/** Colour severity: FAILED → critical; DEGRADED or running on backup → warning; else healthy. */
export function severityOf(s: ViewNodeStep): Severity {
  if (s.state === "FAILED") return "critical";
  if (s.state === "DEGRADED" || s.backupState === "ACTIVE") return "warning";
  return "healthy";
}

export const recordsUpTo = (view: FixtureView, t: number): ViewRecord[] => view.records.filter((r) => r.step <= t);

/** All ancestors of a record, computed by following parent_record_ids through the given records. */
export function ancestorsOf(records: ViewRecord[], id: string): Set<string> {
  const byId = new Map(records.map((r) => [r.id, r]));
  const out = new Set<string>();
  const visit = (rid: string) => {
    byId.get(rid)?.parents.forEach((p) => {
      if (!out.has(p)) {
        out.add(p);
        visit(p);
      }
    });
  };
  visit(id);
  return out;
}

export function FixtureNotice({ sim }: Pick<LiveProps, "sim">) {
  const view = useView({ sim });
  return (
    <div className="fixture-notice" data-testid="fixture-notice" role="note" data-live={view.live}>
      <span className="fixture-notice__dot" aria-hidden="true" />
      <span className="fixture-notice__label">{view.label}</span>
      <span className="fixture-notice__source">{view.source}</span>
    </div>
  );
}

const STATE_SEVERITY: Record<string, Severity> = { OPERATIONAL: "healthy", DEGRADED: "warning", FAILED: "critical" };

export function StateBadge({ state, severity, testId }: { state: string; severity?: Severity; testId?: string }) {
  const sev = severity ?? STATE_SEVERITY[state] ?? "neutral";
  return (
    <span className="state-badge" data-severity={sev} data-testid={testId}>
      <span className="state-badge__dot" aria-hidden="true" />
      {state}
    </span>
  );
}

// ---------------------------------------------------------------- Step scrubber

export function StepScrubber({ step, onChange, ...live }: { step: number; onChange: (t: number) => void } & LiveProps) {
  const view = useView(live);
  const [playing, setPlaying] = useState(false);
  const count = view.steps.length;

  useEffect(() => {
    if (!playing || count === 0) return;
    const id = window.setInterval(() => onChange((step + 1) % count), 1400);
    return () => window.clearInterval(id);
  }, [playing, step, onChange, count]);

  return (
    <div className="scrubber" data-testid="step-scrubber">
      <button
        type="button"
        className="icon-button scrubber__play"
        onClick={() => setPlaying((p) => !p)}
        aria-label={playing ? "Pause playback" : "Play steps"}
        aria-pressed={playing}
        data-testid="step-play-btn"
      >
        <Icon name={playing ? "pause" : "play"} size={16} />
      </button>
      <ol className="scrubber__track" style={{ ["--progress" as string]: `${count > 1 ? (step / (count - 1)) * 100 : 0}%` }}>
        {view.steps.map((s) => {
          const onBackup = Object.values(s.nodes).some((n) => n.backupState === "ACTIVE");
          return (
            <li key={s.t} className="scrubber__item">
              <button
                type="button"
                className="scrubber__step"
                aria-current={s.t === step ? "step" : undefined}
                data-passed={s.t <= step}
                data-severity={s.failedServices > 0 ? "critical" : onBackup ? "warning" : "healthy"}
                onClick={() => onChange(s.t)}
                data-testid={`step-scrubber-${s.t}`}
              >
                <span className="scrubber__dot" aria-hidden="true" />
                <span className="scrubber__t">t{s.t}</span>
                <span className="scrubber__marker">{s.marker}</span>
              </button>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

// ---------------------------------------------------------------- Node inspector

export function NodeInspector({ nodeId, step, ...live }: { nodeId: string; step: number } & LiveProps) {
  const view = useView(live);
  const n = view.nodes.find((x) => x.id === nodeId);
  if (!n) {
    return (
      <p className="empty-line" data-testid="inspector-no-node">
        Select a node in the graph.
      </p>
    );
  }
  const s = nodeStepAt(view, nodeId, step);
  const sev = severityOf(s);
  const own = view.records.filter((r) => r.nodeId === nodeId && r.step <= step);

  return (
    <div className="inspector" data-testid="node-inspector" key={`${nodeId}-${step}`}>
      <div className="inspector__head">
        <div>
          <span className="overline">{n.kind}</span>
          <h3 className="inspector__title" data-testid="inspector-node-name">
            {n.name} <span className="mono-muted">{n.id}</span>
          </h3>
        </div>
        <StateBadge state={s.state} severity={sev} testId="inspector-state-badge" />
      </div>

      <div className="capacity">
        <div className="capacity__row">
          <span className="metric__label">Effective capacity · t{step}</span>
          <span className="capacity__value" data-testid="inspector-capacity">
            {formatBp(s.capacity)} <small>bp</small>
          </span>
        </div>
        <div className="capacity__bar" data-severity={sev}>
          <span style={{ width: percent(Math.min(10000, s.capacity)) }} />
          <i style={{ left: percent(n.failureThreshold) }} title="Failure threshold" />
          <i style={{ left: percent(n.operatingThreshold) }} title="Operating threshold" />
        </div>
        <div className="capacity__scale">
          <span>0</span>
          <span>F {formatBp(n.failureThreshold)}</span>
          <span>O {formatBp(n.operatingThreshold)}</span>
          <span>10,000</span>
        </div>
      </div>

      <dl className="kv">
        <div>
          <dt>Dependency D</dt>
          <dd>
            {formatBp(s.dependency)} bp{n.kind === "SOURCE" ? " (no inbound edges)" : ""}
          </dd>
        </div>
        <div>
          <dt>Service weight</dt>
          <dd>{n.serviceWeight}</dd>
        </div>
        <div>
          <dt>Backup</dt>
          <dd>{n.backup.enabled ? `${s.backupState} · ${s.backupEndurance ?? 0}/${n.backup.endurance} steps` : "DISABLED"}</dd>
        </div>
        <div>
          <dt>Evidence</dt>
          <dd>{n.evidence}</dd>
        </div>
      </dl>

      <div>
        <span className="overline">Causal records · up to t{step}</span>
        {own.length === 0 ? (
          <p className="empty-line" data-testid="inspector-no-records">
            No transitions recorded for this node yet.
          </p>
        ) : (
          <ul className="mini-records" data-testid="inspector-records">
            {own.map((r) => (
              <li key={r.id}>
                <code>{r.id}</code>
                <span>{r.type}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- Causal chain

interface CausalChainProps {
  records: ViewRecord[];
  activeId?: string | null;
  highlight?: Set<string>;
  onSelect?: (r: ViewRecord) => void;
  testId?: string;
}

const TYPE_SEVERITY = (type: string): Severity | "info" => {
  if (type === "EVENT_DAMAGE" || type === "BACKUP_EXHAUSTED") return "critical";
  if (type.startsWith("BACKUP")) return "warning";
  if (type === "CAPACITY_STATE_CHANGE") return "critical";
  return "info";
};

export function CausalChain({ records, activeId, highlight, onSelect, testId = "causal-chain" }: CausalChainProps) {
  if (records.length === 0) {
    return (
      <p className="empty-line" data-testid={`${testId}-empty`}>
        No causal records at this step.
      </p>
    );
  }
  return (
    <ol className="chain" data-testid={testId}>
      {records.map((r) => (
        <li
          key={r.id}
          className="chain__item"
          data-severity={TYPE_SEVERITY(r.type)}
          data-active={activeId === r.id}
          data-highlight={highlight?.has(r.id) ?? false}
        >
          <button type="button" className="chain__button" onClick={() => onSelect?.(r)} disabled={!onSelect} data-testid={`causal-record-${r.id}`}>
            <span className="chain__rail" aria-hidden="true" />
            <span className="chain__main">
              <span className="chain__top">
                <code className="chain__id">{r.id}</code>
                <span className="chain__type">{r.type}</span>
              </span>
              <span className="chain__change">{r.change}</span>
              <span className="chain__meta">
                {r.triggeringEvents.length > 0 && <span>event {r.triggeringEvents.join(", ")}</span>}
                {r.parents.length > 0 && <span>← {r.parents.join(", ")}</span>}
                {r.edges.length > 0 && <span>via {r.edges.join(", ")}</span>}
              </span>
            </span>
          </button>
        </li>
      ))}
    </ol>
  );
}

// ---------------------------------------------------------------- Service loss chart

export function ServiceLossChart({ step, ...live }: { step: number } & LiveProps) {
  const view = useView(live);
  const W = 520;
  const H = 210;
  const pad = { l: 56, r: 16, t: 16, b: 30 };
  const steps = view.steps.slice(1);
  const max = Math.max(1, ...steps.map((s) => Math.max(s.cumulative ?? 0, s.loss ?? 0)));
  const span = Math.max(1, steps.length - 1);
  const x = (t: number) => pad.l + ((t - 1) / span) * (W - pad.l - pad.r - 40) + 20;
  const y = (v: number) => H - pad.b - (v / max) * (H - pad.t - pad.b);
  const line = steps.map((s, i) => `${i === 0 ? "M" : "L"} ${x(s.t)} ${y(s.cumulative ?? 0)}`).join(" ");
  const barW = Math.max(6, Math.min(28, ((W - pad.l - pad.r - 40) / span) * 0.6));

  if (steps.length === 0) {
    return (
      <p className="empty-line" data-testid="service-loss-chart-empty">
        No counted steps in this run.
      </p>
    );
  }

  return (
    <div className="chart" data-testid="service-loss-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Service loss per step and cumulative loss, weight·bp">
        {[0, max / 2, max].map((v) => (
          <g key={v}>
            <line x1={pad.l} x2={W - pad.r} y1={y(v)} y2={y(v)} className="chart__grid" />
            <text x={pad.l - 8} y={y(v) + 4} className="chart__tick" textAnchor="end">
              {formatBp(Math.round(v))}
            </text>
          </g>
        ))}
        {steps.map((s) => (
          <g key={s.t} data-current={s.t === step} data-future={s.t > step}>
            <rect
              x={x(s.t) - barW / 2}
              y={y(s.loss ?? 0)}
              width={barW}
              height={Math.max(1, y(0) - y(s.loss ?? 0))}
              rx={3}
              className="chart__bar"
              data-severity={(s.loss ?? 0) > 0 ? "critical" : "healthy"}
            />
            <text x={x(s.t)} y={H - 10} className="chart__tick" textAnchor="middle">
              t{s.t}
            </text>
          </g>
        ))}
        <path d={line} className="chart__line" />
        {steps.map((s) => (
          <circle key={s.t} cx={x(s.t)} cy={y(s.cumulative ?? 0)} r={s.t === step ? 5 : 3} className="chart__point" data-current={s.t === step} />
        ))}
      </svg>
      <div className="chart__legend">
        <span>
          <i className="legend-swatch legend-swatch--bar" /> L(t) per step
        </span>
        <span>
          <i className="legend-swatch legend-swatch--line" /> L_total cumulative
        </span>
        <span className="mono-muted">weight·bp</span>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- Backup endurance

/** Backup timeline of `nodeId` when it has a backup, otherwise of the first backup-enabled node. */
export function BackupPanel({ step, nodeId, ...live }: { step: number; nodeId?: string | null } & LiveProps) {
  const view = useView(live);
  const node = view.nodes.find((n) => n.id === nodeId && n.backup.enabled) ?? view.nodes.find((n) => n.backup.enabled);
  if (!node) {
    return (
      <p className="empty-line" data-testid="backup-panel-empty">
        No node in this model has a backup.
      </p>
    );
  }
  const cur = nodeStepAt(view, node.id, step);
  const cells = Array.from({ length: node.backup.endurance }, (_, i) => i);
  return (
    <div className="backup" data-testid="backup-panel">
      <div className="backup__summary">
        <div>
          <span className="metric__label">{node.id} backup · t{step}</span>
          <StateBadge
            state={cur.backupState}
            severity={cur.backupState === "EXHAUSTED" ? "critical" : cur.backupState === "ACTIVE" ? "warning" : "healthy"}
            testId="backup-state-badge"
          />
        </div>
        <div className="backup__spec mono-muted">
          {formatBp(node.backup.capacity)} bp · {node.backup.endurance} steps · θ {formatBp(node.backup.threshold)}
        </div>
      </div>
      <ol className="backup__steps">
        {view.steps.map((s) => {
          const b = s.nodes[node.id] ?? EMPTY_NODE_STEP;
          const left = b.backupEndurance ?? 0;
          return (
            <li key={s.t} data-current={s.t === step} data-future={s.t > step} data-testid={`backup-step-${s.t}`}>
              <span className="backup__t">t{s.t}</span>
              <span className="backup__cells" aria-label={`${left} of ${node.backup.endurance} endurance steps left`}>
                {cells.map((i) => (
                  <i key={i} data-filled={i < left} data-state={b.backupState} />
                ))}
              </span>
              <span className="backup__state">{b.backupState}</span>
              <span className="backup__rule mono-muted">{b.backupRule ?? "—"}</span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

// ---------------------------------------------------------------- Comparison

export function ComparisonPanel({ step, ...live }: { step: number } & LiveProps) {
  const view = useView(live);
  return (
    <div className="table-wrap">
      <table className="data-table" data-testid="comparison-table">
        <thead>
          <tr>
            <th>Node</th>
            <th className="num">t0</th>
            <th className="num">t{step}</th>
            <th className="num">Δ bp</th>
            <th>State</th>
          </tr>
        </thead>
        <tbody>
          {view.nodes.map((n) => {
            const base = nodeStepAt(view, n.id, 0);
            const cur = nodeStepAt(view, n.id, step);
            const delta = cur.capacity - base.capacity;
            return (
              <tr key={n.id} data-testid={`comparison-row-${n.id}`}>
                <td>
                  <code>{n.id}</code>
                </td>
                <td className="num">{formatBp(base.capacity)}</td>
                <td className="num">{formatBp(cur.capacity)}</td>
                <td className="num" data-delta={delta < 0 ? "down" : "flat"}>
                  {delta === 0 ? "0" : formatBp(delta)}
                </td>
                <td>
                  <StateBadge state={cur.state} severity={severityOf(cur)} />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
