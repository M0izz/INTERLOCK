import { useCallback, useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { NAV_SECTIONS } from "../../config/navigation";
import { Header } from "./Header";
import { Sidebar } from "./Sidebar";

const COLLAPSED_KEY = "interlock.sidebar.collapsed";

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(COLLAPSED_KEY) === "true";
  } catch {
    return false;
  }
}

function titleFor(pathname: string): string {
  return NAV_SECTIONS.find((section) => section.path === pathname)?.label ?? "Page not found";
}

export function AppShell() {
  const { pathname } = useLocation();
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const pageTitle = titleFor(pathname);

  const toggleCollapsed = useCallback(() => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(COLLAPSED_KEY, String(next));
      } catch {
        // Storage unavailable: the preference simply is not remembered.
      }
      return next;
    });
  }, []);

  const closeDrawer = useCallback(() => setDrawerOpen(false), []);

  useEffect(() => {
    document.title = `${pageTitle} · INTERLOCK`;
  }, [pageTitle]);

  useEffect(() => {
    if (!drawerOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDrawerOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [drawerOpen]);

  return (
    <div
      className="app-shell"
      data-collapsed={collapsed}
      data-drawer-open={drawerOpen}
      data-testid="interlock-app-shell"
    >
      <Header pageTitle={pageTitle} drawerOpen={drawerOpen} onOpenDrawer={() => setDrawerOpen(true)} />
      <Sidebar collapsed={collapsed} onToggleCollapsed={toggleCollapsed} onCloseDrawer={closeDrawer} />
      <button
        type="button"
        className="sidebar-backdrop"
        aria-label="Close navigation"
        tabIndex={-1}
        onClick={closeDrawer}
        data-testid="sidebar-backdrop"
      />
      <main className="main" data-testid="main-content-workspace">
        <div className="main__inner">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
