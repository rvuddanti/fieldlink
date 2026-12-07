import { expect, test, type Page } from "@playwright/test";
import { closeIssue, reportRow, signIn, submitReport, type SubmittedReport } from "./support";

/**
 * The whole integration seen from the operator's screen: a device sends a report, the connector
 * opens a GitHub issue, and closing that issue comes back by webhook as "resolved".
 * The steps depend on each other, so they run in order and share one report.
 */
test.describe.configure({ mode: "serial" });

test.describe("report lifecycle in the operator dashboard", () => {
  let page: Page;
  let report: SubmittedReport;
  let ticketNumber: number;

  test.beforeAll(async ({ browser }) => {
    page = await browser.newPage();
    await signIn(page);
  });

  test.afterAll(async () => {
    await page.close();
  });

  test("a report from a device appears and gets a ticket", async ({ request }) => {
    report = await submitReport(request);
    const row = reportRow(page, report.summary);

    await expect(row).toBeVisible();
    await expect(row.getByTestId("status")).toHaveText("ticketed", { timeout: 45_000 });

    const ticketLink = row.getByRole("link", { name: /^#\d+$/ });
    ticketNumber = Number((await ticketLink.textContent())!.slice(1));
    expect(ticketNumber).toBeGreaterThan(0);
    await expect(ticketLink).toHaveAttribute("href", new RegExp(`/issues/${ticketNumber}$`));
  });

  test("the detail panel shows the full report", async () => {
    await reportRow(page, report.summary).getByRole("button", { name: report.summary }).click();

    const panel = page.getByRole("complementary", { name: "Report details" });
    await expect(panel).toBeVisible();
    await expect(panel.getByRole("heading", { name: report.summary })).toBeVisible();
    await expect(panel).toContainText(report.device_id);
    await expect(panel).toContainText("Submitted by the Playwright suite.");
    await expect(panel.getByRole("table", { name: "Attributes" })).toContainText("op-e2e");
    await expect(panel.getByRole("link", { name: `Issue #${ticketNumber}` })).toBeVisible();

    await panel.getByRole("button", { name: "Close details" }).click();
    await expect(panel).toHaveCount(0);
  });

  test("closing the GitHub issue marks the report resolved", async ({ request }) => {
    await closeIssue(request, ticketNumber);
    await expect(reportRow(page, report.summary).getByTestId("status")).toHaveText("resolved", { timeout: 20_000 });
  });

  test("the resolved filter shows only resolved reports", async () => {
    const filter = page.getByRole("button", { name: /^resolved/ });
    await filter.click();
    await expect(filter).toHaveAttribute("aria-pressed", "true");

    const statuses = page.getByRole("table", { name: "Reports" }).getByTestId("status");
    await expect(reportRow(page, report.summary)).toBeVisible();
    for (const status of await statuses.all()) await expect(status).toHaveText("resolved");
  });
});
