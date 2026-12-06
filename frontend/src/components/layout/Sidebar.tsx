import { NavLink } from "react-router-dom";
import { NAV_SECTIONS } from "../../config/navigation";
import { Icon } from "../icons/Icon";

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapsed: () => void;
  onCloseDrawer: () => void;
}

export function Sidebar({ collapsed, onToggleCollapsed, onCloseDrawer }: SidebarProps) {
  return (
    <aside className="sidebar" id="app-sidebar" data-testid="interlock-sidebar" aria-label="Workspace sections">
      <div className="sidebar__top">
        <span className="sidebar__section-label">Workspace</span>
        <button
          type="button"
          className="icon-button sidebar__collapse-button"
          onClick={onToggleCollapsed}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-expanded={!collapsed}
          aria-controls="app-sidebar"
          data-testid="sidebar-toggle-btn"
        >
          <span className="sidebar__collapse-icon">
            <Icon name="collapse" />
          </span>
        </button>
        <button
          type="button"
          className="icon-button sidebar__close-button"
          onClick={onCloseDrawer}
          aria-label="Close navigation"
          data-testid="sidebar-close-btn"
        >
          <Icon name="close" />
        </button>
      </div>
      <nav className="sidebar__nav">
        <ul className="sidebar__list">
          {NAV_SECTIONS.map((section) => (
            <li key={section.id}>
              <NavLink
                to={section.path}
                end={section.path === "/app"}
                className="nav-item"
                onClick={onCloseDrawer}
                title={collapsed ? section.label : undefined}
                aria-label={collapsed ? section.label : undefined}
                data-testid={`nav-item-${section.id}`}
              >
                <span className="nav-item__icon">
                  <Icon name={section.icon} />
                </span>
                <span className="nav-item__label">{section.label}</span>
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <div className="sidebar__footer" data-testid="sidebar-footer">
        Engine semantics: SEMANTICS.md
      </div>
    </aside>
  );
}
