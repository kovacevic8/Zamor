import { expect, test } from "@playwright/test";
import { RUNNER_TIMEZONE, checkLoadScreen, createSessionViaApi, expectNoSeriousAxeViolations, localIsoDate, mondayOf, signUpViaApi } from "./helpers";

/** `iso` plus `days`, as `YYYY-MM-DD` (UTC arithmetic on a calendar date). */
function addDays(iso: string, days: number): string {
  const date = new Date(`${iso}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/**
 * Accuracy batch 2 part D (docs/DESIGN.md section 16.12): on Trends the Serves card lists the
 * week's sets and match minutes as plain stated counts and, for a match with sets but no serve
 * count, a serve estimate that is labelled as one, states its assumption and is not added to the
 * stated count. No limit, target or level is shown. Last week is used so the week is complete.
 */
test("sets and match minutes are stated counts; a sets-based serve estimate is labelled and kept apart", async ({ page }) => {
  await signUpViaApi(page, { display_name: "Ana", timezone: RUNNER_TIMEZONE });
  const lastMonday = addDays(mondayOf(localIsoDate(0)), -7);
  await createSessionViaApi(
    page,
    { session_date: lastMonday, duration_min: 110, session_rpe: 7, canonical_id: "tennis_match", kind: "match", name_raw: "match" },
    { matches: [{ result: "won", score: "6-4 3-6 7-5" }] },
  );

  await page.goto(`/trends?start=${lastMonday}`);
  const serves = page.getByRole("region", { name: "Serves", exact: true });
  await expect(serves.getByTestId("serves-total")).toHaveText("0 serves");
  const matchPlay = page.getByRole("region", { name: "Match play this week" });
  await expect(matchPlay.getByTestId("match-sets")).toContainText("3 sets");
  await expect(matchPlay.getByTestId("match-sets")).toContainText("Stated · from the scores of your matches");
  await expect(matchPlay.getByTestId("match-minutes")).toContainText("110 min");
  await expect(matchPlay.getByTestId("match-minutes")).toContainText("Stated · from the duration of your match activities");
  const estimate = matchPlay.getByTestId("match-serves-estimate");
  await expect(estimate).toContainText("about 120 serves");
  // The assumption is the API's own note, printed once (2026-12-04; the card no longer adds its own copy of it).
  await expect(estimate).toContainText("Estimate · from the 3 sets of matches with no serve count");
  await expect(estimate).toContainText("Assumes about 40 serves per set.");
  await expect(estimate).toContainText("Not added to the serve count above");
  await expect(matchPlay).not.toContainText(/\bAU\b|limit|target|too many|safe/i);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);
});
