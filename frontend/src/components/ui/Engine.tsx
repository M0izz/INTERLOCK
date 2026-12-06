import type { ReactNode } from "react";
import type { ApiError } from "../../lib/api";
import { useWorkspace, type InputKey } from "../../state/Workspace";
import { SYNTHETIC_LABEL } from "./SyntheticBadge";

export function JsonEditor({ inputKey, label, rows = 16 }: { inputKey: InputKey; label: string; rows?: number }) {
  const { texts, setText } = useWorkspace();
  return (
    <label className="json-editor">
      <span className="json-editor__label">{label}</span>
      <textarea
        className="json-editor__input"
        rows={rows}
        spellCheck={false}
        value={texts[inputKey]}
        onChange={(e) => setText(inputKey, e.target.value)}
        data-testid={`json-editor-${inputKey}`}
      />
    </label>
  );
}

export function RunButton({ onClick, busy, label, testId }: { onClick: () => void; busy: boolean; label: string; testId: string }) {
  return (
    <button type="button" className="button" onClick={onClick} disabled={busy} data-testid={testId}>
      {busy ? "Running…" : label}
    </button>
  );
}

export function ErrorPanel({ error, testId = "api-error-panel" }: { error: ApiError | null; testId?: string }) {
  if (!error) return null;
  return (
    <div className="error-panel" role="alert" data-testid={testId}>
      <p className="error-panel__title">
        <span className="error-panel__code" data-testid="api-error-code">{error.code}</span>
        {error.status > 0 && <span className="error-panel__status">HTTP {error.status}</span>}
      </p>
      <p className="error-panel__message" data-testid="api-error-message">{error.message}</p>
      {error.details.length > 0 && (
        <ul className="error-panel__details" data-testid="api-error-details">
          {error.details.map((d, i) => (
            <li key={i}>
              <code>{d.path ?? d.loc?.join(".") ?? ""}</code> <strong>{d.code ?? d.type}</strong> {d.message ?? d.msg}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function ResultLabel({ label }: { label: string }) {
  return (
    <p className="result-label" data-testid="result-synthetic-label" data-matches={label === SYNTHETIC_LABEL}>
      {label}
    </p>
  );
}

export function Identity({ items }: { items: [string, string][] }) {
  return (
    <dl className="identity" data-testid="run-identity">
      {items.map(([k, v]) => (
        <div key={k} className="identity__row">
          <dt>{k}</dt>
          <dd><code title={v}>{v}</code></dd>
        </div>
      ))}
    </dl>
  );
}

export function Kpis({ items }: { items: { label: string; value: ReactNode; testId: string }[] }) {
  return (
    <div className="kpis">
      {items.map((it) => (
        <div key={it.testId} className="kpi" data-testid={it.testId}>
          <span className="kpi__label">{it.label}</span>
          <span className="kpi__value">{it.value}</span>
        </div>
      ))}
    </div>
  );
}

export function Table({ head, rows, testId }: { head: string[]; rows: ReactNode[][]; testId: string }) {
  return (
    <div className="table-wrap">
      <table className="data-table" data-testid={testId}>
        <thead>
          <tr>{head.map((h) => <th key={h}>{h}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export const show = (v: number | string | null | boolean) => (v === null ? "—" : String(v));
