import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { checkLoadScreen, signUpViaApi, preferDetailedView } from "./helpers";

/**
 * AC2.5: the body map conveys every value with a number and an accessible name, never by colour
 * alone, and the Today, Trends and Body screens have no serious or critical axe violations in a
 * real browser (colour contrast included, which jsdom cannot check).
 */
test("body map regions carry numbers and accessible names; Today, Trends and Body pass axe", async ({ page }) => {
  await preferDetailedView(page);
  await signUpViaApi(page);

  await page.goto("/body");
  await expect(page).toHaveURL(/\/body\?start=\d{4}-\d{2}-\d{2}$/);
  await expect(page.getByRole("heading", { name: "Muscle groups, estimated", exact: true })).toBeVisible();

  // 21 drawn regions, each with a visible digit; no whole-body stat (review 2.2, 2026-12-04).
  const labelled = page.locator("[data-region-id]");
  await expect(labelled).toHaveCount(21);
  for (const element of await labelled.all()) {
    await expect(element).toContainText(/\d/);
  }
  // Every drawn region is a button whose accessible name carries its level or share in words and
  // a confidence word. 2026-12-02: a share of the athlete's reference, never an AU figure
  // (docs/DESIGN.md 16.9); an empty week reads "0%" for a listed region.
  const regions = page.locator("[role='button'][data-region-id]");
  await expect(regions).toHaveCount(21);
  for (const region of await regions.all()) {
    const label = await region.getAttribute("aria-label");
    expect(label).toMatch(/(rest|low|moderate|high|very high), (about \d+%|under 5%)|: 0%, |no estimate yet/);
    expect(label).not.toMatch(/\bAU\b/);
    // 2026-12-02: no Low / Medium / High confidence word on screens; facts instead (docs/DESIGN.md 16.10).
    expect(label).not.toMatch(/confidence/i);
    await expect(region).toHaveAttribute("tabindex", "0");
  }
  await expect(page.getByText("Whole body (systemic)", { exact: true })).toHaveCount(0);
  // The legend names the levels; what they are compared with is on the Science page (2026-12-03).
  await expect(page.getByRole("list", { name: "Load levels" })).toContainText("Very high");
  await expect(page.getByText("Levels are relative to your other regions this week.")).toHaveCount(0);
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
  await expect(detail.getByText("None", { exact: true })).toBeVisible();
  await expect(page.getByText("Region this week", { exact: true })).toBeVisible();
  // No 28-day region chart any more (medical-biomechanics review 4.2, 2026-12-04).
  await expect(detail.getByRole("region", { name: "Last 28 days" })).toHaveCount(0);
  await checkLoadScreen(page);
  // The region detail is a client-side state of /body; the document keeps a non-empty title.
  await expect(page).toHaveTitle(/.+/);
  const detailAxe = await new AxeBuilder({ page }).analyze();
  expect(detailAxe.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
  await page.getByRole("button", { name: "Back to all regions" }).click();
  await expect(regions).toHaveCount(21);

  // Detailed: all 21 regions as rows, each with ... AU (no "Estimated", Phase 7b). The confidence
  // word is stated once for the group of rows (2026-12-02); each row's own is in its info control.
  await page.getByRole("tab", { name: "Detailed" }).click();
  // Each row is a button plus its own info button (Phase 7b, AC7b.13); count the rows.
  const rows = page.getByRole("list", { name: "Regions by exposure" }).locator("button[data-region-row]");
  await expect(rows).toHaveCount(21);
  await expect(rows.first()).toContainText(/\d+%/);
  await expect(page.getByTestId("region-group-basis")).toContainText("From expert-set weights");
  await expect(rows.first()).not.toContainText(/confidence/i);
  const bodyDetailed = await new AxeBuilder({ page }).analyze();
  expect(bodyDetailed.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);

  await page.goto("/trends");
  await expect(page.getByText("Weekly total", { exact: true })).toBeVisible();
  // A brand-new account: one short line under the total.
  await expect(page.getByTestId("overall-basis")).toHaveText("Nothing logged yet. Your first session shows up here.");
  // The heatmap names every cell with its region, day and level; no number in any cell (review 4.2).
  const grid = page.getByRole("table", { name: "Estimated muscle-group involvement by day this week, as a level against your highest group day" });
  await expect(grid.getByRole("cell")).toHaveCount(21 * 7);
  await expect(grid.getByRole("cell", { name: "Shoulder, Monday, none" })).toHaveCount(1);
  await expect(page.getByTestId("heatmap-unit")).toHaveCount(0);
  await expect(page.getByText("Levels are relative to the largest cell in the grid.", { exact: false })).toHaveCount(0);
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
  // Monotony and strain are no longer on the screen (2026-12-02); the rolling averages are.
  await expect(page.getByText("Rolling daily average (28 days)", { exact: true })).toBeVisible();
  await expect(page.getByText("Monotony", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Strain", { exact: true })).toHaveCount(0);
  const trendsDetailed = await new AxeBuilder({ page }).analyze();
  expect(trendsDetailed.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);

  await page.goto("/today");
  await expect(page.getByRole("heading", { level: 1, name: "Your body this week" })).toBeVisible();
  await expect(page.getByText("Weekly total", { exact: true })).toBeVisible();
  await expect(page.locator("[data-region-id]")).toHaveCount(22);
  await checkLoadScreen(page);
  const today = await new AxeBuilder({ page }).analyze();
  expect(today.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
});
