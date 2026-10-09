import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { checkLoadScreen, signUpViaApi } from "./helpers";

/**
 * AC2.5: the body map conveys every value with a number and an accessible name, never by colour
 * alone, and the Week and Body screens have no serious or critical axe violations in a real
 * browser (colour contrast included, which jsdom cannot check).
 */
test("body map regions carry numbers and accessible names; Week and Body pass axe", async ({ page }) => {
  await signUpViaApi(page);

  await page.goto("/body");
  await expect(page).toHaveURL(/\/body\?start=\d{4}-\d{2}-\d{2}$/);
  await expect(page.getByRole("heading", { name: "Estimated exposure by region" })).toBeVisible();

  // 16 drawn regions + the whole-body stat, each with a visible digit.
  const labelled = page.locator("[data-region-id]");
  await expect(labelled).toHaveCount(17);
  for (const element of await labelled.all()) {
    await expect(element).toContainText(/\d/);
  }
  // Every drawn region is a button whose accessible name carries the unit and a confidence word.
  const regions = page.locator("[role='button'][data-region-id]");
  await expect(regions).toHaveCount(16);
  for (const region of await regions.all()) {
    const label = await region.getAttribute("aria-label");
    expect(label).toMatch(/AU estimated|no estimate yet/);
    expect(label).toMatch(/confidence/i);
    await expect(region).toHaveAttribute("tabindex", "0");
  }
  await expect(page.getByText("Estimated whole body (systemic)")).toBeVisible();
  await checkLoadScreen(page);

  const body = await new AxeBuilder({ page }).analyze();
  expect(body.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);

  // Keyboard: a region can be reached and activated without a pointer.
  const first = regions.first();
  await first.focus();
  await page.keyboard.press("Enter");
  await expect(first).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("Estimated region total")).toBeVisible();

  await page.goto("/week");
  await expect(page.getByText("Estimated weekly total")).toBeVisible();
  await expect(page.getByText("0 of 7 days logged")).toBeVisible();
  await checkLoadScreen(page);
  const week = await new AxeBuilder({ page }).analyze();
  expect(week.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
});
