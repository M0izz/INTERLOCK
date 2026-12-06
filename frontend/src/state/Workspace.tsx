import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiError, apiGet, apiPost } from "../lib/api";
import type {
  CounterfactualReport,
  EvidenceResponse,
  ExampleResponse,
  KeystoneReport,
  OptimizationReport,
  SimulationResponse,
} from "../lib/types";

// Shared editable inputs (JSON text) and the latest backend responses. Nothing here computes results.
export type InputKey = "model" | "scenario" | "evidence" | "counterfactuals" | "optimization";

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
  exampleState: "loading" | "loaded" | "failed";
  exampleError: string | null;
  loadExample: () => void;
  results: Results;
  setResult: <K extends keyof Results>(key: K, value: Results[K]) => void;
}

const EMPTY: Record<InputKey, string> = { model: "", scenario: "", evidence: "", counterfactuals: "", optimization: "" };

const STORAGE_KEY = "interlock.workspace.inputs.v1";

// Editor text survives page reloads within the browser tab; results are always re-requested from the backend.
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

const Ctx = createContext<WorkspaceValue | null>(null);

export class InputParseError extends Error {}

// Parse one editor's JSON; an empty evidence editor means "no register".
export function parseInput(texts: Record<InputKey, string>, key: InputKey): unknown {
  const text = texts[key].trim();
  if (key === "evidence" && text === "") return null;
  try {
    return JSON.parse(text);
  } catch (err) {
    throw new InputParseError(`${key} is not valid JSON: ${(err as Error).message}`);
  }
}

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [initial] = useState(storedTexts);
  const [texts, setTexts] = useState(initial ?? EMPTY);
  const [exampleState, setExampleState] = useState<WorkspaceValue["exampleState"]>(initial ? "loaded" : "loading");
  const [exampleError, setExampleError] = useState<string | null>(null);
  const [results, setResults] = useState<Results>({});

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

        Promise.allSettled([
          apiPost<SimulationResponse>("/api/v1/simulations", {
            model: ex.model,
            scenario: ex.scenario,
          }),
          apiPost<KeystoneReport>("/api/v1/keystone", {
            model: ex.model,
            scenario: ex.scenario,
          }),
          apiPost<EvidenceResponse>("/api/v1/evidence", {
            model: ex.model,
            scenario: ex.scenario,
            evidence: ex.evidence,
          }),
          apiPost<CounterfactualReport>("/api/v1/counterfactuals", {
            model: ex.model,
            scenario: ex.scenario,
            counterfactuals: ex.counterfactuals,
          }),
          apiPost<OptimizationReport>("/api/v1/optimizations", {
            model: ex.model,
            scenario: ex.scenario,
            optimization: ex.optimization,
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
      })
      .catch((err: unknown) => {
        setExampleState("failed");
        setExampleError(err instanceof ApiError ? `${err.code}: ${err.message}` : String(err));
      });
  }, []);

  useEffect(() => {
    if (!initial) loadExample();
  }, [initial, loadExample]);

  useEffect(() => {
    if (exampleState !== "loaded" || texts.model.trim() === "") return;
    try {
      window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(texts));
    } catch {
      /* storage unavailable: editors still work for this page view */
    }
  }, [texts, exampleState]);

  const value = useMemo<WorkspaceValue>(
    () => ({
      texts,
      setText: (key, v) => setTexts((prev) => ({ ...prev, [key]: v })),
      exampleState,
      exampleError,
      loadExample,
      results,
      setResult: (key, v) => setResults((prev) => ({ ...prev, [key]: v })),
    }),
    [texts, exampleState, exampleError, loadExample, results],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useWorkspace(): WorkspaceValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useWorkspace must be used inside WorkspaceProvider");
  return v;
}
