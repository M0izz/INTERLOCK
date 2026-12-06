import { useMemo } from "react";
import { apiPost } from "../lib/api";
import type { CounterfactualReport, EvidenceResponse, KeystoneReport, OptimizationReport } from "../lib/types";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { ErrorPanel, Identity, JsonEditor, Kpis, ResultLabel, RunButton, Table, show } from "../components/ui/Engine";
import { useRunner } from "../hooks/useRunner";
import { useWorkspace } from "../state/Workspace";

type Input = (key: "model" | "scenario" | "evidence" | "counterfactuals" | "optimization") => unknown;

const base = (input: Input) => ({
  model: input("model"),
  scenario: input("scenario"),
  evidence: input("evidence"),
});

function safeJson<T>(raw: string): T | null {
  try {
    return JSON.parse(raw) as T;
  } catch {
    return null;
  }
}

export function KeystonePage() {
  const { results, setResult } = useWorkspace();
  const { busy, error, run } = useRunner();

  const go = () =>
    run(
      (input) => apiPost<KeystoneReport>("/api/v1/keystone", base(input)),
      (r) => setResult("keystone", r),
    );

  const ks = results.keystone;

  return (
    <div data-testid="page-keystone-analysis">
      <PageHeader
        eyebrow="INTERLOCK workspace"
        title="Keystone Analysis"
        description="K = L(outage) − L(baseline) for each node (§16). The outage is a 0 bp temporary effect over the whole horizon. Scores are signed and apply to this model and scenario only."
      />
      <Panel
        title="Ranking"
        testId="keystone-panel"
        actions={<RunButton onClick={go} busy={busy} label="Run keystone analysis" testId="run-keystone-btn" />}
      >
        <ErrorPanel error={error} />
        {!ks && !error && <p className="muted">Not run yet.</p>}
        {ks && (
          <>
            <ResultLabel label={ks.label} />
            <p className="muted" data-testid="keystone-scope-note">{ks.scope_note}</p>
            <Identity items={[["baseline run_id", ks.baseline_run_id], ["baseline loss", String(ks.baseline_total_service_loss)]]} />
            <Table
              testId="keystone-table"
              head={["rank", "node", "kind", "K", "class", "outage loss"]}
              rows={ks.entries.map((e) => [
                e.rank,
                e.node_id,
                e.node_kind,
                e.impact_score,
                <span key="c" className={`tag tag--${e.impact_class.toLowerCase()}`}>{e.impact_class}</span>,
                e.comparison_total_service_loss,
              ])}
            />
          </>
        )}
      </Panel>
    </div>
  );
}

interface CfItem {
  id?: string;
  name?: string;
  description?: string;
  interventions?: unknown[];
  [key: string]: unknown;
}

interface OptCandidate {
  id: string;
  name?: string;
  cost?: number;
  target_id?: string;
  node_id?: string;
  enabled?: boolean;
  [key: string]: unknown;
}

interface OptPayload {
  budget?: number;
  candidates?: OptCandidate[];
  [key: string]: unknown;
}

