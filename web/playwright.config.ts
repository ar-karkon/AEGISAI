import { defineConfig } from "@playwright/test";

// e2e for the demo path and accessibility (لو-۹, لو-۱۰). Runs against `make api-mock` (fixtures from contracts/fixtures/),
// never against a real API or database. `npm run test:e2e` starts both servers unless they are already up.
// Ports differ from the dev defaults (:8000/:3000) so a running local stack is never touched.
const API_PORT = Number(process.env.E2E_API_PORT ?? 8010);
const WEB_PORT = Number(process.env.E2E_WEB_PORT ?? 3010);

export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]] : "list",
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    locale: "fa-IR",
    viewport: { width: 1440, height: 900 },
    trace: "off",
    // entry animations fade cards in; axe must see the final colours, not a half-faded frame
    reducedMotion: "reduce",
  },
  webServer: [
    {
      // same as `make api-mock`, on its own port, with no API key and no database
      command: `cd ../api && AEGIS_MOCK=1 AEGIS_API_KEY= PYTHONPATH=.:.. uvicorn app.main:app --port ${API_PORT}`,
      url: `http://localhost:${API_PORT}/api/v1/health`,
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
    {
      // a production build: what the demo runs. API_ORIGIN is read by the rewrite in next.config.ts at build time.
      command: process.env.E2E_WEB_CMD ?? `npm run build && npx next start -p ${WEB_PORT}`,
      env: { API_ORIGIN: `http://localhost:${API_PORT}`, NEXT_TELEMETRY_DISABLED: "1" },
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: !process.env.CI,
      timeout: 300_000,
    },
  ],
});
