import { expect, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

export const urls = {
  keycloak: process.env.KEYCLOAK_URL ?? "http://localhost:18080",
  api: process.env.API_URL ?? "http://localhost:18000",
  github: process.env.GITHUB_URL ?? "http://localhost:18090",
};
export const realm = `${urls.keycloak}/realms/fieldlink`;
const githubRepo = process.env.GITHUB_REPO ?? "fieldlink-demo/field-reports";
const githubToken = process.env.GITHUB_TOKEN ?? "mock-github-token";
export const operatorPassword = process.env.OPERATOR_PASSWORD ?? "operator";

export const isKeycloakLogin = (url: URL) => url.href.startsWith(`${realm}/protocol/openid-connect/auth`);

/** Fills the Keycloak login form. The page must already be on it. */
export async function submitLogin(page: Page, username: string, password: string): Promise<void> {
  await page.getByLabel("Username", { exact: true }).fill(username);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign In", exact: true }).click();
}

/** Full browser sign-in: app, then the Keycloak login page, then back to the app with a token. */
export async function signIn(page: Page, username = "operator", password = operatorPassword): Promise<void> {
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL(isKeycloakLogin);
  await submitLogin(page, username, password);
  await expect(page.getByTestId("signed-in-user")).toContainText(username);
}

export interface SubmittedReport {
  id: string;
  device_id: string;
  summary: string;
}

/** Submits a report the way a device does: client-credentials token, then POST /v1/reports. */
export async function submitReport(request: APIRequestContext): Promise<SubmittedReport> {
  const tokenResponse = await request.post(`${realm}/protocol/openid-connect/token`, {
    form: {
      grant_type: "client_credentials",
      client_id: "device-sim",
      client_secret: process.env.DEVICE_CLIENT_SECRET ?? "device-sim-dev-secret",
    },
  });
  expect(tokenResponse.ok(), "device token").toBeTruthy();
  const { access_token: token } = (await tokenResponse.json()) as { access_token: string };

  const tag = randomUUID().slice(0, 8);
  const response = await request.post(`${urls.api}/v1/reports`, {
    headers: { Authorization: `Bearer ${token}`, "Idempotency-Key": randomUUID() },
    data: {
      device_id: `stb-e2e-${tag}`,
      firmware_version: "15.0.1",
      category: "network",
      severity: "critical",
      summary: `E2E ${tag}: Wi-Fi drops after standby`,
      details: "Submitted by the Playwright suite.",
      attributes: { operator: "op-e2e", run: tag },
      occurred_at: new Date().toISOString(),
    },
  });
  expect(response.status(), "report accepted").toBe(201);
  return (await response.json()) as SubmittedReport;
}

/** Closes an issue in the GitHub mock, which then sends the signed webhook. */
export async function closeIssue(request: APIRequestContext, issueNumber: number): Promise<void> {
  const response = await request.patch(`${urls.github}/repos/${githubRepo}/issues/${issueNumber}`, {
    headers: { Authorization: `Bearer ${githubToken}`, Accept: "application/vnd.github+json" },
    data: { state: "closed" },
  });
  expect(response.ok(), "issue closed").toBeTruthy();
}

export function reportRow(page: Page, summary: string): Locator {
  return page.getByRole("table", { name: "Reports" }).getByRole("row").filter({ hasText: summary });
}
