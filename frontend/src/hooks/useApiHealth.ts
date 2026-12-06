import { useEffect, useState } from "react";

// Mirrors HealthResponse in backend/api/schemas.py: "ok", or "degraded" when the API is up
// but the engine package cannot be imported. Only the top-level status is read here.
interface HealthResponse {
  status: "ok" | "degraded";
}

export type ApiHealthState = "checking" | "online" | "degraded" | "unreachable";

const POLL_INTERVAL_MS = 30_000;

async function fetchHealth(signal: AbortSignal): Promise<ApiHealthState> {
  try {
    const res = await fetch("/api/health", { signal });
    if (!res.ok) return "unreachable";
    const body = (await res.json()) as HealthResponse;
    if (body.status === "ok") return "online";
    if (body.status === "degraded") return "degraded";
    return "unreachable";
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
