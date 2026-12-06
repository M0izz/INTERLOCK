import { Link } from "react-router-dom";
import { BrandMark, Icon } from "../components/icons/Icon";
import { TopologyCanvas } from "../components/topology/TopologyCanvas";
import { StatusPill } from "../components/ui/StatusPill";
import { SYNTHETIC_LABEL } from "../components/ui/SyntheticBadge";
import { useApiHealth } from "../hooks/useApiHealth";
import { useEffect } from "react";

const SEMANTICS_URL = "https://github.com/M0izz/INTERLOCK/blob/main/engine/SEMANTICS.md";

export default function Landing() {
  const health = useApiHealth();

  useEffect(() => {
    document.title = "INTERLOCK · Infrastructure intelligence";
  }, []);

  return (
    <div className="landing" data-testid="landing-page">
      <TopologyCanvas />
      <div className="landing__shade" aria-hidden="true" />

      <nav className="landing__nav" aria-label="Primary" data-testid="landing-nav">
        <Link to="/" className="landing__brand" data-testid="landing-brand-link">
          <BrandMark size={22} />
          <span>INTERLOCK</span>
        </Link>
        <div className="landing__nav-right">
          <a href={SEMANTICS_URL} target="_blank" rel="noreferrer" className="landing__nav-link" data-testid="landing-semantics-link">
            Semantics
          </a>
          <StatusPill state={health} />
          <Link to="/app" className="btn btn--ghost btn--sm" data-testid="landing-nav-enter-btn">
            Enter
          </Link>
        </div>
      </nav>

      <main className="landing__hero">
        <p className="overline landing__overline">Infrastructure intelligence · deterministic simulation</p>
        <h1 className="landing__title" data-testid="landing-title">
          See how failure
          <br />
          travels through infrastructure.
        </h1>
        <p className="landing__lede">
          INTERLOCK models dependent infrastructure as a directed graph and traces every cascade — capacity, backup
          endurance and causal provenance — step by step, with integer-exact, reproducible results.
        </p>
        <div className="landing__actions">
          <Link to="/app" className="btn btn--primary btn--lg" data-testid="enter-interlock-btn">
            Enter INTERLOCK
            <Icon name="arrow" size={16} />
          </Link>
          <Link to="/app/causal-explorer" className="btn btn--outline btn--lg" data-testid="landing-explore-cascade-btn">
            Explore the reference cascade
          </Link>
        </div>
      </main>

      <footer className="landing__footer">
        <span className="landing__hint" data-testid="landing-drag-hint">
          <span className="landing__hint-dot" aria-hidden="true" />
          Drag to rotate the topology
        </span>
        <span className="landing__label" data-testid="landing-synthetic-label">
          {SYNTHETIC_LABEL}
        </span>
        <span className="landing__rules">AND · OR · WEIGHTED · THRESHOLD · CAPACITY_RATIO</span>
      </footer>
    </div>
  );
}
