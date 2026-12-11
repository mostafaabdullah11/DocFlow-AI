import { defineConfig, devices } from '@playwright/test';
import baseline from './playwright.config';

// Baseline smoke only until the four v2 smoke scenarios are implemented.
// Never claim release stability from this subset.
export default defineConfig({
  ...baseline,
  retries: 0,
  projects: [
    {name:'chromium',use:{...devices['Desktop Chrome']}},
    {name:'firefox',testMatch:'test_invoice_workflow.spec.ts',use:{...devices['Desktop Firefox']}},
    {name:'webkit',testMatch:'test_invoice_workflow.spec.ts',use:{...devices['Desktop Safari']}},
  ],
});
