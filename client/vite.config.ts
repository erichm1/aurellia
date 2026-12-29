import react from "@vitejs/plugin-react";
import { resolve } from "node:path";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

// The same .env as for the server. Nothing of it gets into the client: these are only for this file.
const project = resolve(import.meta.dirname, "..");
const { API_PORT, GAME_PORT, CLIENT_PORT, CONTENT_DIR } = process.env.ENV_FILE === "" ? process.env : loadEnv("", project, "");

export default defineConfig({
  plugins: [react()],
  publicDir: resolve(project, CONTENT_DIR || "content"),
  build: {
    rolldownOptions: { input: ["index.html", "admin.html"] }, // the game, and the staff panel
    copyPublicDir: false, // a public server hands out only what players may see of it, see deploy/Caddyfile
  },
  test: { testTimeout: 60_000 }, // some walk through whole caves, which takes a while on a slow computer
  server: {
    port: Number(CLIENT_PORT || 5173),
    strictPort: true,
    proxy: {
      "/api": `http://127.0.0.1:${API_PORT || 8100}`,
      "/game": { target: `ws://127.0.0.1:${GAME_PORT || 8101}`, ws: true },
    },
  },
});
