import { existsSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { closeIssue, isKeycloakLogin, operatorPassword, submitLogin, urls } from "../tests/support";

/**
 * Captures the README screenshots (docs/images). Not part of the test suite: it runs only via
 * scripts/screenshots.sh, ideally on a fresh stack seeded by scripts/demo.sh.
 */
test.describe.configure({ mode: "serial" });

const shot = (page: Page, name: string) => page.screenshot({ path: `out/${name}.png` });

test.describe("README screenshots", () => {
  let page: Page;
  let issueUrl: string;

  test.beforeAll(async ({ browser }) => {
    page = await browser.newPage();
  });

  test.afterAll(async () => {
    await page.close();
  });

  test("Keycloak sign-in (authorization code + PKCE)", async () => {
    await page.goto("/");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.waitForURL(isKeycloakLogin);
    await page.getByLabel("Username", { exact: true }).fill("operator");
    await shot(page, "keycloak-login");
    await submitLogin(page, "operator", operatorPassword);
    await expect(page.getByTestId("signed-in-user")).toBeVisible();
  });

  test("operator dashboard", async ({ request }) => {
    const table = page.getByRole("table", { name: "Reports" });
    const statuses = table.getByTestId("status");
    await expect(statuses.first()).toBeVisible();
    // Let the connector finish, then resolve two tickets so the table shows the whole lifecycle.
    await expect(async () => {
      const texts = await statuses.allTextContents();
      expect(texts.filter((s) => s === "received" || s === "queued")).toHaveLength(0);
    }).toPass({ timeout: 60_000 });

    const ticketed = table.getByRole("row").filter({ hasText: "ticketed" });
    const resolvedFilter = page.getByRole("button", { name: /^resolved/ });
    const before = Number(await resolvedFilter.locator(".count").textContent());
    const count = Math.min(2, await ticketed.count());
    for (let i = 0; i < count; i++) {
      const link = ticketed.nth(i).getByRole("link", { name: /^#\d+$/ });
      await closeIssue(request, Number((await link.textContent())!.slice(1)));
    }
    await expect(resolvedFilter.locator(".count")).toHaveText(String(before + count), { timeout: 20_000 });
    await shot(page, "dashboard");
  });

  test("report detail", async () => {
    const row = page.getByRole("table", { name: "Reports" }).getByRole("row").filter({ hasText: "ticketed" }).first();
    await row.getByRole("button").click();
    const panel = page.getByRole("complementary", { name: "Report details" });
    await expect(panel).toBeVisible();
    issueUrl = (await panel.getByRole("link", { name: /^Issue #\d+$/ }).getAttribute("href"))!;
    await shot(page, "report-detail");
  });

  test("issues and signed webhook deliveries in the GitHub mock", async () => {
    expect(issueUrl).toMatch(/\/issues\/\d+$/);
    await page.goto(`${urls.github}/`);
    await expect(page.getByRole("heading", { name: "Recent webhook deliveries" })).toBeVisible();
    await shot(page, "github-mock");
  });

  test("API docs (OpenAPI)", async () => {
    await page.goto(`${urls.api}/docs`);
    await expect(page.locator(".opblock").first()).toBeVisible();
    await shot(page, "api-docs");
  });

  test("RabbitMQ queues", async () => {
    await page.goto(`${process.env.RABBITMQ_URL ?? "http://localhost:15673"}/#/queues`);
    await page.locator('input[name="username"]').fill("fieldlink");
    await page.locator('input[name="password"]').fill("fieldlink");
    await page.locator('input[type="submit"]').click();
    await expect(page.getByRole("link", { name: "reports.ticketing.dlq" })).toBeVisible();
    await shot(page, "rabbitmq-queues");
  });

  test("Playwright report from the last e2e run", async () => {
    const report = "/e2e/artifacts/report/index.html";
    test.skip(!existsSync(report), "run scripts/e2e.sh ui first");
    await page.goto(`file://${report}`);
    await expect(page.getByRole("button", { name: "auth.spec.ts" })).toBeVisible();
    await shot(page, "playwright-report");
  });
});
