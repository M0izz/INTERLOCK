import { useCallback, useMemo, useState } from "react";
import {
  BackupPanel,
  CausalChain,
  ComparisonPanel,
  FixtureNotice,
  NodeInspector,
  ServiceLossChart,
  StepScrubber,
  clampStep,
  recordsUpTo,
  useView,
} from "../components/dashboard/Fixture";
import { DependencyGraph } from "../components/graph/DependencyGraph";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { RunButton } from "../components/ui/Engine";
import { formatBp } from "../data/floodFixture";
import { useApiHealth } from "../hooks/useApiHealth";
import { useWorkspace } from "../state/Workspace";

function Legend() {
  return (
    <ul className="legend" data-testid="graph-legend">
      <li data-severity="healthy">Operational</li>
      <li data-severity="warning">Degraded / on backup</li>
      <li data-severity="critical">Failed</li>
      <li data-severity="flow">Supplying edge</li>
    </ul>
  );
}

const HEALTH_LABELS = { checking: "Checking API…", online: "API online", degraded: "Engine unavailable", unreachable: "API unreachable" } as const;

function parse(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}

export default function OverviewPage() {
  const { texts, results, exampleState, exampleError, loadExample } = useWorkspace();
  const health = useApiHealth();
  const sim = results.simulation;
  const model = useMemo(() => parse(texts.model), [texts.model]);
  const scenario = useMemo(() => parse(texts.scenario), [texts.scenario]);
  const live = { sim, model, scenario };
  const view = useView(live);

  // Until the user picks a step: the first step with a failed service, else the last step.
  const [pickedStep, setPickedStep] = useState<number | null>(null);
  const defaultStep = view.steps.find((s) => s.failedServices > 0)?.t ?? view.steps.length - 1;
  const step = clampStep(view, pickedStep ?? defaultStep);
  const changeStep = useCallback((t: number) => setPickedStep(t), []);

  const [picked, setPicked] = useState<string | null>(null);
  const selected =
    view.nodes.find((n) => n.id === picked)?.id ?? view.nodes.find((n) => n.backup.enabled)?.id ?? view.nodes[0]?.id ?? "";

  const snap = view.steps[step];
  const last = view.steps.length - 1;

  return (
    <div className="page" data-testid="page-overview">
      <PageHeader
        eyebrow="Overview"
        title={sim ? "Latest simulation" : "Golden flood cascade"}
        description={
          sim
            ? `${view.nodes.map((n) => n.id).join(" → ")}. Every value below is read from the engine response for the current model and scenario.`
            : "No engine run is available yet, so the transcribed reference fixture is shown until the simulation returns."
        }
      />
      <div className="fixture-notice" data-testid="overview-status-notice" role="note">
        <span className="status-pill" data-state={health} data-testid="overview-api-health" role="status">
          <span className="status-pill__dot" aria-hidden="true" />
          <span className="status-pill__label">{HEALTH_LABELS[health]}</span>
        </span>
        <span className="fixture-notice__source" data-testid="example-state">
          {exampleState === "loaded" && (sim ? "Inputs loaded · simulation current" : "Inputs loaded · waiting for simulation")}
          {exampleState === "loading" && "Loading example from the backend…"}
          {exampleState === "failed" && `Example could not be loaded: ${exampleError}`}
        </span>
        <RunButton onClick={loadExample} busy={exampleState === "loading"} label="Reload example" testId="reload-example-btn" />
      </div>
      <FixtureNotice sim={sim} />

      <div className="kpis" data-testid="overview-kpis">
        <div className="kpi">
          <span className="metric__label">Step</span>
          <span className="kpi__value" data-testid="kpi-step">t{step} <small>/ T{last}</small></span>
        </div>
        <div className="kpi">
          <span className="metric__label">Service loss L(t)</span>
          <span className="kpi__value" data-testid="kpi-loss" data-severity={(snap?.loss ?? 0) > 0 ? "critical" : "healthy"}>
            {snap?.loss == null ? "—" : formatBp(snap.loss)} <small>w·bp</small>
          </span>
        </div>
        <div className="kpi">
          <span className="metric__label">Cumulative L_total</span>
          <span className="kpi__value" data-testid="kpi-cumulative">
            {snap?.cumulative == null ? "—" : formatBp(snap.cumulative)} <small>w·bp</small>
          </span>
        </div>
        <div className="kpi">
          <span className="metric__label">Failed services F(t)</span>
          <span className="kpi__value" data-testid="kpi-failed" data-severity={(snap?.failedServices ?? 0) > 0 ? "critical" : "healthy"}>
            {snap?.failedServices ?? 0} <small>/ {view.serviceCount}</small>
          </span>
        </div>
      </div>

      <div className="bento">
        <Panel className="bento__graph" eyebrow="Infrastructure topology" title={`Dependency graph · t${step}`} actions={<Legend />} testId="overview-graph-panel">
          <DependencyGraph step={step} selectedId={selected} onSelect={setPicked} {...live} />
          <p className="step-note" data-testid="step-note" key={step}>
            {snap?.note}
          </p>
          <StepScrubber step={step} onChange={changeStep} {...live} />
        </Panel>

        <Panel className="bento__inspector" eyebrow="Node inspector" title="Selected node" testId="overview-inspector-panel">
          <NodeInspector nodeId={selected} step={step} {...live} />
        </Panel>

        <Panel className="bento__half" eyebrow="Provenance" title={`Causal chain · up to t${step}`} testId="overview-causal-panel">
          <div className="scroll-area">
            <CausalChain records={recordsUpTo(view, step)} onSelect={(r) => setPicked(r.nodeId)} />
          </div>
        </Panel>

        <Panel className="bento__half" eyebrow="Metrics" title="Service loss" testId="overview-loss-panel">
          <ServiceLossChart step={step} {...live} />
        </Panel>

        <Panel className="bento__half" eyebrow="Backup" title="Endurance timeline" testId="overview-backup-panel">
          <BackupPanel step={step} nodeId={selected} {...live} />
        </Panel>

        <Panel className="bento__half" eyebrow="Comparison" title={`Baseline t0 vs t${step}`} testId="overview-comparison-panel">
          <ComparisonPanel step={step} {...live} />
        </Panel>
      </div>
    </div>
  );
}
