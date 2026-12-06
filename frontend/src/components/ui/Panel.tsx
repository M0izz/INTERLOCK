import type { ReactNode } from "react";

interface PanelProps {
  title?: string;
  eyebrow?: string;
  actions?: ReactNode;
  children: ReactNode;
  testId?: string;
  className?: string;
}

export function Panel({ title, eyebrow, actions, children, testId, className }: PanelProps) {
  return (
    <section className={className ? `panel ${className}` : "panel"} data-testid={testId}>
      {(title || actions || eyebrow) && (
        <div className="panel__header">
          <div className="panel__heading">
            {eyebrow && <span className="overline">{eyebrow}</span>}
            {title && <h2 className="panel__title">{title}</h2>}
          </div>
          {actions}
        </div>
      )}
      <div className="panel__body">{children}</div>
    </section>
  );
}
