import type { ComponentType } from "react";
import { Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { NAV_SECTIONS } from "./config/navigation";
import Landing from "./pages/Landing";
import NotFound from "./pages/NotFound";
import SectionPage from "./pages/SectionPage";
import OverviewPage from "./pages/OverviewPage";
import { InfrastructurePage, ScenariosPage } from "./pages/InputPages";
import { CausalExplorerPage, SimulationsPage } from "./pages/SimulationPages";
import { DecisionLabPage, EvidencePage, KeystonePage } from "./pages/AnalysisPages";
import ReportsPage from "./pages/ReportsPage";
import { WorkspaceProvider } from "./state/Workspace";

// Sections backed by the engine API; any other section keeps its placeholder page.
const PAGES: Record<string, ComponentType> = {
  overview: OverviewPage,
  infrastructure: InfrastructurePage,
  scenarios: ScenariosPage,
  simulations: SimulationsPage,
  "causal-explorer": CausalExplorerPage,
  "decision-lab": DecisionLabPage,
  "keystone-analysis": KeystonePage,
  "evidence-sensitivity": EvidencePage,
  reports : ReportsPage,
};

export default function App() {
  return (
    <WorkspaceProvider>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route element={<AppShell />}>
          {NAV_SECTIONS.map((section) => {
            const Page = PAGES[section.id];
            return <Route key={section.id} path={section.path} element={Page ? <Page /> : <SectionPage section={section} />} />;
          })}
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </WorkspaceProvider>
  );
}
