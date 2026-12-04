import { defineConfig } from "@playwright/test";

// End-to-end tests of the demo path (لو-۱۰) and accessibility checks (لو-۹), against `make api-mock`.
// The API serves contracts/fixtures/, so every number on screen comes from the contract, never from the test.
//   make seed && npm run build && npm run e2e   # starts the mock API (:8000) and `next start` (:3000) itself; the replay scene needs data/generated/demo
// Set E2E_BASE to run against servers that are already up (then no server is started).
const external = process.env.E2E_BASE;
const base = external ?? "http://localhost:3000";

export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]] : "list",
  use: {
    baseURL: base,
    locale: "fa-IR",
    viewport: { width: 1440, height: 900 },
    trace: "off",
    // the cloud dev container ships a browser at this path; CI installs its own with `npx playwright install`
    launchOptions: process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {},
  },
  webServer: external
    ? undefined
    : [
        {
          command: "cd ../api && AEGIS_MOCK=1 PYTHONPATH=.:.. uvicorn app.main:app --port 8000",
          url: "http://localhost:8000/api/v1/health",
          reuseExistingServer: !process.env.CI,
          timeout: 60_000,
        },
        { command: "npx next start -p 3000", url: base, reuseExistingServer: !process.env.CI, timeout: 60_000 },
      ],
});
