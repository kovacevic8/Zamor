import { expect, test } from "@playwright/test";
import {
  RUNNER_TIMEZONE,
  checkLoadScreen,
  checkScreen,
  expectNoAlarmWording,
  expectNoSeriousAxeViolations,
  signUpViaApi,
} from "./helpers";

const SCORE_ERROR = "Enter 1 to 5 sets like 6-4 7-6(5), optionally ending in “ret”, or just “ret” or “w/o”.";

/**
 * Phase 4 matches and conditions end to end on 375x812 with the stub parser (it proposes no
 * extras, so the match and the conditions are added on the review): a malformed score shows the
 * format error, a valid one is normalised ("6-4, 7-6 (5)" -> "6-4 7-6(5)"), the detail shows the
 * match and the conditions, the result is edited there and History counts the match.
 */
test("add a match and conditions on the review, see and edit them on the detail, count it in History", async ({ page }) => {
  await signUpViaApi(page, { timezone: RUNNER_TIMEZONE });
  await page.goto("/today");
  await page.getByLabel("What did you do today?").fill("90 min match on clay");
  await page.getByRole("button", { name: "Parse" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Decode session" })).toBeVisible();
  await page.locator("#review-session-surface").selectOption("clay");
  await page.getByLabel("Session RPE (0-10)").fill("7");

  // Matches: no proposal from the stub; add one. The score hint is shown with the field.
  const matches = page.getByRole("region", { name: "Matches" });
  // No caption under the heading (trim of 2026-12-03).
  await expect(matches.getByText("Your own record of the match.", { exact: false })).toHaveCount(0);
  await expect(matches.getByTestId("match-draft")).toHaveCount(0);
  await matches.getByRole("button", { name: "Add a match" }).click();
  const score = matches.getByLabel(/^Score/);
  await expect(score).toHaveAccessibleDescription(/For example 6-4 7-6\(5\)/);

  // A malformed score keeps the match open with the format error tied to the field.
  await score.fill("six four");
  await matches.getByRole("radio", { name: "Won" }).click();
  await matches.getByRole("button", { name: "Done" }).click();
  await expect(matches.getByText(SCORE_ERROR)).toBeVisible();
  await expect(score).toHaveAttribute("aria-invalid", "true");
  await expectNoAlarmWording(page);

  await score.fill("6-4, 7-6 (5)");
  await matches.getByLabel(/Opponent level/).fill("4.5");
  await matches.getByRole("radiogroup", { name: /How you rated your play/ }).getByRole("radio", { name: "7", exact: true }).click();
  await expect(matches.getByLabel(/Match surface/)).toHaveValue("");
  await expect(matches.getByLabel(/Match surface/).locator("option:checked")).toHaveText("Same as the session (Clay)");
  await matches.getByRole("button", { name: "Done" }).click();
  await expect(matches.getByTestId("match-summary")).toHaveText("Won · 6-4 7-6(5) · vs 4.5 · Clay · Your rating 7/10");

  // Conditions are folded away (the stub heard none); open them and pick Hot and High humidity.
  const conditions = page.getByTestId("review-conditions");
  await expect(conditions).not.toHaveAttribute("open", "");
  await conditions.locator("summary").click();
  await conditions.getByRole("radio", { name: "Hot" }).click();
  await conditions.getByRole("radio", { name: "High humidity" }).click();
  await expect(conditions.locator("summary")).toContainText("Hot · High humidity");
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  await page.getByRole("button", { name: "Add to my body load" }).click();
  await expect(page).toHaveURL(/\/sessions\/[0-9a-f-]{36}$/);
  const sessionId = page.url().split("/").at(-1)!;

  // The detail: the match (stored normalised) and the conditions as chips.
  const stored = await page.request.get(`/api/v1/sessions/${sessionId}`);
  expect(((await stored.json()) as { matches: Array<{ score: string }> }).matches.map((m) => m.score)).toEqual(["6-4 7-6(5)"]);
  await expect(page.getByText(/1 activity · 1 match/)).toBeVisible();
  const detailMatches = page.getByRole("region", { name: "Matches" });
  await expect(detailMatches.getByTestId("match-summary")).toHaveText("Won · 6-4 7-6(5) · vs 4.5 · Clay · Your rating 7/10");
  const detailConditions = page.getByRole("region", { name: "Conditions" });
  await expect(detailConditions.getByRole("list", { name: "Conditions" }).getByRole("listitem")).toHaveText(["Hot", "High humidity"]);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // Edit the result: an invalid score is refused first, then Lost is saved.
  await detailMatches.getByRole("button", { name: "Edit match 1" }).click();
  const detailScore = detailMatches.getByLabel(/^Score/);
  await expect(detailScore).toHaveValue("6-4 7-6(5)");
  await detailScore.fill("6-4 7");
  await detailMatches.getByRole("button", { name: "Save match" }).click();
  await expect(detailMatches.getByText(SCORE_ERROR)).toBeVisible();
  await detailScore.fill("4-6 6-7(5)");
  await detailMatches.getByRole("radio", { name: "Lost" }).click();
  await detailMatches.getByRole("button", { name: "Save match" }).click();
  await expect(detailMatches.getByTestId("match-summary")).toHaveText("Lost · 4-6 6-7(5) · vs 4.5 · Clay · Your rating 7/10");
  await checkLoadScreen(page);

  // Phase 5 T0: clear the score (a result without a score is saved as null, never invented),
  // then mark the match Retired and say who retired; the chips appear only for a retirement.
  await detailMatches.getByRole("button", { name: "Edit match 1" }).click();
  await detailScore.fill("");
  await expect(detailMatches.getByRole("radiogroup", { name: /Who retired/ })).toHaveCount(0);
  await detailMatches.getByRole("button", { name: "Save match" }).click();
  await expect(detailMatches.getByTestId("match-summary")).toHaveText("Lost · no score · vs 4.5 · Clay · Your rating 7/10");
  await detailMatches.getByRole("button", { name: "Edit match 1" }).click();
  await detailMatches.getByRole("radio", { name: "Retired" }).click();
  await detailMatches.getByRole("radiogroup", { name: /Who retired/ }).getByRole("radio", { name: "Opponent retired" }).click();
  await expectNoSeriousAxeViolations(page);
  await detailMatches.getByRole("button", { name: "Save match" }).click();
  await expect(detailMatches.getByTestId("match-summary")).toHaveText("Retired · no score · opponent retired · vs 4.5 · Clay · Your rating 7/10");
  const retired = await page.request.get(`/api/v1/sessions/${sessionId}`);
  expect(((await retired.json()) as { matches: Array<{ score: string | null; result: string; retired_by: string | null }> }).matches).toMatchObject([
    { score: null, result: "retired", retired_by: "opponent" },
  ]);
  await checkLoadScreen(page);

  // History: the row counts the match; the Tournaments tab is one tap away.
  await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "History" }).click();
  await expect(page).toHaveURL(/\/history$/);
  const row = page.getByRole("link", { name: /1 activity, 1 match/ });
  await expect(row).toContainText("1 activity · 1 match");
  await expect(page.getByRole("tablist", { name: "History" }).getByRole("tab", { name: "Sessions" })).toHaveAttribute("aria-selected", "true");
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);
});
