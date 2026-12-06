// Golden flood fixture, transcribed from engine/SEMANTICS.md §18 (v1.1).
// These are the specification's hand-computed reference values, NOT engine output.
// Nothing here is calculated: every number is copied from §18.1–§18.7.

export const FIXTURE_LABEL = "Reference fixture — hand-computed, not engine output";
export const FIXTURE_SOURCE = "SEMANTICS.md §18 · golden flood cascade";

export type NodeId = "GRID" | "SUB" | "PUMP" | "WATER" | "HOSP";
export type OpState = "OPERATIONAL" | "DEGRADED" | "FAILED";
export type BackupState = "DISABLED" | "STANDBY" | "ACTIVE" | "EXHAUSTED";
export type Severity = "healthy" | "warning" | "critical";

export interface FixtureNode {
  id: NodeId;
  name: string;
  kind: "SOURCE" | "ASSET" | "SERVICE" | "FACILITY";
  nominal: number;
  initial: number;
  failureThreshold: number;
  operatingThreshold: number;
  serviceWeight: number;
  backup: { enabled: boolean; capacity: number; endurance: number; threshold: number };
  repairable: boolean;
  evidence: "SYNTHETIC";
}

export interface FixtureEdge {
  id: string;
  source: NodeId;
  target: NodeId;
  rule: "CAPACITY_RATIO";
  group: string;
  weight: number;
  required: number;
  delay: number;
  evidence: "SYNTHETIC";
}

export interface NodeStep {
  capacity: number;
  state: OpState;
  /** Dependency capacity D (nodes without inbound edges have D = 10000, §6). */
  dependency: number;
}

export interface FixtureStep {
  t: number;
  nodes: Record<NodeId, NodeStep>;
  pumpBackup: { state: BackupState; endurance: number; rule: string | null };
  /** L(t) in weight·bp; null at t = 0 (not counted, §13.3). */
  loss: number | null;
  cumulative: number | null;
  failedServices: number;
  note: string;
}

export interface CausalRecord {
  order: number;
  id: string;
  step: number;
  nodeId: NodeId;
  type: string;
  ruleType: string | null;
  change: string;
  parents: string[];
  edges: string[];
  triggeringEvents: string[];
  code: string;
}

const node = (
  id: NodeId,
  name: string,
  kind: FixtureNode["kind"],
  failureThreshold: number,
  serviceWeight: number,
  backup: FixtureNode["backup"] = { enabled: false, capacity: 0, endurance: 0, threshold: 0 },
): FixtureNode => ({
  id,
  name,
  kind,
  nominal: 10000,
  initial: 10000,
  failureThreshold,
  operatingThreshold: 8000,
  serviceWeight,
  backup,
  repairable: true,
  evidence: "SYNTHETIC",
});

export const NODES: FixtureNode[] = [
  node("GRID", "Grid supply", "SOURCE", 1000, 0),
  node("SUB", "Substation", "ASSET", 1000, 0),
  node("PUMP", "Water pump", "ASSET", 1000, 0, { enabled: true, capacity: 10000, endurance: 2, threshold: 10000 }),
  node("WATER", "Water service", "SERVICE", 2000, 1),
  node("HOSP", "Hospital service", "FACILITY", 3000, 2),
];

const edge = (id: string, source: NodeId, target: NodeId): FixtureEdge => ({
  id,
  source,
  target,
  rule: "CAPACITY_RATIO",
  group: "G1",
  weight: 1,
  required: 10000,
  delay: 0,
  evidence: "SYNTHETIC",
});

export const EDGES: FixtureEdge[] = [
  edge("E1", "GRID", "SUB"),
  edge("E2", "SUB", "PUMP"),
  edge("E3", "PUMP", "WATER"),
  edge("E4", "WATER", "HOSP"),
];

export const EVENT = {
  id: "FLOOD-01",
  type: "FLOOD",
  startStep: 1,
  durationSteps: 1,
  targets: ["SUB"] as NodeId[],
  remainingCapacity: 0,
  mode: "PERSISTENT",
};

export const CONFIG = { horizon: 4, interventions: 0, repairActions: 0 };

const OK: NodeStep = { capacity: 10000, state: "OPERATIONAL", dependency: 10000 };
const DOWN = (dependency: number): NodeStep => ({ capacity: 0, state: "FAILED", dependency });
const GRID_STEP: NodeStep = { capacity: 10000, state: "OPERATIONAL", dependency: 10000 };

