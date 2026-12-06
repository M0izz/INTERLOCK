import type { KeyboardEvent } from "react";
import { EDGES, EVENT, NODES, STEPS, formatBp, severityAt, type NodeId } from "../../data/floodFixture";

// SVG dependency graph of the golden fixture at one step. Node colour follows operating
// state (green / amber / red); edges show whether their source currently supplies capacity.

const POS: Record<NodeId, { x: number; y: number }> = {
  GRID: { x: 90, y: 200 },
  SUB: { x: 290, y: 120 },
  PUMP: { x: 500, y: 230 },
  WATER: { x: 710, y: 130 },
  HOSP: { x: 910, y: 215 },
};

const R = 30;

interface DependencyGraphProps {
  step: number;
  selectedId?: NodeId | null;
  onSelect?: (id: NodeId) => void;
  testId?: string;
}

function edgePath(a: NodeId, b: NodeId): string {
  const p = POS[a];
  const q = POS[b];
  const mx = (p.x + q.x) / 2;
  return `M ${p.x + R} ${p.y} C ${mx} ${p.y}, ${mx} ${q.y}, ${q.x - R} ${q.y}`;
}

export function DependencyGraph({ step, selectedId, onSelect, testId = "dependency-graph" }: DependencyGraphProps) {
  const snap = STEPS[step];
  const backup = snap.pumpBackup;
  const floodActive = step >= EVENT.startStep && step < EVENT.startStep + EVENT.durationSteps;

  const onKey = (id: NodeId) => (e: KeyboardEvent<SVGGElement>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onSelect?.(id);
    }
  };

  return (
    <div className="graph" data-testid={testId}>
      <svg viewBox="0 0 1000 340" className="graph__svg" role="group" aria-label={`Dependency graph at step ${step}`}>
        <defs>
          <filter id="node-glow" x="-80%" y="-80%" width="260%" height="260%">
            <feGaussianBlur stdDeviation="9" />
          </filter>
          <pattern id="graph-dots" width="24" height="24" patternUnits="userSpaceOnUse">
            <circle cx="1" cy="1" r="1" fill="#1B223C" />
          </pattern>
        </defs>
        <rect width="1000" height="340" fill="url(#graph-dots)" />

        {EDGES.map((e) => {
          const supplying = snap.nodes[e.source].capacity > 0;
          return (
            <g key={e.id} className="graph-edge" data-supplying={supplying} data-testid={`graph-edge-${e.id}`}>
              <path d={edgePath(e.source, e.target)} className="graph-edge__base" />
              <path d={edgePath(e.source, e.target)} className="graph-edge__flow" />
              <text
                x={(POS[e.source].x + POS[e.target].x) / 2}
                y={(POS[e.source].y + POS[e.target].y) / 2 - 12}
                className="graph-edge__label"
              >
                {e.id}
              </text>
            </g>
          );
        })}

        {NODES.map((n) => {
          const p = POS[n.id];
          const s = snap.nodes[n.id];
          const sev = severityAt(n.id, step);
          const selected = selectedId === n.id;
          return (
            <g
              key={n.id}
              className="graph-node"
              data-severity={sev}
              data-selected={selected}
              transform={`translate(${p.x} ${p.y})`}
              role={onSelect ? "button" : undefined}
              tabIndex={onSelect ? 0 : undefined}
              aria-pressed={onSelect ? selected : undefined}
              aria-label={`${n.name}: ${formatBp(s.capacity)} bp, ${s.state}`}
              onClick={onSelect ? () => onSelect(n.id) : undefined}
              onKeyDown={onSelect ? onKey(n.id) : undefined}
              data-testid={`graph-node-${n.id}`}
            >
              <circle r={R + 6} className="graph-node__halo" filter="url(#node-glow)" />
              <circle r={R + 9} className="graph-node__select" />
              <circle r={R} className="graph-node__body" />
              <circle r={R} className="graph-node__ring" />
              {n.id === "PUMP" && backup.state !== "DISABLED" && (
                <g className="graph-node__backup" data-backup={backup.state}>
                  {[0, 1].map((i) => (
                    <rect key={i} x={-14 + i * 16} y={R + 10} width={12} height={4} rx={2} data-filled={i < backup.endurance} />
                  ))}
                </g>
              )}
              <text className="graph-node__id" y={4}>
                {n.id}
              </text>
              <text className="graph-node__name" y={-R - 14}>
                {n.name}
              </text>
              <text className="graph-node__value" y={R + 32}>
                {formatBp(s.capacity)} bp
              </text>
            </g>
          );
        })}

        {step >= EVENT.startStep && (
          <g transform={`translate(${POS.SUB.x + 34} ${POS.SUB.y - 44})`} className="graph-event" data-active={floodActive} data-testid="graph-event-marker">
            <rect width="92" height="22" rx="11" />
            <text x="46" y="15">
              {EVENT.id}
            </text>
          </g>
        )}
      </svg>
    </div>
  );
}
