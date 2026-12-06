import { Link } from "react-router-dom";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";

export default function NotFound() {
  return (
    <div data-testid="page-not-found">
      <PageHeader eyebrow="Error 404" title="Page not found" description="This address does not match any INTERLOCK section." />
      <Panel>
        <Link to="/app" className="text-link" data-testid="not-found-home-link">
          Go to Overview
        </Link>
      </Panel>
    </div>
  );
}