export const STEPS: FixtureStep[] = [
  {
    t: 0,
    nodes: { GRID: GRID_STEP, SUB: OK, PUMP: OK, WATER: OK, HOSP: OK },
    pumpBackup: { state: "STANDBY", endurance: 2, rule: null },
    loss: null,
    cumulative: null,
    failedServices: 0,
    note: "Declared initial state. All nodes operational.",
  },
  {
    t: 1,
    nodes: {
      GRID: GRID_STEP,
      SUB: DOWN(10000),
      PUMP: { capacity: 10000, state: "OPERATIONAL", dependency: 0 },
      WATER: OK,
      HOSP: OK,
    },
    pumpBackup: { state: "ACTIVE", endurance: 1, rule: "Rule 5" },
    loss: 0,
    cumulative: 0,
    failedServices: 0,
    note: "FLOOD-01 destroys SUB. PUMP backup activates and holds the pump at full capacity.",
  },
  {
    t: 2,
    nodes: {
      GRID: GRID_STEP,
      SUB: DOWN(10000),
      PUMP: { capacity: 10000, state: "OPERATIONAL", dependency: 0 },
      WATER: OK,
      HOSP: OK,
    },
    pumpBackup: { state: "ACTIVE", endurance: 0, rule: "Rule 6" },
    loss: 0,
    cumulative: 0,
    failedServices: 0,
    note: "Flood window ends, damage persists. Backup consumes its last endurance unit.",
  },
  {
    t: 3,
    nodes: { GRID: GRID_STEP, SUB: DOWN(10000), PUMP: DOWN(0), WATER: DOWN(0), HOSP: DOWN(0) },
    pumpBackup: { state: "EXHAUSTED", endurance: 0, rule: "Rule 7" },
    loss: 30000,
    cumulative: 30000,
    failedServices: 2,
    note: "Backup exhausted. Zero-delay cascade fails PUMP, WATER and HOSP in the same step.",
  },
  {
    t: 4,
    nodes: { GRID: GRID_STEP, SUB: DOWN(10000), PUMP: DOWN(0), WATER: DOWN(0), HOSP: DOWN(0) },
    pumpBackup: { state: "EXHAUSTED", endurance: 0, rule: "Rule 2" },
    loss: 30000,
    cumulative: 60000,
    failedServices: 2,
    note: "No repair scheduled. Affected nodes remain failed.",
  },
];

const rec = (
  order: number,
  id: string,
  type: string,
  change: string,
  parents: string[],
  edges: string[],
  code: string,
  triggeringEvents: string[] = [],
): CausalRecord => {
  const [, step, nodeId] = id.split("-");
  return {
    order,
    id,
    step: Number(step),
    nodeId: nodeId as NodeId,
    type,
    ruleType: order === 1 ? null : "CAPACITY_RATIO",
    change,
    parents,
    edges,
    triggeringEvents,
    code,
  };
};

// §18.7, in execution order.
export const RECORDS: CausalRecord[] = [
  rec(1, "R-1-SUB-1", "EVENT_DAMAGE", "Damage level 10000→0 · base 10000→0 · PERSISTENT", [], [], "EVENT_PERSISTENT_DAMAGE", ["FLOOD-01"]),
  rec(2, "R-1-SUB-2", "CAPACITY_STATE_CHANGE", "10000→0 · OPERATIONAL→FAILED", ["R-1-SUB-1"], [], "CAPACITY_STATE_CHANGED"),
  rec(3, "R-1-PUMP-1", "DEPENDENCY_CHANGE", "D 10000→0", ["R-1-SUB-2"], ["E2"], "UPSTREAM_CAPACITY_CHANGED"),
  rec(4, "R-1-PUMP-2", "BACKUP_ACTIVATED", "STANDBY→ACTIVE · endurance 2→1", ["R-1-PUMP-1"], ["E2"], "BACKUP_ACTIVATED"),
  rec(5, "R-2-PUMP-1", "BACKUP_CONTINUED", "ACTIVE→ACTIVE · endurance 1→0", ["R-1-PUMP-2"], ["E2"], "BACKUP_CONTINUED"),
  rec(6, "R-3-PUMP-1", "BACKUP_EXHAUSTED", "ACTIVE→EXHAUSTED · endurance 0→0", ["R-2-PUMP-1"], ["E2"], "BACKUP_EXHAUSTED"),
  rec(7, "R-3-PUMP-2", "CAPACITY_STATE_CHANGE", "10000→0 · OPERATIONAL→FAILED", ["R-1-PUMP-1", "R-3-PUMP-1"], ["E2"], "CAPACITY_STATE_CHANGED"),
  rec(8, "R-3-WATER-1", "DEPENDENCY_CHANGE", "D 10000→0", ["R-3-PUMP-2"], ["E3"], "UPSTREAM_CAPACITY_CHANGED"),
  rec(9, "R-3-WATER-2", "CAPACITY_STATE_CHANGE", "10000→0 · OPERATIONAL→FAILED", ["R-3-WATER-1"], ["E3"], "CAPACITY_STATE_CHANGED"),
  rec(10, "R-3-HOSP-1", "DEPENDENCY_CHANGE", "D 10000→0", ["R-3-WATER-2"], ["E4"], "UPSTREAM_CAPACITY_CHANGED"),
  rec(11, "R-3-HOSP-2", "CAPACITY_STATE_CHANGE", "10000→0 · OPERATIONAL→FAILED", ["R-3-HOSP-1"], ["E4"], "CAPACITY_STATE_CHANGED"),
];

// ---- Presentation helpers (display mapping only; no simulation logic) ----

export const nodeById = (id: NodeId): FixtureNode => NODES.find((n) => n.id === id)!;

/** Colour severity: FAILED → critical; DEGRADED or running on backup → warning; else healthy. */
export function severityAt(id: NodeId, t: number): Severity {
  const step = STEPS[t];
  const s = step.nodes[id];
  if (s.state === "FAILED") return "critical";
  if (s.state === "DEGRADED") return "warning";
  if (id === "PUMP" && step.pumpBackup.state === "ACTIVE") return "warning";
  return "healthy";
}

export const recordsUpTo = (t: number): CausalRecord[] => RECORDS.filter((r) => r.step <= t);

/** All ancestors of a record, following parent_record_ids. */
export function ancestorsOf(id: string): Set<string> {
  const out = new Set<string>();
  const visit = (rid: string) => {
    const r = RECORDS.find((x) => x.id === rid);
    r?.parents.forEach((p) => {
      if (!out.has(p)) {
        out.add(p);
        visit(p);
      }
    });
  };
  visit(id);
  return out;
}

export const formatBp = (bp: number): string => bp.toLocaleString("en-US");
export const percent = (bp: number): string => `${bp / 100}%`;
