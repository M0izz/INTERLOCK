import { useMemo, type KeyboardEvent } from "react";
import { formatBp } from "../../data/floodFixture";
import { clampStep, nodeStepAt, severityOf, useView, type FixtureView, type LiveProps } from "../dashboard/Fixture";

// SVG dependency graph at one step. Node colour follows operating state (green / amber / red);
// edges show whether their source currently supplies capacity. Renders the live simulation
// when `sim` is given, and the golden fixture otherwise.

const FLOOD_POS: Record<string, { x: number; y: number }> = {
  GRID: { x: 90, y: 200 },
  SUB: { x: 290, y: 120 },
  PUMP: { x: 500, y: 230 },
  WATER: { x: 710, y: 130 },
  HOSP: { x: 910, y: 215 },
};

const R = 30;
const W = 1000;
const H = 340;

interface DependencyGraphProps extends LiveProps {
  step: number;
  selectedId?: string | null;
  onSelect?: (id: string) => void;
  testId?: string;
}

/** Hand-placed positions for the flood cascade; a layered left-to-right layout for any other model. */
function layout(view: FixtureView): Record<string, { x: number; y: number }> {
  if (view.nodes.every((n) => FLOOD_POS[n.id])) return FLOOD_POS;

  const depth = new Map<string, number>(view.nodes.map((n) => [n.id, 0]));
  // Longest-path layering; bounded passes keep it safe if the edge list is not a DAG.
  for (let pass = 0; pass < view.nodes.length; pass += 1) {
    let changed = false;
    view.edges.forEach((e) => {
      const next = (depth.get(e.source) ?? 0) + 1;
      if (next > (depth.get(e.target) ?? 0)) {
        depth.set(e.target, next);
        changed = true;
      }
    });
    if (!changed) break;
  }
  const layers = new Map<number, string[]>();
  view.nodes.forEach((n) => {
    const d = depth.get(n.id) ?? 0;
    layers.set(d, [...(layers.get(d) ?? []), n.id]);
  });
  const cols = Math.max(1, layers.size);
  const pos: Record<string, { x: number; y: number }> = {};
  [...layers.keys()]
    .sort((a, b) => a - b)
    .forEach((d, col) => {
      const ids = layers.get(d) ?? [];
      ids.forEach((id, row) => {
        pos[id] = {
          x: cols === 1 ? W / 2 : 90 + (col / (cols - 1)) * (W - 180),
          y: 70 + ((row + 0.5) / ids.length) * (H - 140),
        };
      });
    });
  return pos;
}

export function DependencyGraph({ step, selectedId, onSelect, testId = "dependency-graph", sim, model, scenario }: DependencyGraphProps) {
  const view = useView({ sim, model, scenario });
  const pos = useMemo(() => layout(view), [view]);
  const t = clampStep(view, step);

  const edgePath = (a: string, b: string): string => {
    const p = pos[a];
    const q = pos[b];
    const mx = (p.x + q.x) / 2;
    return `M ${p.x + R} ${p.y} C ${mx} ${p.y}, ${mx} ${q.y}, ${q.x - R} ${q.y}`;
  };

  const onKey = (id: string) => (e: KeyboardEvent<SVGGElement>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onSelect?.(id);
    }
  };

  return (
    <div className="graph" data-testid={testId}>
      <svg viewBox={`0 0 ${W} ${H}`} className="graph__svg" role="group" aria-label={`Dependency graph at step ${t}`}>
        <defs>
          <filter id="node-glow" x="-80%" y="-80%" width="260%" height="260%">
            <feGaussianBlur stdDeviation="9" />
          </filter>
          <pattern id="graph-dots" width="24" height="24" patternUnits="userSpaceOnUse">
            <circle cx="1" cy="1" r="1" fill="#1B223C" />
          </pattern>
        </defs>
        <rect width={W} height={H} fill="url(#graph-dots)" />

        {view.edges
          .filter((e) => pos[e.source] && pos[e.target])
          .map((e) => {
            const supplying = nodeStepAt(view, e.source, t).capacity > 0;
            return (
              <g key={e.id} className="graph-edge" data-supplying={supplying} data-testid={`graph-edge-${e.id}`}>
                <path d={edgePath(e.source, e.target)} className="graph-edge__base" />
                <path d={edgePath(e.source, e.target)} className="graph-edge__flow" />
                <text x={(pos[e.source].x + pos[e.target].x) / 2} y={(pos[e.source].y + pos[e.target].y) / 2 - 12} className="graph-edge__label">
                  {e.id}
                </text>
              </g>
            );
          })}

        {view.nodes
          .filter((n) => pos[n.id])
          .map((n) => {
            const p = pos[n.id];
            const s = nodeStepAt(view, n.id, t);
            const selected = selectedId === n.id;
            const cells = Math.min(n.backup.endurance, 6);
            return (
              <g
                key={n.id}
                className="graph-node"
                data-severity={severityOf(s)}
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
                {n.backup.enabled && s.backupState !== "DISABLED" && (
                  <g className="graph-node__backup" data-backup={s.backupState}>
                    {Array.from({ length: cells }, (_, i) => (
                      <rect key={i} x={-(cells * 16 - 4) / 2 + i * 16} y={R + 10} width={12} height={4} rx={2} data-filled={i < (s.backupEndurance ?? 0)} />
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

        {view.events
          .filter((ev) => t >= ev.startStep && pos[ev.targets[0]])
          .map((ev, i) => {
            const target = pos[ev.targets[0]];
            return (
              <g
                key={ev.id}
                transform={`translate(${target.x + 34} ${target.y - 44 - i * 26})`}
                className="graph-event"
                data-active={t < ev.startStep + ev.durationSteps}
                data-testid={i === 0 ? "graph-event-marker" : `graph-event-marker-${ev.id}`}
              >
                <rect width="92" height="22" rx="11" />
                <text x="46" y="15">
                  {ev.id}
                </text>
              </g>
            );
          })}
      </svg>
    </div>
  );
}
