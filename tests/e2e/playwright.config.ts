// DocFlow AI — Playwright configuration (QA-01 §V).
//
// The suite drives a running, integrated stack:
//   * frontend (Vite dev server or the Nginx container) in LIVE mode
//   * backend with AUTH_STORAGE=postgres and AI_PROCESSING_MODE=real
//   * an isolated, migrated PostgreSQL *_test database
// See tests/README.md for the exact start-up commands.

import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.E2E_BASE_URL ?? "http://127.0.0.1:5173";
const executablePath = process.env.E2E_CHROMIUM_PATH;

export default defineConfig({
  testDir: ".",
  testMatch: "*.spec.ts",
  timeout: 120_000,
  expect: { timeout: 30_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"], ["html", { open: "never" }], ["junit", { outputFile: "test-results/junit.xml" }]],
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "off",
    acceptDownloads: true,
    launchOptions: executablePath ? { executablePath } : {},
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
  ],
});
