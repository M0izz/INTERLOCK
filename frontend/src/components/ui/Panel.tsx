import type { ReactNode } from "react";

interface PanelProps {
  title?: string;
  actions?: ReactNode;
  children: ReactNode;
  testId?: string;
}

export function Panel({ title, actions, children, testId }: PanelProps) {
  return (
    <section className="panel" data-testid={testId}>
      {(title || actions) && (
        <div className="panel__header">
          {title && <h2 className="panel__title">{title}</h2>}
          {actions}
        </div>
      )}
      <div className="panel__body">{children}</div>
    </section>
  );
}
