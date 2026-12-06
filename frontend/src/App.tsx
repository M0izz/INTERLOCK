import { useEffect, useState } from "react";

// Mirrors HealthResponse in backend/server.py.
interface HealthResponse {
  status: string;
}

export default function App() {
  const [apiStatus, setApiStatus] = useState("checking…");

  useEffect(() => {
    fetch("/api/health")
      .then((res) => (res.ok ? (res.json() as Promise<HealthResponse>) : Promise.reject(res.status)))
      .then((body) => setApiStatus(body.status))
      .catch(() => setApiStatus("unreachable"));
  }, []);

  return (
    <main>
      <h1 data-testid="app-title">INTERLOCK</h1>
      <p>Infrastructure Resilience Intelligence Platform</p>
      <p data-testid="api-status">API: {apiStatus}</p>
    </main>
  );
}
