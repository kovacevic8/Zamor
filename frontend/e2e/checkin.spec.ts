import { expect, test } from "@playwright/test";
import { RUNNER_TIMEZONE, checkLoadScreen, expectNoSeriousAxeViolations, signUpViaApi, openCheckin } from "./helpers";

/**
 * Phase 3 daily check-in on Today, end to end on 375x812 against the real API: a new athlete
 * rates the four metrics 1-7, saves, and the card collapses to the four numbers. With no earlier
 * check-ins there is nothing to compare with yet, so it says so with the days counted instead
 * of comparing (docs/API.md "Wellness": `comparison` is `not_enough_days` under 14 logged days).
 */
test("save a check-in; the card collapses and says there are not enough days yet to compare", async ({ page }) => {
  // The browser's "today" is the check-in date, so the athlete lives in the runner's timezone.
  await signUpViaApi(page, { timezone: RUNNER_TIMEZONE });
  await page.goto("/today");
  await openCheckin(page);

  const card = page.getByTestId("checkin-card");
  await expect(card.getByRole("heading", { level: 2, name: "How are you feeling today?" })).toBeVisible();
  await expect(card.getByText("Four quick ratings, compared only with your own usual.")).toHaveCount(0);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // Saving with a rating missing asks for all four; nothing is sent.
  await card.getByRole("radiogroup", { name: "Sleep quality" }).getByRole("radio", { name: "5", exact: true }).click();
  await card.getByRole("button", { name: "Save check-in" }).click();
  await expect(card.getByText("Rate all four to save.")).toBeVisible();

  const ratings: Array<[string, string]> = [
    ["Fatigue", "3"],
    ["Stress", "2"],
    ["Soreness", "4"],
  ];
  for (const [metric, value] of ratings) {
    const radio = card.getByRole("radiogroup", { name: metric }).getByRole("radio", { name: value, exact: true });
    await radio.click();
    await expect(radio).toBeChecked();
  }
  await card.getByLabel(/^Note/).fill("Slept late");

  const saved = page.waitForResponse((response) => response.url().includes("/api/v1/wellness/") && response.request().method() === "PUT");
  await card.getByRole("button", { name: "Save check-in" }).click();
  const response = await saved;
  expect(response.status()).toBe(200);
  const body = (await response.json()) as {
    vs_usual: Record<string, string | null>;
    comparison: Record<string, { status: string; days_used: number } | null>;
    baselines: Array<{ mean_28d: number | null }>;
  };
  expect(Object.values(body.vs_usual).every((value) => value === null)).toBe(true);
  for (const metric of ["sleep_quality", "fatigue", "stress", "soreness"]) expect(body.comparison[metric]).toMatchObject({ status: "not_enough_days", days_used: 0 });
  expect(body.baselines.every((baseline) => baseline.mean_28d === null)).toBe(true);

  // Collapsed: the four numbers, Edit, and no comparison until there is a usual.
  const collapsed = card.getByTestId("checkin-collapsed");
  await expect(collapsed).toBeVisible();
  await expect(collapsed).toContainText("Today's check-in: Sleep 5 · Fatigue 3 · Stress 2 · Soreness 4");
  await expect(collapsed.getByText("Sleep quality 5 of 7, Fatigue 3 of 7, Stress 2 of 7, Soreness 4 of 7")).toBeAttached();
  const usual = card.getByTestId("checkin-usual");
  await expect(usual).toHaveAttribute("role", "status");
  await expect(usual).toHaveText("Saved. Not enough days yet to compare with your usual (0 of 14 days logged)");
  await expect(card.getByRole("radiogroup")).toHaveCount(0);
  await expect(card.getByRole("button", { name: "Edit" })).toBeVisible();
  // Neutral wording only: nothing scored, nothing advised.
  await expect(card).not.toContainText(/\b(good|bad|poor|warning)\b/i);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // A reload reads the stored check-in back in its collapsed state.
  await page.reload();
  await openCheckin(page);
  await expect(page.getByTestId("checkin-collapsed")).toContainText("Today's check-in: Sleep 5 · Fatigue 3 · Stress 2 · Soreness 4");
  await expect(page.getByTestId("checkin-usual")).toHaveText("Not enough days yet to compare with your usual (0 of 14 days logged)");

  // Edit opens the form with the saved values.
  await page.getByTestId("checkin-card").getByRole("button", { name: "Edit" }).click();
  await expect(page.getByRole("radiogroup", { name: "Stress" }).getByRole("radio", { name: "2", exact: true })).toBeChecked();
  await expect(page.getByTestId("checkin-card").getByLabel(/^Note/)).toHaveValue("Slept late");
});
