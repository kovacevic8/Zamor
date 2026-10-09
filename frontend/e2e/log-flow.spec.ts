import { expect, test } from "@playwright/test";
import { checkLoadScreen, checkScreen, uniqueEmail } from "./helpers";

/**
 * AC1.10: log -> review -> correct -> save -> see in history, end to end on 375x812, against the
 * stub parser (one unmapped activity named after the text, confidence 0.4, one clarification
 * "What was this mostly?" with Hitting / Fitness / Mixed, duration from "45 min").
 */
test("log, review, correct, save, and see the session in history", async ({ page }) => {
  // Sign up through the form: a new athlete lands on /today.
  await page.goto("/signup");
  await page.getByLabel("Name").fill("Ana");
  await page.getByLabel("Email").fill(uniqueEmail("flow"));
  await page.getByLabel("Password").fill("correct horse battery");
  await page.getByLabel("Date of birth").fill("1995-05-05");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByRole("heading", { level: 1, name: "What did you do today?" })).toBeVisible();
  await checkScreen(page);

  // Log.
  const parseButton = page.getByRole("button", { name: "Parse" });
  await expect(parseButton).toBeDisabled();
  await page.getByLabel("What did you do today?").fill("45 min rallying, felt good");
  await expect(parseButton).toBeEnabled();
  await parseButton.click();

  // Review: one card named after the text, a confidence badge, the assumption, the clarification.
  await expect(page.getByRole("heading", { level: 1, name: "Review your session" })).toBeVisible();
  const card = page.getByRole("listitem").filter({ hasText: "Activity 1" });
  await expect(card).toHaveCount(1);
  await expect(card.getByLabel("Activity name")).toHaveValue("45 min rallying, felt good");
  await expect(card.getByText("Low confidence")).toBeVisible();
  await expect(card.getByText("Reported by you")).toBeVisible();
  await expect(card.getByText("Assumptions the parser made")).toBeVisible();
  await expect(card.getByText(/Stub parser used/)).toBeVisible();
  await expect(card.getByText("Not recognized", { exact: false })).toBeVisible();
  await expect(card.getByLabel("Duration (min)")).toHaveValue("45");

  const clarification = page.getByRole("group", { name: "Your answer" });
  await expect(page.getByRole("heading", { name: "What was this mostly?" })).toBeVisible();
  for (const option of ["Hitting", "Fitness", "Mixed"]) {
    await expect(clarification.getByRole("button", { name: option })).toBeVisible();
  }
  await expect(page.getByLabel("Total duration (min)")).toHaveValue("45");
  await checkScreen(page);

  // Correct: rename the activity and set its RPE.
  await card.getByLabel("Activity name").fill("Rallying");
  await card.getByLabel("RPE (0-10)").fill("6");

  // Save.
  await page.getByRole("button", { name: "Save session" }).click();
  await expect(page).toHaveURL(/\/sessions\/[0-9a-f-]{36}$/);
  const sessionUrl = page.url();

  // Detail shows the corrected activity.
  const detailCard = page.getByRole("listitem").filter({ hasText: "Rallying" });
  await expect(detailCard.getByRole("heading", { level: 3, name: "Rallying" })).toBeVisible();
  await expect(detailCard.getByText("RPE", { exact: true })).toBeVisible();
  await expect(detailCard.getByText("6", { exact: true })).toBeVisible();
  await expect(detailCard.getByText("Low confidence")).toBeVisible();
  await expect(page.getByText("No corrections yet.")).toBeVisible();
  // The detail shows the session's estimated load from Phase 2 on (AU is expected here).
  await expect(page.getByText("Estimated session load")).toBeVisible();
  await checkLoadScreen(page);

  // History lists it with date, duration and activity count.
  await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "History" }).click();
  await expect(page).toHaveURL(/\/history$/);
  const row = page.getByRole("link", { name: /45 min, 1 activity/ });
  await expect(row).toBeVisible();
  await expect(row).toContainText("Tennis");
  await expect(row).toContainText("45 min");
  await expect(row).toContainText("1 activity");
  await checkScreen(page);

  // Open it, edit the duration, save changes: the correction is listed.
  await row.click();
  await expect(page).toHaveURL(sessionUrl);
  // "Edit" on the activity card; the session card has its own "Edit session" (Phase 2).
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  const duration = page.getByLabel("Duration (min)");
  await expect(duration).toHaveValue("45");
  await duration.fill("50");
  await page.getByRole("button", { name: "Save changes" }).click();

  await expect(
    page.getByRole("status").filter({ hasText: "Changes saved. 1 correction recorded." }),
  ).toBeVisible();
  const corrections = page.getByRole("list", { name: "Corrections" });
  await expect(corrections).toContainText("Duration (min) 45 -> 50");
  await expect(corrections.locator("[data-field='duration_min']")).toHaveText("Duration (min)");
  await expect(page.getByRole("listitem").filter({ hasText: "Rallying" }).getByText("50 min")).toBeVisible();
  await checkLoadScreen(page);
});

test("a clarification answer re-parses and the draft stays saveable", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Name").fill("Ana");
  await page.getByLabel("Email").fill(uniqueEmail("clarify"));
  await page.getByLabel("Password").fill("correct horse battery");
  await page.getByLabel("Date of birth").fill("1995-05-05");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/today$/);

  await page.getByLabel("What did you do today?").fill("1h serves");
  await page.getByRole("button", { name: "Parse" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Review your session" })).toBeVisible();

  const hitting = page.getByRole("group", { name: "Your answer" }).getByRole("button", { name: "Hitting" });
  await hitting.click();
  await expect(hitting).toHaveAttribute("aria-pressed", "true");
  // The re-parsed draft carries the clarification line in the athlete's text.
  await expect(page.getByLabel("Activity name")).toHaveValue(/Clarification - What was this mostly\? Hitting/);
  await expect(page.getByRole("heading", { level: 1, name: "Review your session" })).toBeVisible();
  await expect(page.getByText("Reported by you").first()).toBeVisible();
  // The re-parsed review is a screen too: it must fit 375px and stay free of banned wording.
  await checkScreen(page);

  await page.getByRole("button", { name: "Back to text" }).click();
  await expect(page.getByLabel("What did you do today?")).toHaveValue(
    "1h serves\nClarification - What was this mostly? Hitting",
  );
});

test("session detail 404 shows a not-found state with a link back to history", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Name").fill("Ana");
  await page.getByLabel("Email").fill(uniqueEmail("notfound"));
  await page.getByLabel("Password").fill("correct horse battery");
  await page.getByLabel("Date of birth").fill("1995-05-05");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/today$/);

  await page.goto("/sessions/00000000-0000-0000-0000-000000000000");
  await expect(page.getByText("We couldn't find that session")).toBeVisible();
  await expect(page.getByRole("link", { name: "Back to History" })).toHaveAttribute("href", "/history");
  await checkLoadScreen(page);
});
