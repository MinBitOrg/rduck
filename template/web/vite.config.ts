import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

const require = createRequire(import.meta.url);

/** Puts the files of the API docs page in the build, so that page needs no public CDN. */
function swaggerFiles(): Plugin {
  return {
    name: "swagger-files",
    generateBundle() {
      for (const file of ["swagger-ui-bundle.js", "swagger-ui.css"]) {
        const source = readFileSync(require.resolve(`swagger-ui-dist/${file}`));
        this.emitFile({ type: "asset", fileName: `swagger/${file}`, source });
      }
    },
  };
}

export default defineConfig({
  plugins: [react(), swaggerFiles()],
  server: {
    // `npm run dev` shows changes at once and uses the API of the running project.
    // The API refuses writes from other sites, so it must see the host that the browser uses.
    proxy: {
      "/api": { target: "http://localhost:8000", changeOrigin: false },
      "/swagger": { target: "http://localhost:8000", changeOrigin: false },
    },
  },
  test: { environment: "jsdom" },
});
