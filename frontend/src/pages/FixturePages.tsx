import { useState } from "react";
import { CausalChain, FixtureNotice, StepScrubber } from "../components/dashboard/Fixture";
import { DependencyGraph } from "../components/graph/DependencyGraph";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import {
  CONFIG,
  EDGES,
  EVENT,
  NODES,
  RECORDS,
  STEPS,
  ancestorsOf,
  formatBp,
  severityAt,
  type CausalRecord,
  type NodeId,
} from "../data/floodFixture";

// Fixture-backed workspace pages. Each shows only values transcribed from SEMANTICS.md §18.

export function InfrastructureModelPage() {
  const [selected, setSelected] = useState<NodeId | null>(null);
  return (
    <div className="page" data-testid="page-infrastructure">
      <PageHeader eyebrow="Infrastructure Model" title="Dependency graph" description="Nodes, directed dependency edges and the rules that combine them. Shown at the declared initial state t0." />
      <FixtureNotice />
      <Panel eyebrow="Topology" title="5 nodes · 4 edges · 1 input group each" testId="model-graph-panel">
        <DependencyGraph step={0} selectedId={selected} onSelect={setSelected} testId="model-graph" />
      </Panel>
      <div className="two-col">
        <Panel eyebrow="§18.1" title="Nodes" testId="model-nodes-panel">
          <div className="table-wrap">
            <table className="data-table" data-testid="model-nodes-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Kind</th>
                  <th className="num">Initial</th>
                  <th className="num">F</th>
                  <th className="num">O</th>
                  <th className="num">Weight</th>
                  <th>Backup</th>
                </tr>
              </thead>
              <tbody>
                {NODES.map((n) => (
                  <tr key={n.id} data-selected={selected === n.id} onClick={() => setSelected(n.id)} data-testid={`model-node-row-${n.id}`}>
                    <td>
                      <code>{n.id}</code> <span className="cell-sub">{n.name}</span>
                    </td>
                    <td className="mono-muted">{n.kind}</td>
                    <td className="num">{formatBp(n.initial)}</td>
                    <td className="num">{formatBp(n.failureThreshold)}</td>
                    <td className="num">{formatBp(n.operatingThreshold)}</td>
                    <td className="num">{n.serviceWeight}</td>
                    <td className="mono-muted">{n.backup.enabled ? `${formatBp(n.backup.capacity)} · ${n.backup.endurance} steps` : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
        <Panel eyebrow="§18.2" title="Edges" testId="model-edges-panel">
          <div className="table-wrap">
            <table className="data-table" data-testid="model-edges-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Path</th>
                  <th>Rule</th>
                  <th className="num">R</th>
                  <th className="num">Delay</th>
                </tr>
              </thead>
              <tbody>
                {EDGES.map((e) => (
                  <tr key={e.id} data-testid={`model-edge-row-${e.id}`}>
                    <td>
                      <code>{e.id}</code>
                    </td>
                    <td className="mono">{e.source} → {e.target}</td>
                    <td className="mono-muted">{e.rule}</td>
                    <td className="num">{formatBp(e.required)}</td>
                    <td className="num">{e.delay}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      </div>
    </div>
  );
}

export function ScenarioStudioPage() {
  return (
    <div className="page" data-testid="page-scenarios">
      <PageHeader eyebrow="Scenario Studio" title="FLOOD-01 scenario" description="The single disruption event and simulation configuration of the golden fixture. Scenario authoring needs the scenario API, which does not exist yet." />
      <FixtureNotice />
      <div className="two-col">
        <Panel eyebrow="§18.3 · Event" title={EVENT.id} testId="scenario-event-panel">
          <dl className="kv kv--wide">
            <div><dt>Type</dt><dd>{EVENT.type}</dd></div>
            <div><dt>Targets</dt><dd>{EVENT.targets.join(", ")}</dd></div>
            <div><dt>Start step</dt><dd>t{EVENT.startStep}</dd></div>
            <div><dt>Duration</dt><dd>{EVENT.durationSteps} step</dd></div>
            <div><dt>Remaining capacity</dt><dd>{formatBp(EVENT.remainingCapacity)} bp</dd></div>
            <div><dt>Damage mode</dt><dd>{EVENT.mode}</dd></div>
          </dl>
          <div className="event-window" data-testid="scenario-event-window">
            {STEPS.map((s) => (
              <div key={s.t} className="event-window__cell" data-active={s.t === EVENT.startStep} data-persist={s.t > EVENT.startStep}>
                <span>t{s.t}</span>
                <em>{s.t === EVENT.startStep ? "event active" : s.t > EVENT.startStep ? "damage persists" : "—"}</em>
              </div>
            ))}
          </div>
        </Panel>
        <Panel eyebrow="§18.0 · Configuration" title="Simulation run settings" testId="scenario-config-panel">
          <dl className="kv kv--wide">
            <div><dt>Horizon T</dt><dd>{CONFIG.horizon}</dd></div>
            <div><dt>Interventions</dt><dd>{CONFIG.interventions}</dd></div>
            <div><dt>Repair actions</dt><dd>{CONFIG.repairActions}</dd></div>
            <div><dt>Step length</dt><dd>1 hour</dd></div>
          </dl>
          <p className="empty-line" data-testid="scenario-authoring-note">
            Creating and editing scenarios is not built yet; it arrives with the scenario API.
          </p>
        </Panel>
      </div>
    </div>
  );
}

export function SimulationRunsPage() {
  const [step, setStep] = useState(4);
  return (
    <div className="page" data-testid="page-simulations">
      <PageHeader eyebrow="Simulation Runs" title="Expected run · golden flood" description="No engine run exists yet. This matrix is the specification's expected output for the golden fixture, step by step." />
      <FixtureNotice />
      <Panel eyebrow="§18.6" title="State matrix" testId="runs-matrix-panel">
        <div className="table-wrap">
          <table className="matrix" data-testid="runs-state-matrix">
            <thead>
              <tr>
                <th>Node</th>
                {STEPS.map((s) => (
                  <th key={s.t} data-current={s.t === step}>t{s.t}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {NODES.map((n) => (
                <tr key={n.id}>
                  <th scope="row"><code>{n.id}</code></th>
                  {STEPS.map((s) => (
                    <td key={s.t} data-severity={severityAt(n.id, s.t)} data-current={s.t === step} data-testid={`matrix-${n.id}-${s.t}`}>
                      <span className="matrix__value">{formatBp(s.nodes[n.id].capacity)}</span>
                      <span className="matrix__state">{s.nodes[n.id].state}</span>
                    </td>
                  ))}
                </tr>
              ))}
              <tr className="matrix__metric">
                <th scope="row">L(t)</th>
                {STEPS.map((s) => <td key={s.t}>{s.loss === null ? "—" : formatBp(s.loss)}</td>)}
              </tr>
              <tr className="matrix__metric">
                <th scope="row">L_total</th>
                {STEPS.map((s) => <td key={s.t}>{s.cumulative === null ? "—" : formatBp(s.cumulative)}</td>)}
              </tr>
              <tr className="matrix__metric">
                <th scope="row">PUMP backup</th>
                {STEPS.map((s) => <td key={s.t}>{s.pumpBackup.state} · {s.pumpBackup.endurance}</td>)}
              </tr>
            </tbody>
          </table>
        </div>
        <StepScrubber step={step} onChange={setStep} />
      </Panel>
    </div>
  );
}

export function CausalExplorerPage() {
  const [active, setActive] = useState<CausalRecord>(RECORDS[RECORDS.length - 1]);
  const ancestors = ancestorsOf(active.id);
  return (
    <div className="page" data-testid="page-causal-explorer">
      <PageHeader eyebrow="Causal Explorer" title="Provenance of the cascade" description="The 11 expected causal records of §18.7 in execution order. Select a record to trace its ancestors back to FLOOD-01." />
      <FixtureNotice />
      <div className="explorer">
        <Panel eyebrow="§18.7" title="Records · execution order" testId="causal-records-panel">
          <CausalChain records={RECORDS} activeId={active.id} highlight={ancestors} onSelect={setActive} testId="causal-explorer-chain" />
        </Panel>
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
                {RECORDS.filter((r) => ancestors.has(r.id) || r.id === active.id).map((r) => (
                  <li key={r.id} data-self={r.id === active.id}>
                    <code>{r.id}</code>
                    <span className="mono-muted">{r.type}</span>
                  </li>
                ))}
              </ol>
            </div>
          </Panel>
          <Panel eyebrow="Location" title={`Graph at t${active.step}`} testId="causal-graph-panel">
            <DependencyGraph step={active.step} selectedId={active.nodeId} testId="causal-graph" />
          </Panel>
        </div>
      </div>
    </div>
  );
}
