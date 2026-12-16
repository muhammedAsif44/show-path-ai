import { defineConfig } from '@playwright/test';

// End-to-end tests: real Chromium with the real extension loaded (from dist-test/) on the fake accounting app.
// `pnpm test:e2e` builds the test version of the extension first.
export default defineConfig({
  testDir: './e2e',
  outputDir: './e2e/.results',
  fullyParallel: false, // one browser with the extension; tests share the fake meeting page
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  timeout: 30_000,
  webServer: {
    command: 'node test-app/serve.mjs',
    url: 'http://localhost:5180',
    reuseExistingServer: !process.env.CI,
    timeout: 20_000,
  },
});
