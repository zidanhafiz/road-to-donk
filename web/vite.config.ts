import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// API server started with `uv run road-to-donk dashboard` (127.0.0.1:8502).
const API = "http://127.0.0.1:8502";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "localhost", // this computer only, like the API
    port: 5173,
    strictPort: true,
    // Same-origin /api in development: no CORS on the API side (see api/app.py)
    proxy: { "/api": { target: API } },
  },
  build: {
    // Served by FastAPI at / (not committed; see .gitignore)
    outDir: "../src/road_to_donk/api/static",
    emptyOutDir: true,
  },
});
