import type { NavSection } from "../../config/navigation";
import { Panel } from "./Panel";

interface PlaceholderPanelProps {
  section: NavSection;
}

// Honest "not built yet" state: describes planned scope only. It never shows data.
export function PlaceholderPanel({ section }: PlaceholderPanelProps) {
  return (
    <Panel
      title="Planned scope"
      testId="milestone-placeholder-panel"
      actions={
        <span className="placeholder__status" data-testid="placeholder-status-badge">
          NOT BUILT YET
        </span>
      }
    >
      <p className="placeholder__notice" data-testid="placeholder-notice">
        This section is a placeholder. No engine or data endpoint for it exists yet, so nothing is
        displayed here. Content will appear only when the simulation engine produces it.
      </p>
      <div className="placeholder">
        <div>
          <h3 className="section-heading">What this section will show</h3>
          <ul className="scope-list" data-testid="placeholder-scope-list">
            {section.scope.map((item) => (
              <li key={item} className="scope-list__item">
                {item}
              </li>
            ))}
          </ul>
        </div>
        <dl className="meta-list">
          <div>
            <dt className="meta-list__term">Depends on</dt>
            {section.dependsOn.map((item) => (
              <dd key={item} className="meta-list__value">
                {item}
              </dd>
            ))}
          </div>
          <div>
            <dt className="meta-list__term">Specification</dt>
            <dd className="meta-list__value">
              <ul className="tag-list" data-testid="placeholder-spec-refs">
                {section.specRefs.map((ref) => (
                  <li key={ref} className="tag">
                    SEMANTICS.md {ref}
                  </li>
                ))}
              </ul>
            </dd>
          </div>
        </dl>
      </div>
    </Panel>
  );
}
