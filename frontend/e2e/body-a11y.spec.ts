import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { checkLoadScreen, signUpViaApi } from "./helpers";

/**
 * AC2.5: the body map conveys every value with a number and an accessible name, never by colour
 * alone, and the Today, Trends and Body screens have no serious or critical axe violations in a
 * real browser (colour contrast included, which jsdom cannot check).
 */
test("body map regions carry numbers and accessible names; Today, Trends and Body pass axe", async ({ page }) => {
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
  // The legend names the levels and says they are relative to the athlete's other regions.
  await expect(page.getByRole("list", { name: "Load levels" })).toContainText("Very high");
  await expect(page.getByText("Levels are relative to your other regions this week.")).toBeVisible();
  await checkLoadScreen(page);

  const body = await new AxeBuilder({ page }).analyze();
  expect(body.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);

  // Keyboard: a region can be reached and activated without a pointer; Enter opens its detail
  // (/body?region=<id>) with the level word printed, and Back returns to the map.
  const first = regions.first();
  const firstId = await first.getAttribute("data-region-id");
  await first.focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(new RegExp(`/body\\?start=\\d{4}-\\d{2}-\\d{2}&region=${firstId ?? ""}$`));
  const detail = page.getByRole("region", { name: "Shoulder" });
  await expect(detail.getByRole("heading", { level: 1, name: "Shoulder" })).toBeVisible();
  await expect(detail.getByText("Rest", { exact: true })).toBeVisible();
  await expect(page.getByText("Estimated region total")).toBeVisible();
  // The 28-day card: 28 bars with "AU" in their names, nothing conveyed by height alone.
  const history = detail.getByRole("region", { name: "Last 28 days" });
  await expect(history.getByTestId("history-bar")).toHaveCount(28);
  await expect(history.getByTestId("history-bar").first()).toHaveAttribute("aria-label", /estimated 0 AU$/);
  await expect(history.getByTestId("history-mean")).toContainText("Estimated 0 AU");
  await checkLoadScreen(page);
  // The region detail is a client-side state of /body; the document keeps a non-empty title.
  await expect(page).toHaveTitle(/.+/);
  const detailAxe = await new AxeBuilder({ page }).analyze();
  expect(detailAxe.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
  await page.getByRole("button", { name: "Back to all regions" }).click();
  await expect(regions).toHaveCount(16);

  // Detailed: all 16 regions as rows, each with Estimated ... AU and a confidence word.
  await page.getByRole("tab", { name: "Detailed" }).click();
  const rows = page.getByRole("list", { name: "Regions by estimated exposure" }).getByRole("button");
  await expect(rows).toHaveCount(16);
  await expect(rows.first()).toContainText(/Estimated \d+ AU/);
  await expect(rows.first()).toContainText(/confidence/i);
  const bodyDetailed = await new AxeBuilder({ page }).analyze();
  expect(bodyDetailed.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);

  await page.goto("/trends");
  await expect(page.getByText("Estimated weekly total")).toBeVisible();
  await expect(page.getByText("0 of 7 days logged")).toBeVisible();
  // The heatmap names every cell with its region, day and AU value, with the legend sentence.
  const grid = page.getByRole("table", { name: "Estimated exposure by region and day this week, in AU" });
  await expect(grid.getByRole("cell")).toHaveCount(16 * 7);
  await expect(grid.getByRole("cell", { name: "Shoulder, Monday, estimated 0 AU" })).toHaveCount(1);
  await expect(page.getByText("Levels are relative to the largest cell in the grid.", { exact: false })).toBeVisible();
  await checkLoadScreen(page);
  const trends = await new AxeBuilder({ page }).analyze();
  expect(trends.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
  await page.getByRole("tablist", { name: "Period" }).getByRole("tab", { name: "4 weeks" }).click();
  await expect(page.getByRole("table", { name: /four weeks/ }).getByRole("columnheader")).toHaveCount(5);
  await expect(page.getByText(/Fetching the earlier weeks/)).toHaveCount(0);
  const fourWeeksAxe = await new AxeBuilder({ page }).analyze();
  expect(fourWeeksAxe.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
  await page.getByRole("tablist", { name: "Period" }).getByRole("tab", { name: "Week", exact: true }).click();
  await page.getByRole("tab", { name: "Detailed" }).click();
  await expect(page.getByText("Estimated monotony")).toBeVisible();
  const trendsDetailed = await new AxeBuilder({ page }).analyze();
  expect(trendsDetailed.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);

  await page.goto("/today");
  await expect(page.getByRole("heading", { level: 1, name: "Your body this week" })).toBeVisible();
  await expect(page.getByText("Estimated weekly total")).toBeVisible();
  await expect(page.locator("[data-region-id]")).toHaveCount(17);
  await checkLoadScreen(page);
  const today = await new AxeBuilder({ page }).analyze();
  expect(today.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
});
