import { expect, test } from "@playwright/test";
import { isKeycloakLogin, operatorPassword, signIn, submitLogin } from "./support";

test.describe("operator sign-in (OpenID Connect)", () => {
  test("signed-out visitors see a sign-in prompt and no data", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
    await expect(page.getByRole("table", { name: "Reports" })).toHaveCount(0);
  });

  test("sign-in uses the authorization code flow with PKCE", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.waitForURL(isKeycloakLogin);

    const params = new URL(page.url()).searchParams;
    expect(params.get("response_type")).toBe("code");
    expect(params.get("client_id")).toBe("operator-ui");
    expect(params.get("code_challenge_method")).toBe("S256");
    expect(params.get("code_challenge")).toMatch(/^[A-Za-z0-9_-]{43}$/);
    expect(params.get("state")).toBeTruthy();

    await submitLogin(page, "operator", operatorPassword);
    await expect(page.getByTestId("signed-in-user")).toContainText("operator");

    // The code and state are removed from the address bar after the exchange.
    expect(new URL(page.url()).search).toBe("");
    // Tokens are kept for this tab only (sessionStorage), never in localStorage.
    const stored = await page.evaluate(() => ({
      session: Object.keys(sessionStorage),
      local: Object.keys(localStorage),
    }));
    expect(stored.session.some((key) => key.startsWith("oidc.user:"))).toBe(true);
    expect(stored.local.some((key) => key.startsWith("oidc.user:"))).toBe(false);
  });

  test("a wrong password is rejected by Keycloak", async ({ page, baseURL }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.waitForURL(isKeycloakLogin);
    await submitLogin(page, "operator", "not-the-password");

    await expect(page.getByText("Invalid username or password.")).toBeVisible();
    expect(page.url().startsWith(baseURL!)).toBe(false);
  });

  test("sign-out ends the Keycloak session too", async ({ page }) => {
    await signIn(page);
    await page.getByRole("button", { name: "Sign out" }).click();

    await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
    // Signing in again must show the login form: no single sign-on session is left behind.
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.waitForURL(isKeycloakLogin);
    await expect(page.getByLabel("Username", { exact: true })).toBeVisible();
  });
});