export function DecisionLabPage() {
  const { texts, setText, results, setResult } = useWorkspace();
  const cfRun = useRunner();
  const optRun = useRunner();

  const parsedCf = useMemo(() => safeJson<CfItem[] | { counterfactuals?: CfItem[] }>(texts.counterfactuals), [texts.counterfactuals]);
  const cfList: CfItem[] = Array.isArray(parsedCf)
    ? parsedCf
    : parsedCf && Array.isArray(parsedCf.counterfactuals)
      ? parsedCf.counterfactuals
      : [];

  const parsedOpt = useMemo(() => safeJson<OptPayload>(texts.optimization), [texts.optimization]);
  const optBudget = typeof parsedOpt?.budget === "number" ? parsedOpt.budget : 0;
  const optCandidates = Array.isArray(parsedOpt?.candidates) ? parsedOpt.candidates : [];

  const updateBudget = (nextBudget: number) => {
    if (!parsedOpt) return;
    setText("optimization", JSON.stringify({ ...parsedOpt, budget: nextBudget }, null, 2));
  };

  const toggleCandidate = (id: string) => {
    if (!parsedOpt || !Array.isArray(parsedOpt.candidates)) return;
    const next = parsedOpt.candidates.map((c) =>
      c.id === id ? { ...c, enabled: c.enabled === false ? true : false } : c
    );
    setText("optimization", JSON.stringify({ ...parsedOpt, candidates: next }, null, 2));
  };

  const runCf = () =>
    cfRun.run(
      (input) => apiPost<CounterfactualReport>("/api/v1/counterfactuals", { ...base(input), counterfactuals: input("counterfactuals") }),
      (r) => setResult("counterfactuals", r),
    );

  const runOpt = () =>
    optRun.run(
      (input) => {
        const o = input("optimization") as OptPayload | null;
        const activeCandidates = Array.isArray(o?.candidates)
          ? o.candidates.filter((c) => c.enabled !== false)
          : o?.candidates;
        return apiPost<OptimizationReport>("/api/v1/optimizations", {
          ...base(input),
          budget: o?.budget,
          candidates: activeCandidates,
        });
      },
      (r) => setResult("optimization", r),
    );

  const cf = results.counterfactuals;
  const opt = results.optimization;

  return (
    <div data-testid="page-decision-lab">
      <PageHeader
        eyebrow="INTERLOCK workspace"
        title="Decision Lab"
        description="Model-based counterfactuals (§15) and exhaustive intervention optimization (§14.1). Avoided loss = baseline − alternative; positive means the alternative did better."
      />

      <Panel
        title="Counterfactuals"
        testId="counterfactual-panel"
        actions={<RunButton onClick={runCf} busy={cfRun.busy} label="Run counterfactuals" testId="run-counterfactuals-btn" />}
      >
        {cfList.length > 0 && (
          <div style={{ display: "grid", gap: "0.75rem", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", marginBottom: "0.75rem" }}>
            {cfList.map((item, idx) => (
              <div key={item.id ?? idx} style={{ border: "1px solid #2c3135", borderRadius: "8px", padding: "0.75rem", background: "#14171a" }}>
                <strong>{item.id ?? `Counterfactual #${idx + 1}`}</strong>
                {item.name && <p style={{ margin: "0.25rem 0 0", fontSize: "0.85rem" }}>{item.name}</p>}
                {item.description && <p className="muted" style={{ margin: "0.25rem 0 0", fontSize: "0.8rem" }}>{item.description}</p>}
                {Array.isArray(item.interventions) && (
                  <p style={{ margin: "0.35rem 0 0", fontSize: "0.78rem", opacity: 0.8 }}>
                    Interventions: <strong>{item.interventions.length}</strong>
                  </p>
                )}
              </div>
            ))}
          </div>
        )}

        <details style={{ marginBottom: "0.75rem" }}>
          <summary style={{ cursor: "pointer", fontSize: "0.85rem", fontWeight: 600 }}>Advanced / Raw Counterfactuals JSON</summary>
          <div style={{ marginTop: "0.5rem" }}>
            <JsonEditor inputKey="counterfactuals" label="counterfactuals" rows={10} />
          </div>
        </details>

        <ErrorPanel error={cfRun.error} testId="counterfactual-error-panel" />
        {cf && (
          <div data-testid="counterfactual-result">
            <ResultLabel label={cf.label} />
            <p className="muted">{cf.disclaimer}</p>
            <Table
              testId="counterfactual-table"
              head={["id", "baseline L", "alternative L", "avoided", "|Δ|", "outcome", "avoided failed-steps", "recovery (b → alt)"]}
              rows={cf.comparisons.map((c) => [
                c.counterfactual_id,
                c.baseline_total_service_loss,
                c.counterfactual_total_service_loss,
                c.avoided_service_loss,
                c.absolute_service_loss_difference,
                c.outcome,
                c.avoided_failed_service_steps,
                `${show(c.baseline_full_recovery_step)} → ${show(c.counterfactual_full_recovery_step)}`,
              ])}
            />
          </div>
        )}
      </Panel>

      <Panel
        title="Intervention optimization"
        testId="optimization-panel"
        actions={<RunButton onClick={runOpt} busy={optRun.busy} label="Run optimizer" testId="run-optimizer-btn" />}
      >
        {parsedOpt && (
          <div style={{ marginBottom: "0.75rem" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginBottom: "0.75rem" }}>
              <label style={{ fontWeight: 600, fontSize: "0.88rem" }}>
                Total Budget:{" "}
                <input
                  type="number"
                  min={0}
                  value={optBudget}
                  onChange={(e) => updateBudget(Number(e.target.value) || 0)}
                  style={{ width: "100px", marginLeft: "0.35rem" }}
                />
              </label>
              <span className="muted" style={{ fontSize: "0.82rem" }}>
                ({optCandidates.filter((c) => c.enabled !== false).length} of {optCandidates.length} candidates active)
              </span>
            </div>

            {optCandidates.length > 0 && (
              <div style={{ display: "grid", gap: "0.6rem", gridTemplateColumns: "repeat(auto-fit, minmax(230px, 1fr))" }}>
                {optCandidates.map((cand) => {
                  const isChecked = cand.enabled !== false;
                  const target = cand.target_id ?? cand.node_id;
                  return (
                    <label
                      key={cand.id}
                      style={{
                        display: "flex",
                        alignItems: "flex-start",
                        gap: "0.5rem",
                        border: `1px solid ${isChecked ? "#00a67d" : "#2c3135"}`,
                        borderRadius: "8px",
                        padding: "0.65rem",
                        background: "#14171a",
                        cursor: "pointer",
                      }}
                    >
                      <input type="checkbox" checked={isChecked} onChange={() => toggleCandidate(cand.id)} style={{ marginTop: "0.2rem" }} />
                      <div>
                        <div style={{ fontWeight: 700, fontSize: "0.88rem" }}>{cand.id}{cand.name ? ` — ${cand.name}` : ""}</div>
                        <div style={{ fontSize: "0.8rem", opacity: 0.8 }}>
                          Cost: <strong>{cand.cost ?? 0}</strong>{target ? ` · Target: ${target}` : ""}
                        </div>
                      </div>
                    </label>
                  );
                })}
              </div>
            )}
          </div>
        )}

        <details style={{ marginBottom: "0.75rem" }}>
          <summary style={{ cursor: "pointer", fontSize: "0.85rem", fontWeight: 600 }}>Advanced / Raw Optimization JSON</summary>
          <div style={{ marginTop: "0.5rem" }}>
            <JsonEditor inputKey="optimization" label="optimization (budget + candidates)" rows={10} />
          </div>
        </details>

        <ErrorPanel error={optRun.error} testId="optimization-error-panel" />
        {opt && (
          <div data-testid="optimization-result">
            <ResultLabel label={opt.label} />
            <p className="muted">{opt.objective}. Tie-break: {opt.tie_break}. {opt.disclaimer}</p>
            <Kpis
              items={[
                { label: "Status", value: opt.status, testId: "kpi-opt-status" },
                { label: "Selected", value: opt.selected.map((s) => String(s.id)).join(", ") || "none", testId: "kpi-opt-selected" },
                { label: "Total cost / budget", value: `${opt.total_cost} / ${opt.budget}`, testId: "kpi-opt-cost" },
                { label: "Budget remaining", value: opt.budget_remaining, testId: "kpi-opt-remaining" },
                { label: "Loss baseline → optimized", value: `${opt.baseline.metrics.total_service_loss} → ${opt.optimized.metrics.total_service_loss}`, testId: "kpi-opt-loss" },
                { label: "Relative improvement (bp)", value: show(opt.relative_improvement_bp), testId: "kpi-opt-relative" },
                { label: "Combinations simulated / total", value: `${opt.combinations_evaluated} / ${opt.combinations_total}`, testId: "kpi-opt-evaluated" },
              ]}
            />
            <Identity items={[["optimized run_id", opt.optimized.run_id], ["baseline run_id", opt.baseline.run_id]]} />
            <Table
              testId="optimization-ranking-table"
              head={["rank", "interventions", "cost", "L_total", "failed-service steps"]}
              rows={opt.ranking.map((r) => [
                r.rank,
                r.intervention_ids.join(", ") || "(none)",
                r.total_cost,
                r.total_service_loss,
                r.failed_service_steps,
              ])}
            />
          </div>
        )}
      </Panel>
    </div>
  );
}

export function EvidencePage() {
  const { results, setResult } = useWorkspace();
  const { busy, error, run } = useRunner();

  const go = () =>
    run(
      (input) => apiPost<EvidenceResponse>("/api/v1/evidence", { ...base(input), include_sensitivity: true }),
      (r) => setResult("evidence", r),
    );

  const ev = results.evidence;
  const c = ev?.evidence.coverage;

  return (
    <div data-testid="page-evidence-sensitivity">
      <PageHeader
        eyebrow="INTERLOCK workspace"
        title="Evidence & Sensitivity"
        description="Evidence coverage of every model and scenario item (§20A). Missing evidence is not evidence of absence. Uncertainty is not quantified."
      />
      <Panel
        title="Coverage"
        testId="evidence-panel"
        actions={<RunButton onClick={go} busy={busy} label="Analyse evidence" testId="run-evidence-btn" />}
      >
        <ErrorPanel error={error} />
        {!ev && !error && <p className="muted">Not analysed yet.</p>}
        {ev && c && (
          <>
            <ResultLabel label={ev.label} />
            <Kpis
              items={[
                { label: "Subjects", value: c.total_subjects, testId: "kpi-ev-total" },
                { label: "Verified", value: c.verified, testId: "kpi-ev-verified" },
                { label: "Assumed", value: c.assumed, testId: "kpi-ev-assumed" },
                { label: "Synthetic", value: c.synthetic, testId: "kpi-ev-synthetic" },
                { label: "Conflicting", value: c.conflicting, testId: "kpi-ev-conflicting" },
                { label: "Missing", value: c.missing, testId: "kpi-ev-missing" },
                { label: "Uncertainty", value: ev.evidence.uncertainty.status, testId: "kpi-ev-uncertainty" },
              ]}
            />
            <p className="muted" data-testid="missing-evidence-note">{ev.evidence.missing_evidence_note}</p>
            <Table
              testId="evidence-subjects-table"
              head={["type", "id", "origin", "declared", "effective", "references", "gaps"]}
              rows={ev.evidence.subjects.map((s) => [
                s.subject_type,
                s.subject_id,
                s.information_origin,
                show(s.declared_status),
                s.effective_status,
                s.references.map((r) => `${r.source}: ${r.reference}`).join("; ") || "—",
                s.gaps.map((g) => g.reason).join(", ") || "—",
              ])}
            />
          </>
        )}
      </Panel>
      {ev?.sensitivity && (
        <Panel title="Deterministic sensitivity of unverified inputs" testId="sensitivity-panel">
          <Table
            testId="sensitivity-table"
            head={["type", "id", "status", "method", "loss change", "material"]}
            rows={ev.sensitivity.map((r) => [
              r.subject_type,
              r.subject_id,
              r.effective_status,
              r.method,
              show(r.loss_change),
              show(r.material),
            ])}
          />
        </Panel>
      )}
    </div>
  );
}
