import { defineConfig, devices } from "@playwright/test";

/**
 * Browser tests against the running stack (scripts/up.sh). They use the same localhost URLs
 * a person does, because the OIDC redirects between the UI and Keycloak depend on them.
 */
export default defineConfig({
  testDir: "./tests",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  // One shared stack: run in order so each test sees a predictable state.
  workers: 1,
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  outputDir: "artifacts/test-results",
  reporter: [["list"], ["html", { outputFolder: "artifacts/report", open: "never" }]],
  use: {
    baseURL: process.env.UI_URL ?? "http://localhost:18001",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
