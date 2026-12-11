// ==========================================
// DOCFLOW AI - VITEST CONFIGURATION
// ==========================================
//
// Component and service tests run in a
// simulated browser (jsdom) with the
// React Testing Library jest-dom matchers.
//
// Run: npm test
// ==========================================

import { defineConfig, mergeConfig } from "vitest/config";
import viteConfig from "./vite.config.ts";

export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      environment: "jsdom",
      setupFiles: ["./src/tests/setup.ts"],
      include: ["src/**/*.test.{ts,tsx}"],
      restoreMocks: true,

      // Tests must never talk to a real backend.
      env: {
        VITE_API_BASE_URL: "http://127.0.0.1:8000",
      },
    },
  }),
);