import { defineConfig, devices } from '@playwright/test'

/**
 * Integration tests against the REAL local stack (backend on :8000, AI on
 * :8002, IndicConformer on :8001, MySQL). They create disposable accounts named
 * e2e-wc-<timestamp>@example.com in the development database. There is no
 * delete-account API, so these accounts remain; they own no jobs.
 *
 * The Vite dev server is started automatically (dev mode is required for the
 * token-expiry test hook).
 */
const FRONTEND = process.env.E2E_FRONTEND_URL ?? 'http://127.0.0.1:5173'

export default defineConfig({
  testDir: './e2e',
  // Serial: the backend rate-limits registration (5/min) and login (10/min) per IP.
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: FRONTEND,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    channel: process.env.PW_CHANNEL || undefined,
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] }, testIgnore: /mobile\.spec\.ts/ },
    { name: 'mobile', use: { ...devices['Pixel 7'] }, testMatch: /mobile\.spec\.ts/ },
  ],
  webServer: {
    command: 'npm run dev -- --host 127.0.0.1',
    url: FRONTEND,
    reuseExistingServer: true,
    timeout: 120_000,
  },
})
