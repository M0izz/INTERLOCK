import type { ReactNode } from "react";
import { Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { NAV_SECTIONS } from "./config/navigation";
import { CausalExplorerPage, InfrastructureModelPage, ScenarioStudioPage, SimulationRunsPage } from "./pages/FixturePages";
import Landing from "./pages/Landing";
import NotFound from "./pages/NotFound";
import Overview from "./pages/Overview";
import SectionPage from "./pages/SectionPage";

// Sections with fixture-backed content; the rest keep their honest placeholder page.
const SECTION_PAGES: Record<string, ReactNode> = {
  overview: <Overview />,
  infrastructure: <InfrastructureModelPage />,
  scenarios: <ScenarioStudioPage />,
  simulations: <SimulationRunsPage />,
  "causal-explorer": <CausalExplorerPage />,
};

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route element={<AppShell />}>
        {NAV_SECTIONS.map((section) => (
          <Route key={section.id} path={section.path} element={SECTION_PAGES[section.id] ?? <SectionPage section={section} />} />
        ))}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
