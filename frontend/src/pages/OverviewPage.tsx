import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, apiGet } from "../lib/api";
import type { EngineInfo, HealthResponse } from "../lib/types";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { ErrorPanel, Identity, Kpis, RunButton, show } from "../components/ui/Engine";
import { useWorkspace } from "../state/Workspace";

export default function OverviewPage() {
  const { exampleState, exampleError, loadExample, results } = useWorkspace();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [engine, setEngine] = useState<EngineInfo | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  const check = () => {
    setBusy(true);
    setError(null);
    Promise.all([apiGet<HealthResponse>("/api/health"), apiGet<EngineInfo>("/api/v1/engine")])
      .then(([h, e]) => {
        setHealth(h);
        setEngine(e);
      })
      .catch((err: unknown) => {
        setError(err instanceof ApiError ? err : new ApiError(0, "client_error", String(err), []));
      })
      .finally(() => setBusy(false));
  };
  useEffect(check, []);

  const sim = results.simulation;
  return (
    <div data-testid="page-overview">
      <PageHeader
        eyebrow="INTERLOCK workspace"
        title="Overview"
        description="Live status of the API and the simulation engine, and the identity of the latest run. Every value below comes from the backend."
      />
      <Panel title="Backend and engine status" testId="status-panel" actions={<RunButton onClick={check} busy={busy} label="Re-check" testId="recheck-status-btn" />}>
        <ErrorPanel error={error} />
        {health && engine && (
          <Kpis
            items={[
              { label: "API health", value: health.status, testId: "kpi-api-health" },
              { label: "Engine importable", value: show(health.engine.available), testId: "kpi-engine-available" },
              { label: "Engine self-check", value: engine.ready ? "ready" : "not ready", testId: "kpi-engine-ready" },
              { label: "Semantics version", value: engine.semantics_version, testId: "kpi-semantics-version" },
              { label: "Engine version", value: engine.engine_version, testId: "kpi-engine-version" },
            ]}
          />
        )}
      </Panel>
      <Panel title="Example inputs" testId="example-panel" actions={<RunButton onClick={loadExample} busy={exampleState === "loading"} label="Reload example" testId="reload-example-btn" />}>
        <p className="muted" data-testid="example-state">
          {exampleState === "loaded" && "Synthetic flood cascade (SEMANTICS.md §18) loaded into the editors. Edit it under Infrastructure Model and Scenarios."}
          {exampleState === "loading" && "Loading example from the backend…"}
          {exampleState === "failed" && `Example could not be loaded: ${exampleError}`}
        </p>
      </Panel>
      <Panel title="Latest simulation" testId="latest-run-panel">
        {sim ? (
          <Identity items={[["run_id", sim.run_id], ["result_hash", sim.result_hash], ["model_id", sim.result.model_id]]} />
        ) : (
          <p className="muted">No run yet. <Link className="text-link" to="/app/simulations" data-testid="go-simulations-link">Run a simulation</Link>.</p>
        )}
      </Panel>
    </div>
  );
}
