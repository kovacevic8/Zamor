import { expect, test, type Page } from "@playwright/test";
import {
  RUNNER_TIMEZONE,
  checkLoadScreen,
  checkScreen,
  expectNoSeriousAxeViolations,
  mondayOf,
  localIsoDate,
  signUpViaApi,
  uniqueEmail,
} from "./helpers";

/** Words that only a tennis athlete should ever read in navigation, prompts or examples. */
const TENNIS_WORDS = /\btennis\b|\bserves?\b|tournament|racket|\bclay\b|dominant hand/i;

/**
 * The page's text without the sport choices themselves: `<select>` options (the sport and
 * surface lists name every sport) and the sport picker's chips on /you, where "Tennis" is a
 * legitimate option, not a tennis prompt.
 */
async function textWithoutSportChoices(page: Page): Promise<string> {
  return page.evaluate(() => {
    const clone = document.body.cloneNode(true) as HTMLElement;
    const dropped = "script, style, noscript, template, select, [data-testid='sports-setting'], [data-testid$='-secondary-sports']";
    for (const node of clone.querySelectorAll(dropped)) node.remove();
    return clone.textContent ?? "";
  });
}

/**
 * Phase 7, AC7.2 (docs/ROADMAP.md): a non-tennis athlete sees no tennis-specific navigation,
 * prompts or examples. A swimmer signs up through the form (main sport required, other sports as
 * chips), then Today, History, Trends, Body, the Decode screen and /you carry nothing about
 * tennis: no Tournaments tab, no serves card, no dominant-hand or equipment section, no court
 * surface picker, and the composer's examples are swimming lines.
 */
