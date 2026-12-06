// RULES.md #8 / SEMANTICS.md §2.4: synthetic data must always be clearly labelled.
export const SYNTHETIC_LABEL = "SIMULATED — SYNTHETIC INFRASTRUCTURE MODEL";

export function SyntheticBadge() {
  return (
    <span className="synthetic-badge" data-testid="synthetic-model-badge" title={SYNTHETIC_LABEL}>
      <span className="synthetic-badge__long">{SYNTHETIC_LABEL}</span>
      <span className="synthetic-badge__short" aria-hidden="true">
        SIMULATED · SYNTHETIC
      </span>
    </span>
  );
}
