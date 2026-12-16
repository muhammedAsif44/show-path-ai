import { defineConfig, devices } from '@playwright/test';

// A real Chromium opens the real admin app. The API is faked inside the test.
export default defineConfig({
  testDir: './e2e',
  outputDir: './e2e/.results',
  reporter: process.env.CI ? 'github' : 'list',
  use: { baseURL: 'http://localhost:5174', trace: 'retain-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    command: 'pnpm dev --strictPort',
    url: 'http://localhost:5174',
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },
});
