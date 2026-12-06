import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Frontend code calls relative /api/* paths; the dev server proxies them to FastAPI.
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 3000,
    allowedHosts: true,
    watch: { usePolling: true, interval: 300 },
    proxy: {
      "/api": { target: "http://localhost:8001", changeOrigin: true },
    },
  },
});
