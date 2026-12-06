import type { NavSection } from "../config/navigation";
import { PageHeader } from "../components/ui/PageHeader";
import { PlaceholderPanel } from "../components/ui/PlaceholderPanel";

interface SectionPageProps {
  section: NavSection;
}

// Placeholder page for a workspace section. Real content replaces the panel in later milestones.
export default function SectionPage({ section }: SectionPageProps) {
  return (
    <div data-testid={`page-${section.id}`}>
      <PageHeader eyebrow="INTERLOCK workspace" title={section.label} description={section.summary} />
      <PlaceholderPanel section={section} />
    </div>
  );
}
