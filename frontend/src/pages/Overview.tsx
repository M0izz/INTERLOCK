import { useCallback, useState } from "react";
import {
  BackupPanel,
  CausalChain,
  ComparisonPanel,
  FixtureNotice,
  NodeInspector,
  ServiceLossChart,
  StepScrubber,
} from "../components/dashboard/Fixture";
import { DependencyGraph } from "../components/graph/DependencyGraph";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { STEPS, formatBp, recordsUpTo, type NodeId } from "../data/floodFixture";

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

export default function Overview() {
  const [step, setStep] = useState(3);
  const [selected, setSelected] = useState<NodeId>("PUMP");
  const changeStep = useCallback((t: number) => setStep(t), []);
  const snap = STEPS[step];

  return (
    <div className="page" data-testid="page-overview">
      <PageHeader
        eyebrow="Overview"
        title="Golden flood cascade"
        description="GRID → SUB → PUMP → WATER → HOSP. A persistent flood at t1 destroys the substation; the pump's backup holds for two steps, then the cascade reaches the hospital."
      />
      <FixtureNotice />

      <div className="kpis" data-testid="overview-kpis">
        <div className="kpi">
          <span className="metric__label">Step</span>
          <span className="kpi__value" data-testid="kpi-step">t{step} <small>/ T4</small></span>
        </div>
        <div className="kpi">
          <span className="metric__label">Service loss L(t)</span>
          <span className="kpi__value" data-testid="kpi-loss" data-severity={(snap.loss ?? 0) > 0 ? "critical" : "healthy"}>
            {snap.loss === null ? "—" : formatBp(snap.loss)} <small>w·bp</small>
          </span>
        </div>
        <div className="kpi">
          <span className="metric__label">Cumulative L_total</span>
          <span className="kpi__value" data-testid="kpi-cumulative">
            {snap.cumulative === null ? "—" : formatBp(snap.cumulative)} <small>w·bp</small>
          </span>
        </div>
        <div className="kpi">
          <span className="metric__label">Failed services F(t)</span>
          <span className="kpi__value" data-testid="kpi-failed" data-severity={snap.failedServices > 0 ? "critical" : "healthy"}>
            {snap.failedServices} <small>/ 2</small>
          </span>
        </div>
      </div>

      <div className="bento">
        <Panel
          className="bento__graph"
          eyebrow="Infrastructure topology"
          title={`Dependency graph · t${step}`}
          actions={<Legend />}
          testId="overview-graph-panel"
        >
          <DependencyGraph step={step} selectedId={selected} onSelect={setSelected} />
          <p className="step-note" data-testid="step-note" key={step}>
            {snap.note}
          </p>
          <StepScrubber step={step} onChange={changeStep} />
        </Panel>

        <Panel className="bento__inspector" eyebrow="Node inspector" title="Selected node" testId="overview-inspector-panel">
          <NodeInspector nodeId={selected} step={step} />
        </Panel>

        <Panel className="bento__half" eyebrow="Provenance" title={`Causal chain · up to t${step}`} testId="overview-causal-panel">
          <div className="scroll-area">
            <CausalChain records={recordsUpTo(step)} onSelect={(r) => setSelected(r.nodeId)} />
          </div>
        </Panel>

        <Panel className="bento__half" eyebrow="Metrics" title="Service loss" testId="overview-loss-panel">
          <ServiceLossChart step={step} />
        </Panel>

        <Panel className="bento__half" eyebrow="Backup" title="Endurance timeline" testId="overview-backup-panel">
          <BackupPanel step={step} />
        </Panel>

        <Panel className="bento__half" eyebrow="Comparison" title={`Baseline t0 vs t${step}`} testId="overview-comparison-panel">
          <ComparisonPanel step={step} />
        </Panel>
      </div>
    </div>
  );
}
