import type { IconName } from "../components/icons/Icon";

// One entry per workspace section. The sidebar, the router and the placeholder pages
// all read from this list, so a section is added or renamed in exactly one place.
// Descriptions state planned scope only and cite engine/SEMANTICS.md; they contain no data.
export interface NavSection {
  id: string;
  label: string;
  path: string;
  icon: IconName;
  summary: string;
  scope: string[];
  dependsOn: string[];
  specRefs: string[];
}

export const NAV_SECTIONS: NavSection[] = [
  {
    id: "overview",
    label: "Overview",
    path: "/app",
    icon: "overview",
    summary:
      "Entry point to the platform. It will summarise the active infrastructure model, scenario and most recent simulation run once those exist.",
    scope: [
      "Identity of the loaded model, scenario and engine semantics version",
      "Most recent run and its result hash",
      "Shortcuts into each workspace section",
    ],
    dependsOn: ["Simulation engine", "Model, scenario and run API endpoints"],
    specRefs: ["§1", "§2.4", "§17.3"],
  },
  {
    id: "infrastructure",
    label: "Infrastructure Model",
    path: "/app/infrastructure",
    icon: "model",
    summary:
      "Inspect the dependency graph: nodes, directed dependency edges and the rules that combine them.",
    scope: [
      "Nodes by kind: SOURCE, ASSET, SERVICE, FACILITY",
      "Edges with rule type, input group, weight and propagation delay",
      "Failure and operating thresholds per node",
      "Backup capacity, endurance and activation threshold",
      "Validation errors reported by the engine",
    ],
    dependsOn: ["Engine model schema and validation", "Model API endpoint"],
    specRefs: ["§4", "§5", "§6", "§8"],
  },
  {
    id: "scenarios",
    label: "Scenario Studio",
    path: "/app/scenarios",
    icon: "scenario",
    summary:
      "Author scenarios: the scheduled disruptions and repair actions applied to a model over a fixed horizon.",
    scope: [
      "Events with start step, duration, targets and remaining capacity",
      "Temporary versus persistent damage mode",
      "Repair actions with duration and restoration capacity",
      "Simulation horizon",
      "Engine validation before any run",
    ],
    dependsOn: ["Engine scenario schema and validation", "Scenario API endpoint"],
    specRefs: ["§9", "§10", "§3.2"],
  },
  {
    id: "simulations",
    label: "Simulation Runs",
    path: "/app/simulations",
    icon: "runs",
    summary:
      "Execute the deterministic engine and review each committed step snapshot exactly as the engine produced it.",
    scope: [
      "Per-step effective capacity and operating state of every node",
      "Backup state and remaining endurance",
      "Service loss and cumulative disruption",
      "Run hash and result hash for reproducibility",
    ],
    dependsOn: ["Simulation engine", "Run API endpoint"],
    specRefs: ["§11", "§13", "§17"],
  },
  {
    id: "causal-explorer",
    label: "Causal Explorer",
    path: "/app/causal-explorer",
    icon: "causal",
    summary:
      "Trace why each transition happened by following engine-produced causal records and their parent links.",
    scope: [
      "Causal records by step, node and transition type",
      "Parent chains back to the triggering event",
      "Dependency edges involved in each transition",
      "Explicit 'cause unresolved' state when provenance is missing",
    ],
    dependsOn: ["Engine causal provenance", "Run results API endpoint"],
    specRefs: ["§12"],
  },
  {
    id: "decision-lab",
    label: "Decision Lab",
    path: "/app/decision-lab",
    icon: "decision",
    summary:
      "Compare interventions through model-based counterfactual runs against a baseline.",
    scope: [
      "Declared interventions with cost and parameter changes",
      "Baseline versus intervention service loss (ΔL)",
      "Guarantee that only the declared change differs between runs",
    ],
    dependsOn: ["Engine intervention and counterfactual support", "Comparison API endpoint"],
    specRefs: ["§14", "§15"],
  },
  {
    id: "keystone-analysis",
    label: "Keystone Analysis",
    path: "/app/keystone-analysis",
    icon: "keystone",
    summary:
      "Rank nodes by the simulated service impact of a controlled failure injection, not by graph centrality.",
    scope: [
      "Single-node failure injections against the baseline",
      "Impact score per node from cumulative service loss",
      "Ranking by descending impact, ties by node ID",
    ],
    dependsOn: ["Engine keystone analysis", "Keystone API endpoint"],
    specRefs: ["§16"],
  },
  {
    id: "evidence-sensitivity",
    label: "Evidence & Sensitivity",
    path: "/app/evidence-sensitivity",
    icon: "evidence",
    summary:
      "Review the evidence behind model parameters and how results depend on declared assumptions.",
    scope: [
      "Evidence status of every node and edge: SYNTHETIC, ASSUMED or VERIFIED",
      "Which results rest on assumed or synthetic inputs",
      "Sensitivity of results to changed assumptions (scope still to be specified)",
    ],
    dependsOn: ["Engine model metadata", "A sensitivity specification (not yet written)"],
    specRefs: ["§2.3", "§2.4", "§4.2"],
  },
  {
    id: "reports",
    label: "Reports",
    path: "/app/reports",
    icon: "reports",
    summary:
      "Export engine results for review, always carrying the synthetic-model label and reproducibility hashes.",
    scope: [
      "Run summaries built only from engine outputs",
      "Causal explanations limited to engine-produced records",
      "Run and result hashes for independent verification",
    ],
    dependsOn: ["Completed run results", "Report API endpoint"],
    specRefs: ["§2.4", "§12.4", "§17"],
  },
];
