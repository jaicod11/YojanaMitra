import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// Unit tests use their own config rather than vite.config.ts: the Lovable /
// TanStack Start plugins there build the whole app, and plain modules such as
// src/lib/api.ts need none of them. Only the "@" alias is shared.
export default defineConfig({
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  test: {
    include: ["src/**/*.test.ts"],
    environment: "node",
  },
});
