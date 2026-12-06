import { Link } from "react-router-dom";
import { useApiHealth } from "../../hooks/useApiHealth";
import { BrandMark, Icon } from "../icons/Icon";
import { StatusPill } from "../ui/StatusPill";
import { SyntheticBadge } from "../ui/SyntheticBadge";

interface HeaderProps {
  pageTitle: string;
  drawerOpen: boolean;
  onOpenDrawer: () => void;
}

export function Header({ pageTitle, drawerOpen, onOpenDrawer }: HeaderProps) {
  const health = useApiHealth();

  return (
    <header className="header" data-testid="interlock-header">
      <button
        type="button"
        className="icon-button header__menu-button"
        onClick={onOpenDrawer}
        aria-label="Open navigation"
        aria-expanded={drawerOpen}
        aria-controls="app-sidebar"
        data-testid="mobile-menu-toggle-btn"
      >
        <Icon name="menu" />
      </button>
      <Link to="/" className="header__brand" aria-label="INTERLOCK home" data-testid="header-brand-link">
        <BrandMark />
        <span className="header__brand-name">INTERLOCK</span>
      </Link>
      <span className="header__divider" aria-hidden="true" />
      <span className="header__title" data-testid="header-page-title">
        {pageTitle}
      </span>
      <div className="header__status" data-testid="header-status-area">
        <SyntheticBadge />
        <StatusPill state={health} />
      </div>
    </header>
  );
}
