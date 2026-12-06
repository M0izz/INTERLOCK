import type { ReactNode } from "react";

interface PageHeaderProps {
  eyebrow?: string;
  title: string;
  description?: ReactNode;
}

export function PageHeader({ eyebrow, title, description }: PageHeaderProps) {
  return (
    <header className="page-header" data-testid="page-header">
      {eyebrow && <span className="page-header__eyebrow">{eyebrow}</span>}
      <h1 className="page-header__title" data-testid="page-title">
        {title}
      </h1>
      {description && (
        <p className="page-header__description" data-testid="page-description">
          {description}
        </p>
      )}
    </header>
  );
}
