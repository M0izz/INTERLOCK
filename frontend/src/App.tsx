import { Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { NAV_SECTIONS } from "./config/navigation";
import NotFound from "./pages/NotFound";
import SectionPage from "./pages/SectionPage";

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        {NAV_SECTIONS.map((section) => (
          <Route key={section.id} path={section.path} element={<SectionPage section={section} />} />
        ))}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
