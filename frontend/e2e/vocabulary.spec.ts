import { expect, test, type Page } from "@playwright/test";
import { RUNNER_TIMEZONE, checkLoadScreen, checkScreen, expectNoSeriousAxeViolations, signUpViaApi } from "./helpers";

/** The drill the stub parser cannot match (it names the activity after the whole text). */
const DRILL = "red-ball footwork";
/** How the backend stores it (`normalize_alias`). */
const DRILL_NORMALIZED = "red ball footwork";
const ACTIVITY = "Side-to-side groundstroke drill";

type ParseOut = {
  path: "llm" | "vocabulary" | "repeat";
  status: string;
  attempts: number;
  draft: {
    duration_min: number | null;
    activities: Array<{ name_raw: string; canonical_id: string | null; duration_min: number | null; assumptions: string[] }>;
    clarification: { question: string; options: string[] } | null;
  } | null;
};

/** Clicks `trigger` and resolves to the `POST /sessions/parse` answer it caused. */
async function parseVia(page: Page, trigger: () => Promise<void>): Promise<ParseOut> {
  const parsed = page.waitForResponse((r) => r.url().endsWith("/api/v1/sessions/parse") && r.request().method() === "POST");
  await trigger();
  const response = await parsed;
  expect(response.status()).toBe(200);
  return (await response.json()) as ParseOut;
}

/**
 * AC3.1 end to end on 375x812 against the stub backend: an unmatched drill is mapped on the
 * Decode screen with "Remember this" on and saved; /you lists the phrase; the exact phrase then
 * parses through the vocabulary path (no AI) with the saved activity, its quantity question is
 * answered without leaving that path, and the session saves. "Same as last time" then replays
 * that session through the repeat path.
 */
test("remember a phrase, match it again without AI, answer its question, then repeat the last session", async ({ page }) => {
  await signUpViaApi(page, { timezone: RUNNER_TIMEZONE });
  await page.goto("/today");
  const composer = page.getByLabel("What did you do today?");

  // 1. The model path: the stub cannot match the drill.
  await composer.fill(DRILL);
  const first = await parseVia(page, () => page.getByRole("button", { name: "Parse" }).click());
  expect(first.path).toBe("llm");
  expect(first.draft?.activities[0]?.canonical_id).toBeNull();
  await expect(page.getByRole("heading", { level: 1, name: "Decode session" })).toBeVisible();
  await expect(page.getByTestId("parse-path")).toHaveCount(0);
  const card = page.getByRole("listitem").filter({ hasText: "Activity 1" });
  await expect(card.getByText("Not recognised yet")).toBeVisible();

  // Map it with the picker; "Remember this" appears, on by default, and stays on.
  await card.getByRole("button", { name: "Help us understand this drill" }).click();
  const picker = page.getByRole("dialog", { name: "Help us understand this drill" });
  await picker.getByLabel("Search activities").fill("side");
  await picker.getByRole("button", { name: new RegExp(ACTIVITY) }).click();
  await expect(picker).toHaveCount(0);
  const remember = card.getByRole("checkbox", { name: `Remember “${DRILL}” as ${ACTIVITY}` });
  await expect(remember).toBeChecked();
  // The label says what it does; no helper sentence under it (trim of 2026-12-03).
  await expect(card.getByText("Next time you write it, it's matched straight away.")).toHaveCount(0);
  await checkLoadScreen(page);

  const vocabularySaved = page.waitForResponse((r) => r.url().endsWith("/api/v1/vocabulary") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Add to my body load" }).click();
  expect((await vocabularySaved).status()).toBe(201);
  await expect(page).toHaveURL(/\/sessions\/[0-9a-f-]{36}$/);

  // 2. /you lists the phrase as the backend normalised it, with the activity's name.
  await page.goto("/you");
  const phrases = page.getByRole("list", { name: "Saved phrases" });
  await expect(phrases.getByRole("listitem")).toHaveCount(1);
  await expect(phrases.getByRole("listitem").first()).toContainText(`“${DRILL_NORMALIZED}”`);
  await expect(phrases.getByRole("listitem").first()).toContainText(ACTIVITY);
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);

  // 3. The exact phrase again: the vocabulary path, no AI, the saved activity.
  await page.goto("/today");
  await expect(page.getByRole("group", { name: "Quick log" }).getByRole("button", { name: `Insert “${DRILL_NORMALIZED}”` })).toBeVisible();
  await page.getByLabel("What did you do today?").fill(DRILL);
  const second = await parseVia(page, () => page.getByRole("button", { name: "Parse" }).click());
  expect(second).toMatchObject({ path: "vocabulary", status: "success", attempts: 0 });
  expect(second.draft?.activities[0]?.canonical_id).toBe("tennis_side_to_side_drill");
  await expect(page.getByTestId("parse-path")).toHaveText("Matched from your saved phrases, no AI needed");
  const matched = page.getByRole("listitem").filter({ hasText: "Activity 1" });
  await expect(matched.getByRole("list", { name: `${ACTIVITY}: movements` })).toBeVisible();
  await expect(matched.getByText("Not recognised yet")).toHaveCount(0);
  await expect(matched.getByRole("button", { name: new RegExp(`Matched your saved phrase '${DRILL_NORMALIZED}'.*Tap to change`) })).toBeVisible();
  await checkLoadScreen(page);

  // Its quantity question: answering re-parses and stays on the vocabulary path.
  await expect(page.getByRole("heading", { name: "How long was it?" })).toBeVisible();
  const answered = await parseVia(page, () =>
    page.getByRole("group", { name: "Your answer" }).getByRole("button", { name: "30 min" }).click(),
  );
  expect(answered).toMatchObject({ path: "vocabulary", attempts: 0 });
  expect(answered.draft?.activities[0]).toMatchObject({ canonical_id: "tennis_side_to_side_drill", duration_min: 30 });
  expect(answered.draft?.clarification).toBeNull();
  await expect(page.getByTestId("parse-path")).toHaveText("Matched from your saved phrases, no AI needed");
  await expect(page.getByLabel("Total duration (min)")).toHaveValue("30");
  await page.getByLabel("Session RPE (0-10)").fill("5");
  await page.getByRole("button", { name: "Add to my body load" }).click();
  await expect(page).toHaveURL(/\/sessions\/[0-9a-f-]{36}$/);

  // 4. "Same as last time": the repeat path replays the session just saved.
  await page.goto("/today");
  const replay = await parseVia(page, () =>
    page.getByRole("group", { name: "Quick log" }).getByRole("button", { name: "Same as last time" }).click(),
  );
  expect(replay).toMatchObject({ path: "repeat", attempts: 0 });
  const copied = replay.draft?.activities[0];
  expect(copied).toMatchObject({ canonical_id: "tennis_side_to_side_drill", duration_min: 30 });
  expect(copied?.assumptions).toEqual([expect.stringMatching(/^Copied from your session on \d{4}-\d{2}-\d{2}$/)]);
  await expect(page.getByRole("heading", { level: 1, name: "Decode session" })).toBeVisible();
  await expect(page.getByTestId("parse-path")).toHaveText("Copied from your last session");
  await expect(page.getByRole("button", { name: /Copied from your session on \d{4}-\d{2}-\d{2}.*Tap to change/ })).toBeVisible();
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);
});
