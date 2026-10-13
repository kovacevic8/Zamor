import { expect, test, type Page } from "@playwright/test";
import { expectFitsViewport, expectNoAlarmWording, expectNoSeriousAxeViolations } from "./helpers";

/**
 * Launch final L2: the public /privacy and /terms pages. The backend endpoint
 * (`GET /api/v1/legal/{privacy|terms}`) lands in parallel (L1), so the rendering checks mock it at
 * the browser; the last test uses the real backend and is skipped while the endpoint is missing.
 */

const TEMPLATE = {
  version: "a1b2c3d4e5f6",
  is_template: true,
  content_markdown: [
    "# Privacy policy",
    "",
    "Zamor keeps your training data **private by default**.",
    "",
    "## What we store",
    "",
    "- Your account details",
    "- The sessions you log",
    "",
    "<script>window.__legalInjected = true</script> [bad](javascript:alert(1)) [terms](/terms)",
  ].join("\n"),
};

const TERMS = { version: "0f1e2d3c4b5a", is_template: false, content_markdown: "1. Numbers are estimates.\n2. You can delete your account." };

async function mockLegal(page: Page): Promise<void> {
  await page.route("**/api/v1/legal/privacy", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(TEMPLATE) }),
  );
  await page.route("**/api/v1/legal/terms", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(TERMS) }),
  );
}

test("privacy and terms are public, render Markdown safely and show the draft notice for a template", async ({ page }) => {
  await mockLegal(page);
  await page.goto("/privacy");
  await expect(page).toHaveURL(/\/privacy$/);
  await expect(page.getByText("Version a1b2c3d4e5f6")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "Privacy policy" })).toBeVisible();
  await expect(page.getByRole("note")).toHaveText("This is a draft and will be replaced before launch.");
  await expect(page.getByRole("heading", { level: 2, name: "What we store" })).toBeVisible();
  // Raw HTML is literal text; an unsafe link keeps only its text.
  await expect(page.getByText("<script>window.__legalInjected = true</script>", { exact: false })).toBeVisible();
  expect(await page.evaluate(() => (window as unknown as { __legalInjected?: boolean }).__legalInjected)).toBeUndefined();
  await expect(page.getByRole("link", { name: "bad" })).toHaveCount(0);
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);

  await page.getByRole("link", { name: "terms", exact: true }).click();
  await expect(page).toHaveURL(/\/terms$/);
  await expect(page.getByText("Version 0f1e2d3c4b5a")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "Terms of use" })).toBeVisible();
  await expect(page.getByRole("note")).toHaveCount(0);
  await expect(page.getByRole("listitem")).toHaveCount(2);
  await expectFitsViewport(page);
  await expectNoSeriousAxeViolations(page);
});

test("the landing footer and the signup form link the legal pages", async ({ page }) => {
  await mockLegal(page);
  await page.goto("/");
  const footer = page.getByRole("navigation", { name: "Footer" });
  await footer.getByRole("link", { name: "Privacy policy" }).click();
  await expect(page).toHaveURL(/\/privacy$/);
  await expect(page.getByText("Version a1b2c3d4e5f6")).toBeVisible();

  await page.goto("/signup");
  await expect(page.getByRole("link", { name: "Privacy Policy (opens in a new tab)" })).toHaveAttribute("href", "/privacy");
  await expect(page.getByRole("link", { name: "Terms (opens in a new tab)" })).toHaveAttribute("href", "/terms");
  await expect(page.getByRole("checkbox", { name: /I agree to the Terms .*and the Privacy Policy/ })).not.toBeChecked();
});

test("the real backend's legal documents render (skipped until L1's endpoint exists)", async ({ page, request }) => {
  const response = await request.get("/api/v1/legal/privacy");
  test.skip(response.status() === 404, "GET /api/v1/legal/privacy is not on this backend yet (L1)");
  expect(response.status()).toBe(200);
  const body = (await response.json()) as { version: string; is_template: boolean };
  await page.goto("/privacy");
  await expect(page.getByText(`Version ${body.version}`)).toBeVisible();
  await expect(page.getByRole("note")).toHaveCount(body.is_template ? 1 : 0);
  await expectFitsViewport(page);
  await expectNoSeriousAxeViolations(page);
});
