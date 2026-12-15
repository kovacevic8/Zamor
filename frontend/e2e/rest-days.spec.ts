import { expect, test } from "@playwright/test";
import {
  RUNNER_TIMEZONE,
  checkLoadScreen,
  createSessionViaApi,
  expectNoSeriousAxeViolations,
  expectQuietLoadNumbers,
  localIsoDate,
  mondayOf,
  preferDetailedView,
  signUpViaApi,
} from "./helpers";

/** `iso` plus `days`, as `YYYY-MM-DD` (UTC arithmetic on a calendar date). */
function addDays(iso: string, days: number): string {
  const date = new Date(`${iso}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/**
 * Accuracy batch 2 part C (docs/DESIGN.md section 16.11): a day without a session is "not
 * logged" until the athlete marks it as a rest day; the two are told apart in words, the count
 * of days not logged replaces the "count as 0" sentence, and marking changes no total. Last
 * week is used so every day has elapsed whatever weekday the run happens on.
 */
test("a day not logged can be marked as a rest day and unmarked; the weekly total does not change", async ({ page }) => {
  await signUpViaApi(page, { display_name: "Ana", timezone: RUNNER_TIMEZONE });
  const lastMonday = addDays(mondayOf(localIsoDate(0)), -7);
  await createSessionViaApi(page, { session_date: lastMonday, duration_min: 60, session_rpe: 5 });
  await preferDetailedView(page);

  await page.goto(`/trends?start=${lastMonday}`);
  await page.getByRole("tab", { name: "Detailed" }).click();
  const total = page.getByTestId("load-stat-value").first();
  await expect(total).toHaveText("300 AU");
  // The label under the total names the sessions and every other day's state (2026-12-03).
  await expect(page.getByTestId("overall-basis")).toHaveText("1 session · 6 days not logged");
  await expect(page.getByTestId("not-logged-note")).toHaveCount(0);
  await expect(page.getByText(/count as 0 in this week/)).toHaveCount(0);

  // Every day says its state in words to assistive technology.
  const tuesday = page.getByRole("button", { name: /^Tue .*: not logged$/ });
  await expect(tuesday).toBeVisible();

  const controls = page.getByRole("region", { name: "Days without a session" });
  await expect(controls.getByRole("listitem")).toHaveCount(6);
  await controls.getByRole("button", { name: /^Mark as rest day: Tue / }).click();

  await expect(page.getByTestId("overall-basis")).toHaveText("1 session · 1 rest day · 5 days not logged");
  await expect(page.getByRole("button", { name: /^Tue .*: rest day$/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Remove rest day: Tue / })).toBeVisible();
  // No imputation: the total is what it was.
  await expect(page.getByTestId("load-stat-value").first()).toHaveText("300 AU");
  await expect(page.getByRole("progressbar").first()).toHaveAttribute("aria-valuetext", "1 of 7 days logged, 1 rest day, 5 days not logged");
  expect(await expectQuietLoadNumbers(page, ["[data-testid=narrative-paragraphs]", "[data-testid=narrative-fallback]"])).toBeGreaterThan(0);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // The mark is stored: it is still there after a reload, and it can be removed.
  await page.reload();
  await page.getByRole("tab", { name: "Detailed" }).click();
  await expect(page.getByTestId("overall-basis")).toHaveText("1 session · 1 rest day · 5 days not logged");
  await page.getByRole("button", { name: /^Remove rest day: Tue / }).click();
  await expect(page.getByTestId("overall-basis")).toHaveText("1 session · 6 days not logged");
  await expect(page.getByRole("button", { name: /^Mark as rest day: Tue / })).toBeVisible();

  // This week compares with last week, and says how many of last week's days were not logged.
  await createSessionViaApi(page, { session_date: localIsoDate(0), duration_min: 30, session_rpe: 4 });
  await page.goto("/today");
  await expect(page.getByTestId("overall-last-week")).toContainText("Last week · 300 AU · 1 session · 6 days not logged");
  await expect(page.getByRole("img", { name: /^Day by day this week: / })).toHaveAttribute("aria-label", /still to come|not logged|AU/);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);
});
