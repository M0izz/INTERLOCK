import { useState } from "react";
import { apiPost } from "../lib/api";
import type { ModelValidationResponse } from "../lib/types";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { ErrorPanel, Identity, JsonEditor, RunButton } from "../components/ui/Engine";
import { useRunner } from "../hooks/useRunner";

export function InfrastructurePage() {
  const { busy, error, run } = useRunner();
  const [valid, setValid] = useState<ModelValidationResponse | null>(null);
  const validate = () =>
    run((input) => apiPost<ModelValidationResponse>("/api/v1/models/validate", { model: input("model") }), setValid);
  return (
    <div data-testid="page-infrastructure">
      <PageHeader eyebrow="INTERLOCK workspace" title="Infrastructure Model" description="Nodes and dependency edges (SEMANTICS.md §4–§6). The engine validates the model; this page only edits and submits it." />
      <Panel title="Model JSON" testId="model-editor-panel" actions={<RunButton onClick={validate} busy={busy} label="Validate model" testId="validate-model-btn" />}>
        <JsonEditor inputKey="model" label="model" rows={22} />
        <ErrorPanel error={error} />
        {valid && !error && (
          <div data-testid="model-valid-result">
            <p className="ok-text">Valid: {valid.node_count} nodes, {valid.edge_count} edges.</p>
            <Identity items={[["model_id", valid.model_id], ["evaluation order", valid.evaluation_order.join(" → ")]]} />
          </div>
        )}
      </Panel>
    </div>
  );
}

export function ScenariosPage() {
  return (
    <div data-testid="page-scenarios">
      <PageHeader eyebrow="INTERLOCK workspace" title="Scenarios" description="Horizon, damage events and repairs (§9–§10), plus the optional evidence register (§20A). Leave the evidence editor empty to submit no register." />
      <Panel title="Scenario JSON" testId="scenario-editor-panel">
        <JsonEditor inputKey="scenario" label="scenario" rows={16} />
      </Panel>
      <Panel title="Evidence register JSON" testId="evidence-editor-panel">
        <JsonEditor inputKey="evidence" label="evidence" rows={14} />
      </Panel>
    </div>
  );
}
