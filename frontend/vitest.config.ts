import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Unit tests use their own config rather than vite.config.ts: the Lovable /
// TanStack Start plugins there build the whole app, and the modules and
// components under test need none of them. Only the "@" alias and React's
// JSX transform are shared. Tests run in node; a component test opts into a
// DOM with a `// @vitest-environment jsdom` line at its top.
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  test: {
    include: ["src/**/*.test.{ts,tsx}"],
    environment: "node",
  },
});
