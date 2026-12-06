import { useEffect, useState } from "react";

// Mirrors HealthResponse in backend/api/schemas.py.
interface HealthResponse {
  status: string;
}

export type ApiHealthState = "checking" | "online" | "unreachable";

const POLL_INTERVAL_MS = 30_000;

async function fetchHealth(signal: AbortSignal): Promise<ApiHealthState> {
  try {
    const res = await fetch("/api/health", { signal });
    if (!res.ok) return "unreachable";
    const body = (await res.json()) as HealthResponse;
    return body.status === "ok" ? "online" : "unreachable";
  } catch {
    return "unreachable";
  }
}

// Reports the real result of GET /api/health, re-checked every 30 seconds.
export function useApiHealth(): ApiHealthState {
  const [state, setState] = useState<ApiHealthState>("checking");

  useEffect(() => {
    const controller = new AbortController();

    const check = () => {
      fetchHealth(controller.signal).then((next) => {
        if (!controller.signal.aborted) setState(next);
      });
    };

    check();
    const timer = window.setInterval(check, POLL_INTERVAL_MS);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, []);

  return state;
}