test("a swimmer signs up and sees no tennis navigation, prompts or examples", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Name").fill("Mia");
  await page.getByLabel("Email").fill(uniqueEmail("swimmer"));
  await page.getByLabel("Password").fill("correct horse battery");
  await page.getByLabel("Date of birth").fill("1998-02-02");
  await page.getByLabel("Timezone").fill(RUNNER_TIMEZONE);

  // The main sport is required: submitting without one says so and sends nothing.
  await page.getByRole("checkbox", { name: /I agree to the Terms/ }).check();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Choose your main sport.")).toBeVisible();
  await expect(page).toHaveURL(/\/signup$/);

  await page.getByLabel("Main sport", { exact: true }).selectOption("swimming");
  const others = page.getByRole("group", { name: "Other sports you train" });
  await others.getByRole("checkbox", { name: /^Strength/ }).check();
  await others.getByRole("checkbox", { name: /^Running/ }).check();
  // The main sport cannot also be an other sport.
  await expect(others.getByRole("checkbox", { name: /^Swimming/ })).toBeDisabled();
  await expectNoSeriousAxeViolations(page);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/today$/);

  // Today: the composer's examples are the swimmer's, not tennis lines.
  const box = page.getByLabel("What did you do today?");
  await expect(box).toHaveAttribute("placeholder", /3,000 m freestyle/);
  await expect(box).toHaveAttribute("placeholder", /45 min easy run|Squats 4x5/);
  await expect(box).not.toHaveAttribute("placeholder", TENNIS_WORDS);
  expect(await textWithoutSportChoices(page)).not.toMatch(TENNIS_WORDS);
  await checkLoadScreen(page);

  // Decode: no court surface picker, no matches editor. (The stub parser proposes "tennis" as the
  // sport for everyone; the swimmer corrects that parsed field, as the review lets them.)
  await box.fill("3,000 m freestyle, 60 min, moderate");
  await page.getByRole("button", { name: "Parse" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Decode session" })).toBeVisible();
  await expect(page.locator("#review-session-surface")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Matches" })).toHaveCount(0);
  await page.locator("#review-session-sport").selectOption("swimming");
  expect(await textWithoutSportChoices(page)).not.toMatch(/tournament|racket|\bclay\b|\bserves?\b/i);
  await page.getByLabel("Session RPE (0-10)").fill("5");
  await page.getByRole("button", { name: "Add to my body load" }).click();
  await expect(page).toHaveURL(/\/sessions\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("heading", { name: "Matches" })).toHaveCount(0);
  await expect(page.getByText("Surface", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Swimming", { exact: true })).toBeVisible();

  // History: sessions only, no Tournaments tab (even when the link asks for it).
  await page.goto("/history?tab=tournaments");
  await expect(page.getByRole("heading", { level: 1, name: "History" })).toBeVisible();
  await expect(page.getByRole("listitem").first()).toBeVisible();
  await expect(page.getByRole("tab")).toHaveCount(0);
  expect(await textWithoutSportChoices(page)).not.toMatch(TENNIS_WORDS);
  await checkScreen(page);

  // Trends: no serves card.
  await page.goto(`/trends?start=${mondayOf(localIsoDate(0))}`);
  await expect(page.getByText("Weekly total", { exact: true })).toBeVisible();
  await expect(page.getByTestId("serves-card")).toHaveCount(0);
  expect(await textWithoutSportChoices(page)).not.toMatch(TENNIS_WORDS);
  await checkLoadScreen(page);

  // Body, shoulder detail: no "set your dominant hand" prompt (the swimmer never set a hand).
  await page.goto(`/body?start=${mondayOf(localIsoDate(0))}&region=shoulder`);
  await expect(page.getByRole("heading", { level: 1, name: "Shoulder" })).toBeVisible();
  await expect(page.getByTestId("side-split")).toHaveCount(0);
  expect(await textWithoutSportChoices(page)).not.toMatch(TENNIS_WORDS);

  // /you: the sports section with the stored choice; no dominant hand, no equipment.
  await page.goto("/you");
  await expect(page.getByRole("heading", { level: 2, name: "Your sports" })).toBeVisible();
  await expect(page.getByLabel("Main sport", { exact: true })).toHaveValue("swimming");
  const stored = page.getByRole("group", { name: "Other sports you train" });
  await expect(stored.getByRole("checkbox", { name: /^Strength/ })).toBeChecked();
  await expect(stored.getByRole("checkbox", { name: /^Running/ })).toBeChecked();
  await expect(page.getByRole("heading", { name: "Dominant hand" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Equipment" })).toHaveCount(0);
  // The sport picker is the only place "Tennis" may appear on /you: as a choice.
  expect(await textWithoutSportChoices(page)).not.toMatch(TENNIS_WORDS);
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);

  // Sharing: the "Matches" opt-in is not offered (training, load, the two health-related ones and,
  // Phase 7b for adults, restriction summaries for the default coach role).
  await page.goto("/you/sharing");
  await page.getByRole("button", { name: "Share with someone" }).click();
  const form = page.getByTestId("grant-form");
  await expect(form.locator("[data-category]")).toHaveCount(5);
  await expect(form.getByRole("checkbox", { name: /^Matches/ })).toHaveCount(0);
  expect(await textWithoutSportChoices(page)).not.toMatch(TENNIS_WORDS);

  // Plans: the title hint's example is not a tennis one.
  await page.goto("/plans");
  await page.getByRole("button", { name: "Plan a session" }).click();
  await expect(page.getByText("For example “Tuesday intervals”.")).toBeVisible();
  expect(await textWithoutSportChoices(page)).not.toMatch(TENNIS_WORDS);

  // Your data: the export list does not name matches, tournaments or equipment.
  await page.goto("/you/data");
  // The list sits behind a "What's included" disclosure (trim of 2026-12-03).
  await page.getByTestId("export-includes-disclosure").locator("summary").click();
  await expect(page.getByTestId("export-includes")).toBeVisible();
  expect(await textWithoutSportChoices(page)).not.toMatch(TENNIS_WORDS);
  await expect(page.getByTestId("export-includes")).not.toContainText(/matches|tournaments|equipment/);
});

/**
 * AC7.2, the other half: a tennis athlete sees exactly what they saw before Phase 7, including
 * the Tournaments tab, the serves card, the dominant-hand and equipment sections, the court
 * surface picker and the matches editor.
 */
test("a tennis player still sees matches, tournaments, equipment, serves and the surface picker", async ({ page }) => {
  await signUpViaApi(page, { timezone: RUNNER_TIMEZONE, handedness: "right" });

  await page.goto("/today");
  const box = page.getByLabel("What did you do today?");
  await expect(box).toHaveAttribute("placeholder", /90 min on clay, side to side drills/);
  await box.fill("60 min rallying");
  await page.getByRole("button", { name: "Parse" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Decode session" })).toBeVisible();
  await expect(page.locator("#review-session-surface")).toBeVisible();
  await expect(page.getByRole("region", { name: "Matches" })).toBeVisible();

  await page.goto("/history?tab=tournaments");
  await expect(page.getByRole("tab", { name: "Tournaments" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("button", { name: "Add a tournament" })).toBeVisible();

  await page.goto(`/trends?start=${mondayOf(localIsoDate(0))}`);
  await expect(page.getByText("Weekly total", { exact: true })).toBeVisible();
  await expect(page.getByTestId("serves-card")).toBeVisible();

  await page.goto("/you/sharing");
  await page.getByRole("button", { name: "Share with someone" }).click();
  await expect(page.getByTestId("grant-form").getByRole("checkbox", { name: /^Matches/ })).toBeVisible();

  await page.goto("/plans");
  await page.getByRole("button", { name: "Plan a session" }).click();
  await expect(page.getByText("For example “Serve block”.")).toBeVisible();

  await page.goto("/you/data");
  await expect(page.getByTestId("export-includes")).toContainText("matches, tournaments, equipment");

  await page.goto("/you");
  await expect(page.getByRole("heading", { level: 2, name: "Your sports" })).toBeVisible();
  await expect(page.getByLabel("Main sport", { exact: true })).toHaveValue("tennis");
  await expect(page.getByRole("heading", { name: "Dominant hand" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Equipment" })).toBeVisible();

  // Changing sports on /you switches the tennis sections off, and tennis as an other sport back on.
  await page.getByLabel("Main sport", { exact: true }).selectOption("running");
  await page.getByRole("button", { name: "Save sports" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Sports saved." })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Dominant hand" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Equipment" })).toHaveCount(0);
  await page.getByRole("group", { name: "Other sports you train" }).getByRole("checkbox", { name: /^Tennis/ }).check();
  await page.getByRole("button", { name: "Save sports" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Sports saved." })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Dominant hand" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Equipment" })).toBeVisible();
  await checkScreen(page);
});

/** The signup form shows the API's `sports_conflict` in plain words (the device check is bypassed via the API). */
test("the API's sports_conflict answer is plain text", async ({ page }) => {
  const legal = await page.request.get("/api/v1/legal");
  const versions = (await legal.json()) as { terms_version: string; privacy_version: string };
  const response = await page.request.post("/api/v1/auth/signup", {
    data: {
      email: uniqueEmail("conflict"),
      password: "correct horse battery",
      display_name: "Ana",
      date_of_birth: "1995-05-05",
      primary_sport: "golf",
      secondary_sports: ["golf"],
      timezone: "UTC",
      units: "metric",
      accepted_terms_version: versions.terms_version,
      accepted_privacy_version: versions.privacy_version,
    },
  });
  expect(response.status()).toBe(422);
  const body = (await response.json()) as { detail: { code: string; message: string } };
  expect(body.detail.code).toBe("sports_conflict");
  expect(body.detail.message).toBe("Your main sport is already covered. Pick other sports as secondary sports.");
});
