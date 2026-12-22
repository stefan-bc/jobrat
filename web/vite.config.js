import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Builds into ../app/static, which server.py serves. Dev server proxies the API to a local server.py on 8741.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "./src") } },
  build: { outDir: "../app/static", emptyOutDir: true },
  server: { port: 5174, proxy: { "/api": "http://127.0.0.1:8741" } },
});
