import { useEffect, useState } from "react";
import {
  FIXTURE_LABEL,
  FIXTURE_SOURCE,
  NODES,
  RECORDS,
  STEPS,
  formatBp,
  nodeById,
  percent,
  recordsUpTo,
  severityAt,
  type CausalRecord,
  type NodeId,
  type OpState,
  type Severity,
} from "../../data/floodFixture";
import { Icon } from "../icons/Icon";

// Dashboard building blocks for the golden flood fixture (display only).

export function FixtureNotice() {
  return (
    <div className="fixture-notice" data-testid="fixture-notice" role="note">
      <span className="fixture-notice__dot" aria-hidden="true" />
      <span className="fixture-notice__label">{FIXTURE_LABEL}</span>
      <span className="fixture-notice__source">{FIXTURE_SOURCE}</span>
    </div>
  );
}

const STATE_SEVERITY: Record<OpState, Severity> = { OPERATIONAL: "healthy", DEGRADED: "warning", FAILED: "critical" };

export function StateBadge({ state, severity, testId }: { state: string; severity?: Severity; testId?: string }) {
  const sev = severity ?? STATE_SEVERITY[state as OpState] ?? "neutral";
  return (
    <span className="state-badge" data-severity={sev} data-testid={testId}>
      <span className="state-badge__dot" aria-hidden="true" />
      {state}
    </span>
  );
}

// ---------------------------------------------------------------- Step scrubber

const STEP_MARKERS: Record<number, string> = {
  0: "Initial state",
  1: "FLOOD-01 · backup on",
  2: "Last backup step",
  3: "Backup exhausted · cascade",
  4: "Horizon T = 4",
};

export function StepScrubber({ step, onChange }: { step: number; onChange: (t: number) => void }) {
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => onChange((step + 1) % STEPS.length), 1400);
    return () => window.clearInterval(id);
  }, [playing, step, onChange]);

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
      <ol className="scrubber__track" style={{ ["--progress" as string]: `${(step / (STEPS.length - 1)) * 100}%` }}>
        {STEPS.map((s) => (
          <li key={s.t} className="scrubber__item">
            <button
              type="button"
              className="scrubber__step"
              aria-current={s.t === step ? "step" : undefined}
              data-passed={s.t <= step}
              data-severity={s.failedServices > 0 ? "critical" : s.pumpBackup.state === "ACTIVE" ? "warning" : "healthy"}
              onClick={() => onChange(s.t)}
              data-testid={`step-scrubber-${s.t}`}
            >
              <span className="scrubber__dot" aria-hidden="true" />
              <span className="scrubber__t">t{s.t}</span>
              <span className="scrubber__marker">{STEP_MARKERS[s.t]}</span>
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}

// ---------------------------------------------------------------- Node inspector

export function NodeInspector({ nodeId, step }: { nodeId: NodeId; step: number }) {
  const n = nodeById(nodeId);
  const s = STEPS[step].nodes[nodeId];
  const sev = severityAt(nodeId, step);
  const own = RECORDS.filter((r) => r.nodeId === nodeId && r.step <= step);
  const backup = STEPS[step].pumpBackup;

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
          <span style={{ width: percent(s.capacity) }} />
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
          <dd>{n.backup.enabled ? `${backup.state} · ${backup.endurance}/${n.backup.endurance} steps` : "DISABLED"}</dd>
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
  records: CausalRecord[];
  activeId?: string | null;
  highlight?: Set<string>;
  onSelect?: (r: CausalRecord) => void;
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
        No causal records at this step. The cascade begins at t1.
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

export function ServiceLossChart({ step }: { step: number }) {
  const W = 520;
  const H = 210;
  const pad = { l: 56, r: 16, t: 16, b: 30 };
  const max = 60000;
  const steps = STEPS.slice(1);
  const x = (t: number) => pad.l + ((t - 1) / 3) * (W - pad.l - pad.r - 40) + 20;
  const y = (v: number) => H - pad.b - (v / max) * (H - pad.t - pad.b);
  const line = steps.map((s, i) => `${i === 0 ? "M" : "L"} ${x(s.t)} ${y(s.cumulative ?? 0)}`).join(" ");

  return (
    <div className="chart" data-testid="service-loss-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Service loss per step and cumulative loss, weight·bp">
        {[0, 30000, 60000].map((v) => (
          <g key={v}>
            <line x1={pad.l} x2={W - pad.r} y1={y(v)} y2={y(v)} className="chart__grid" />
            <text x={pad.l - 8} y={y(v) + 4} className="chart__tick" textAnchor="end">
              {formatBp(v)}
            </text>
          </g>
        ))}
        {steps.map((s) => (
          <g key={s.t} data-current={s.t === step} data-future={s.t > step}>
            <rect
              x={x(s.t) - 14}
              y={y(s.loss ?? 0)}
              width={28}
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

export function BackupPanel({ step }: { step: number }) {
  const pump = nodeById("PUMP");
  return (
    <div className="backup" data-testid="backup-panel">
      <div className="backup__summary">
        <div>
          <span className="metric__label">PUMP backup · t{step}</span>
          <StateBadge
            state={STEPS[step].pumpBackup.state}
            severity={STEPS[step].pumpBackup.state === "EXHAUSTED" ? "critical" : STEPS[step].pumpBackup.state === "ACTIVE" ? "warning" : "healthy"}
            testId="backup-state-badge"
          />
        </div>
        <div className="backup__spec mono-muted">
          {formatBp(pump.backup.capacity)} bp · {pump.backup.endurance} steps · θ {formatBp(pump.backup.threshold)}
        </div>
      </div>
      <ol className="backup__steps">
        {STEPS.map((s) => (
          <li key={s.t} data-current={s.t === step} data-future={s.t > step} data-testid={`backup-step-${s.t}`}>
            <span className="backup__t">t{s.t}</span>
            <span className="backup__cells" aria-label={`${s.pumpBackup.endurance} of 2 endurance steps left`}>
              {[0, 1].map((i) => (
                <i key={i} data-filled={i < s.pumpBackup.endurance} data-state={s.pumpBackup.state} />
              ))}
            </span>
            <span className="backup__state">{s.pumpBackup.state}</span>
            <span className="backup__rule mono-muted">{s.pumpBackup.rule ?? "—"}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

// ---------------------------------------------------------------- Comparison

export function ComparisonPanel({ step }: { step: number }) {
  const base = STEPS[0];
  const cur = STEPS[step];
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
        {NODES.map((n) => {
          const delta = cur.nodes[n.id].capacity - base.nodes[n.id].capacity;
          return (
            <tr key={n.id} data-testid={`comparison-row-${n.id}`}>
              <td>
                <code>{n.id}</code>
              </td>
              <td className="num">{formatBp(base.nodes[n.id].capacity)}</td>
              <td className="num">{formatBp(cur.nodes[n.id].capacity)}</td>
              <td className="num" data-delta={delta < 0 ? "down" : "flat"}>
                {delta === 0 ? "0" : formatBp(delta)}
              </td>
              <td>
                <StateBadge state={cur.nodes[n.id].state} severity={severityAt(n.id, step)} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
    </div>
  );
}

export { recordsUpTo };
