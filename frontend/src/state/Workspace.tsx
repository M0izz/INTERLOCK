import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { ApiError, apiGet, apiPost } from "../lib/api";
import type {
  CounterfactualReport,
  EvidenceResponse,
  ExampleResponse,
  KeystoneReport,
  OptimizationReport,
  SimulationResponse,
} from "../lib/types";

export type InputKey = "model" | "scenario" | "evidence" | "counterfactuals" | "optimization";

export class InputParseError extends Error {
  constructor(public readonly inputKey: InputKey, message: string) {
    super(`Invalid JSON in ${inputKey}: ${message}`);
    this.name = "InputParseError";
  }
}

export function parseInput(texts: Record<InputKey, string>, key: InputKey): unknown {
  try {
    return JSON.parse(texts[key]);
  } catch (err) {
    throw new InputParseError(key, err instanceof Error ? err.message : String(err));
  }
}

export interface Results {
  simulation?: SimulationResponse;
  keystone?: KeystoneReport;
  counterfactuals?: CounterfactualReport;
  optimization?: OptimizationReport;
  evidence?: EvidenceResponse;
}

interface WorkspaceValue {
  texts: Record<InputKey, string>;
  setText: (key: InputKey, value: string) => void;
  results: Results;
  setResult: <K extends keyof Results>(key: K, value: Results[K]) => void;
  exampleState: "loading" | "loaded" | "failed";
  exampleError: string | null;
  loadExample: () => void;
  reloadExample: () => void;
}

const STORAGE_KEY = "interlock.workspace.inputs.v1";
const EMPTY: Record<InputKey, string> = { model: "", scenario: "", evidence: "", counterfactuals: "", optimization: "" };

function storedTexts(): Record<InputKey, string> | null {
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = { ...EMPTY, ...(JSON.parse(raw) as Partial<Record<InputKey, string>>) };
    return parsed.model.trim() === "" ? null : parsed;
  } catch {
    return null;
  }
}

const WorkspaceContext = createContext<WorkspaceValue | null>(null);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [initial] = useState(storedTexts);
  const [texts, setTexts] = useState<Record<InputKey, string>>(() => initial ?? EMPTY);
  const [results, setResults] = useState<Results>({});
  const [exampleState, setExampleState] = useState<WorkspaceValue["exampleState"]>(initial ? "loaded" : "loading");
  const [exampleError, setExampleError] = useState<string | null>(null);

  const runAll = useCallback(
    (model: unknown, scenario: unknown, evidence: unknown, counterfactuals: unknown, optimization: unknown) => {
      const optObj = (optimization ?? {}) as { budget?: unknown; candidates?: unknown };
      Promise.allSettled([
        apiPost<SimulationResponse>("/api/v1/simulations", { model, scenario, evidence }),
        apiPost<KeystoneReport>("/api/v1/keystone", { model, scenario, evidence }),
        apiPost<EvidenceResponse>("/api/v1/evidence", { model, scenario, evidence, include_sensitivity: true }),
        apiPost<CounterfactualReport>("/api/v1/counterfactuals", { model, scenario, evidence, counterfactuals }),
        apiPost<OptimizationReport>("/api/v1/optimizations", {
          model,
          scenario,
          evidence,
          budget: optObj.budget,
          candidates: optObj.candidates,
        }),
      ]).then(([sim, key, ev, cf, opt]) => {
        setResults({
          simulation: sim.status === "fulfilled" ? sim.value : undefined,
          keystone: key.status === "fulfilled" ? key.value : undefined,
          evidence: ev.status === "fulfilled" ? ev.value : undefined,
          counterfactuals: cf.status === "fulfilled" ? cf.value : undefined,
          optimization: opt.status === "fulfilled" ? opt.value : undefined,
        });
      });
    },
    [],
  );

  const loadExample = useCallback(() => {
    setExampleState("loading");
    apiGet<ExampleResponse>("/api/v1/examples/flood-cascade")
      .then((ex) => {
        const fmt = (v: unknown) => JSON.stringify(v, null, 2);
        setTexts({
          model: fmt(ex.model),
          scenario: fmt(ex.scenario),
          evidence: fmt(ex.evidence),
          counterfactuals: fmt(ex.counterfactuals),
          optimization: fmt(ex.optimization),
        });
        setResults({});
        setExampleState("loaded");
        setExampleError(null);
        runAll(ex.model, ex.scenario, ex.evidence, ex.counterfactuals, ex.optimization);
      })
      .catch((err: unknown) => {
        setExampleState("failed");
        setExampleError(err instanceof ApiError ? `${err.code}: ${err.message}` : String(err));
      });
  }, [runAll]);

  useEffect(() => {
    if (!initial) {
      loadExample();
      return;
    }
    try {
      runAll(
        JSON.parse(initial.model),
        JSON.parse(initial.scenario),
        JSON.parse(initial.evidence),
        JSON.parse(initial.counterfactuals),
        JSON.parse(initial.optimization),
      );
    } catch {
      loadExample();
    }
  }, [initial, loadExample, runAll]);

  useEffect(() => {
    if (exampleState !== "loaded" || texts.model.trim() === "") return;
    try {
      window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(texts));
    } catch {
      /* storage unavailable: editors still work for this page view */
    }
  }, [texts, exampleState]);

  const setText = useCallback((key: InputKey, value: string) => {
    setTexts((prev) => ({ ...prev, [key]: value }));
  }, []);

  const setResult = useCallback(<K extends keyof Results>(key: K, value: Results[K]) => {
    setResults((prev) => ({ ...prev, [key]: value }));
  }, []);

  return (
    <WorkspaceContext.Provider
      value={{ texts, setText, results, setResult, exampleState, exampleError, loadExample, reloadExample: loadExample }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace(): WorkspaceValue {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error("useWorkspace must be used inside WorkspaceProvider");
  return ctx;
}
