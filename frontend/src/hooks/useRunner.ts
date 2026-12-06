import { useState } from "react";
import { ApiError } from "../lib/api";
import { InputParseError, parseInput, useWorkspace, type InputKey } from "../state/Workspace";

export interface RunState {
  busy: boolean;
  error: ApiError | null;
}

// Runs a backend call built from the current editor inputs; parse failures are shown like API errors.
export function useRunner() {
  const { texts, exampleState } = useWorkspace();
  const [state, setState] = useState<RunState>({ busy: false, error: null });

  async function run<T>(build: (input: (key: InputKey) => unknown) => Promise<T>, onDone: (value: T) => void) {
    setState({ busy: true, error: null });
    try {
      const value = await build((key) => parseInput(texts, key));
      onDone(value);
      setState({ busy: false, error: null });
    } catch (err) {
      const error =
        err instanceof ApiError
          ? err
          : new ApiError(0, err instanceof InputParseError ? "invalid_json" : "client_error", String((err as Error).message ?? err), []);
      setState({ busy: false, error });
    }
  }

  // Inputs still loading from the backend: running now would submit empty editors.
  return { ...state, busy: state.busy || exampleState === "loading", run };
}
