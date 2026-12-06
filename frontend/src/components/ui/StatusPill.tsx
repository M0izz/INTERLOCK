import type { ApiHealthState } from "../../hooks/useApiHealth";

const LABELS: Record<ApiHealthState, string> = {
  checking: "Checking API…",
  online: "API online",
  degraded: "Engine unavailable",
  unreachable: "API unreachable",
};

interface StatusPillProps {
  state: ApiHealthState;
}

export function StatusPill({ state }: StatusPillProps) {
  return (
    <span
      className="status-pill"
      data-state={state}
      data-testid="api-health-status-pill"
      role="status"
      aria-live="polite"
      title={`Backend health check (GET /api/health): ${LABELS[state]}`}
    >
      <span className="status-pill__dot" aria-hidden="true" />
      <span className="status-pill__label">{LABELS[state]}</span>
    </span>
  );
}
