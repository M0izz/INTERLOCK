import { useMemo } from "react";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { Identity, Kpis, ResultLabel, Table, show } from "../components/ui/Engine";
import { useWorkspace } from "../state/Workspace";

function downloadFile(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function ReportsPage() {
  const { results } = useWorkspace();
  const { simulation: sim, keystone: ks, counterfactuals: cf, optimization: opt, evidence: ev } = results;

  const label = sim?.label ?? ks?.label ?? cf?.label ?? opt?.label ?? ev?.label ?? "SIMULATED — SYNTHETIC INFRASTRUCTURE MODEL";

  const markdownReport = useMemo(() => {
    const lines: string[] = [
      `# INTERLOCK Resilience Assessment Report`,
      ``,
      `> **${label}**`,
      ``,
      `## 1. Provenance & Simulation Summary`,
    ];

    if (sim) {
      lines.push(
        `- **Model ID:** \`${sim.result.model_id}\``,
        `- **Run ID:** \`${sim.run_id}\``,
        `- **Result Hash:** \`${sim.result_hash}\``,
        `- **Total Service Loss:** ${sim.metrics.total_service_loss} weight·bp`,
        `- **Monitored Services:** ${sim.metrics.service_node_ids.join(", ") || "none"}`,
        `- **Full Recovery Step:** ${sim.metrics.full_recovery_step ?? "Not recovered within horizon"}`,
        ``
      );
    } else {
      lines.push(`_No simulation run available._`, ``);
    }

    lines.push(`## 2. Keystone Node Ranking`);
    if (ks) {
      lines.push(
        `- **Baseline Run ID:** \`${ks.baseline_run_id}\` (Loss: ${ks.baseline_total_service_loss})`,
        ``,
        `| Rank | Node | Kind | Impact Score (K) | Class | Outage Loss |`,
        `| --- | --- | --- | --- | --- | --- |`,
        ...ks.entries.map(
          (e) => `| ${e.rank} | ${e.node_id} | ${e.node_kind} | ${e.impact_score} | ${e.impact_class} | ${e.comparison_total_service_loss} |`
        ),
        ``
      );
    } else {
      lines.push(`_Keystone analysis not run._`, ``);
    }

    lines.push(`## 3. Counterfactual Comparisons`);
    if (cf) {
      lines.push(
        `| Counterfactual | Baseline Loss | Alternative Loss | Avoided Loss | Outcome |`,
        `| --- | --- | --- | --- | --- |`,
        ...cf.comparisons.map(
          (c) =>
            `| ${c.counterfactual_id} | ${c.baseline_total_service_loss} | ${c.counterfactual_total_service_loss} | ${c.avoided_service_loss} | ${c.outcome} |`
        ),
        ``
      );
    } else {
      lines.push(`_Counterfactual analysis not run._`, ``);
    }

    lines.push(`## 4. Intervention Optimization`);
    if (opt) {
      lines.push(
        `- **Status:** ${opt.status}`,
        `- **Selected Interventions:** ${opt.selected.map((s) => String(s.id)).join(", ") || "none"}`,
        `- **Cost / Budget:** ${opt.total_cost} / ${opt.budget}`,
        `- **Service Loss:** ${opt.baseline.metrics.total_service_loss} → ${opt.optimized.metrics.total_service_loss}`,
        ``
      );
    } else {
      lines.push(`_Intervention optimization not run._`, ``);
    }

    lines.push(`## 5. Evidence & Sensitivity Coverage`);
    if (ev) {
      const c = ev.evidence.coverage;
      lines.push(
        `- **Total Subjects:** ${c.total_subjects} (Verified: ${c.verified}, Assumed: ${c.assumed}, Synthetic: ${c.synthetic}, Missing: ${c.missing})`,
        `- **Uncertainty Status:** ${ev.evidence.uncertainty.status}`,
        ``
      );
    } else {
      lines.push(`_Evidence analysis not run._`, ``);
    }

    return lines.join("\n");
  }, [label, sim, ks, cf, opt, ev]);

  const jsonBundle = useMemo(
    () =>
      JSON.stringify(
        {
          label,
          generated_at: new Date().toISOString(),
          simulation: sim ?? null,
          keystone: ks ?? null,
          counterfactuals: cf ?? null,
          optimization: opt ?? null,
          evidence: ev ?? null,
        },
        null,
        2
      ),
    [label, sim, ks, cf, opt, ev]
  );

  const exportMarkdown = () => downloadFile(`interlock-report-${sim?.run_id ?? "latest"}.md`, markdownReport, "text/markdown;charset=utf-8");
  const exportJson = () => downloadFile(`interlock-report-${sim?.run_id ?? "latest"}.json`, jsonBundle, "application/json;charset=utf-8");

  return (
    <div data-testid="page-reports">
      <PageHeader
        eyebrow="INTERLOCK workspace"
        title="Resilience Reports"
        description="Consolidated audit bundle combining simulation outcomes, keystone rankings, counterfactual deltas, optimization, and evidence coverage."
      />

      <Panel
        title="Executive Summary & Export"
        testId="reports-summary-panel"
        actions={
          <div style={{ display: "flex", gap: "0.5rem" }}>
            <button type="button" className="button" onClick={exportMarkdown} data-testid="export-md-btn">
              Download Markdown (.md)
            </button>
            <button type="button" className="button" onClick={exportJson} data-testid="export-json-btn">
              Download JSON (.json)
            </button>
          </div>
        }
      >
        <ResultLabel label={label} />

        {sim ? (
          <>
            <Kpis
              items={[
                { label: "Total service loss", value: sim.metrics.total_service_loss, testId: "rep-kpi-loss" },
                { label: "Full recovery step", value: show(sim.metrics.full_recovery_step), testId: "rep-kpi-recovery" },
                { label: "Keystone nodes", value: ks ? ks.entries.length : "—", testId: "rep-kpi-keystone" },
                { label: "Evidence verified", value: ev ? `${ev.evidence.coverage.verified}/${ev.evidence.coverage.total_subjects}` : "—", testId: "rep-kpi-evidence" },
              ]}
            />
            <details style={{ marginTop: "0.75rem" }}>
              <summary style={{ cursor: "pointer", fontSize: "0.82rem", fontWeight: 600 }}>
                Deterministic Run Provenance ({sim.run_id.slice(0, 12)}…)
              </summary>
              <div style={{ marginTop: "0.5rem" }}>
                <Identity
                  items={[
                    ["run_id", sim.run_id],
                    ["result_hash", sim.result_hash],
                    ["model_id", sim.result.model_id],
                  ]}
                />
              </div>
            </details>
          </>
        ) : (
          <p className="muted">No simulation run yet.</p>
        )}
      </Panel>

      {ks && (
        <Panel title="Keystone Node Ranking" testId="reports-keystone-panel">
          <Table
            testId="reports-keystone-table"
            head={["Rank", "Node", "Kind", "Impact Score (K)", "Class", "Outage Loss"]}
            rows={ks.entries.map((e) => [
              e.rank,
              <strong key="n">{e.node_id}</strong>,
              e.node_kind,
              e.impact_score,
              e.impact_class,
              e.comparison_total_service_loss,
            ])}
          />
        </Panel>
      )}

      {cf && (
        <Panel title="Counterfactual Comparisons" testId="reports-cf-panel">
          <Table
            testId="reports-cf-table"
            head={["Counterfactual", "Baseline Loss", "Alternative Loss", "Avoided Loss", "Outcome"]}
            rows={cf.comparisons.map((c) => [
              <strong key="id">{c.counterfactual_id}</strong>,
              c.baseline_total_service_loss,
              c.counterfactual_total_service_loss,
              c.avoided_service_loss,
              c.outcome,
            ])}
          />
        </Panel>
      )}

      {opt && (
        <Panel title="Recommended Interventions" testId="reports-opt-panel">
          <Kpis
            items={[
              { label: "Status", value: opt.status, testId: "rep-opt-status" },
              { label: "Selected", value: opt.selected.map((s) => String(s.id)).join(", ") || "none", testId: "rep-opt-selected" },
              { label: "Cost / Budget", value: `${opt.total_cost} / ${opt.budget}`, testId: "rep-opt-cost" },
              { label: "Loss Reduction", value: `${opt.baseline.metrics.total_service_loss} → ${opt.optimized.metrics.total_service_loss}`, testId: "rep-opt-loss" },
            ]}
          />
        </Panel>
      )}

      <Panel title="Raw Markdown Export Source" testId="reports-preview-panel">
        <details>
          <summary style={{ cursor: "pointer", fontWeight: 600 }}>Toggle raw Markdown text</summary>
          <pre
            style={{
              margin: "0.75rem 0 0",
              padding: "0.85rem",
              borderRadius: "var(--radius-md, 8px)",
              background: "var(--color-surface-2)",
              border: "1px solid var(--color-border)",
              fontSize: "0.82rem",
              lineHeight: 1.5,
              overflowX: "auto",
              whiteSpace: "pre-wrap",
            }}
          >
            {markdownReport}
          </pre>
        </details>
      </Panel>
    </div>
  );
}
