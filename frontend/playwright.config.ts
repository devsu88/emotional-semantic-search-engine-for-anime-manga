import { defineConfig } from '@playwright/test';

// The real app in offline mode (spec §10.3): FastAPI on the fixture index, the hashing embedder and
// the scripted advisor, serving the production build that `make e2e` makes first.
const PORT = 8199;
const CI = Boolean(process.env.CI);

export default defineConfig({
  testDir: 'e2e',
  outputDir: 'test-results',
  fullyParallel: true,
  forbidOnly: CI,
  workers: CI ? 2 : 4,
  reporter: CI ? [['list'], ['html', { open: 'never' }]] : [['list']],
  expect: { timeout: 10_000 },
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    // Playwright has no Chromium build for Ubuntu 20.04, so locally the installed Google Chrome runs
    // the tests; CI uses Playwright's own Chromium (plan.md, step 1).
    ...(CI ? {} : { channel: 'chrome' }),
    viewport: { width: 1440, height: 900 },
    colorScheme: 'light',
    locale: 'en-US',
    trace: 'retain-on-failure',
  },
  webServer: {
    command: `make --no-print-directory -C .. serve PORT=${PORT}`,
    env: { ANIMEVIBE_OFFLINE: '1' },
    url: `http://127.0.0.1:${PORT}/api/meta`,
    reuseExistingServer: false,
    timeout: 120_000,
    // SIGTERM lets the server remove the fixture index it built in a temporary folder.
    gracefulShutdown: { signal: 'SIGTERM', timeout: 5_000 },
    stdout: 'ignore',
    stderr: 'pipe',
  },
});
