import { expect, test, type Page } from "@playwright/test";
import { SAFE_FALLBACK } from "../src/test/wording";
import { RUNNER_TIMEZONE, checkLoadScreen, expectNoAlarmWording, expectNoSeriousAxeViolations, signUpViaApi } from "./helpers";

const LABEL = "Written by AI from your logged sessions and check-ins";

type ReportOut = {
  week_start: string;
  status: "ok" | "fallback" | "unavailable";
  paragraphs: Array<{ text: string; session_ids: string[] }>;
  model: string | null;
  prompt_version: string;
  generated_at: string | null;
  errors: string[];
  label: string;
};

/** Logs "45 min rallying" at session RPE 6 (270 AU) through the composer; resolves to the session id. */
async function logSession(page: Page): Promise<string> {
  await page.goto("/today");
  await page.getByLabel("What did you do today?").fill("45 min rallying");
  await page.getByRole("button", { name: "Parse" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Decode session" })).toBeVisible();
  await page.getByLabel("Session RPE (0-10)").fill("6");
  await page.getByRole("button", { name: "Add to my body load" }).click();
  await expect(page).toHaveURL(/\/sessions\/[0-9a-f-]{36}$/);
  return page.url().split("/").at(-1)!;
}

/** Trends, Detailed, with the narrative card loaded; resolves to the card. */
async function openNarrative(page: Page) {
  await page.goto("/trends");
  await expect(page.getByText("Weekly total", { exact: true })).toBeVisible();
  await page.getByRole("tab", { name: "Detailed" }).click();
  const card = page.getByRole("region", { name: "Your week in words" });
  await expect(card).toBeVisible();
  return card;
}

/**
 * AC3.5 (UI) end to end on 375x812 with the stub narrator: after a saved session the Trends
 * Detailed view shows "Your week in words" with the AI label, the narrator's text and a citation
 * chip that opens the cited session. Mocked responses (`page.route`) cover the two states the
 * stub never produces: a `fallback` report (the API's SAFE_FALLBACK above "The numbers above are
 * still yours.") and the 429 of a fourth regeneration.
 */
test.describe("weekly narrative", () => {
  test("shows the stub narrative with its label and a citation chip linking to the session", async ({ page }) => {
    await signUpViaApi(page, { timezone: RUNNER_TIMEZONE });
    const sessionId = await logSession(page);

    const reportResponse = page.waitForResponse((r) => r.url().includes("/api/v1/reports/weekly?start=") && r.request().method() === "GET");
    const card = await openNarrative(page);
    const report = (await (await reportResponse).json()) as ReportOut;
    expect(report).toMatchObject({ status: "ok", model: "stub", label: LABEL, errors: [] });
    expect(report.paragraphs[0]?.session_ids).toEqual([sessionId]);

    await expect(card.getByRole("heading", { level: 2, name: "Your week in words" })).toBeVisible();
    await expect(card.getByText(LABEL)).toBeVisible();
    const paragraphs = card.getByTestId("narrative-paragraphs");
    await expect(paragraphs).toContainText("This week you logged 1 session, an estimated total of 270 AU. (Written by the stub narrator.)");
    await expect(paragraphs.getByText(report.paragraphs[0]!.text, { exact: true })).toBeVisible();
    await expect(card.getByTestId("narrative-generated-at")).toContainText("Written ");

    const chip = card.getByTestId("citation-chip");
    await expect(chip).toHaveCount(1);
    await expect(chip).toHaveAttribute("href", `/sessions/${sessionId}`);
    await expect(chip).toContainText("Tennis");
    await checkLoadScreen(page);
    await expectNoSeriousAxeViolations(page);

    await chip.click();
    await expect(page).toHaveURL(new RegExp(`/sessions/${sessionId}$`));
    await expect(page.getByText("Session load", { exact: true })).toBeVisible();
  });

  test("a fallback report shows SAFE_FALLBACK above the numbers note; a 429 on regenerate says when to try again", async ({ page }) => {
    await signUpViaApi(page, { timezone: RUNNER_TIMEZONE });
    const sessionId = await logSession(page);

    // The real report, turned into the fallback the backend sends when the checker rejects the text.
    await page.route("**/api/v1/reports/weekly?start=*", async (route) => {
      const real = await route.fetch();
      const report = (await real.json()) as ReportOut;
      const fallback: ReportOut = {
        ...report,
        status: "fallback",
        paragraphs: [{ text: SAFE_FALLBACK, session_ids: [sessionId] }],
        errors: ["paragraphs[0]: safety:diagnosis"],
      };
      await route.fulfill({ response: real, json: fallback });
    });
    await page.route("**/api/v1/reports/weekly/regenerate?start=*", (route) =>
      route.fulfill({
        status: 429,
        headers: { "Retry-After": "3600" },
        json: { detail: { code: "regenerate_limit", message: "You have regenerated this week's report 3 times today." } },
      }),
    );

    const card = await openNarrative(page);
    const fallback = card.getByTestId("narrative-fallback");
    await expect(fallback).toBeVisible();
    const lines = fallback.locator("p");
    await expect(lines).toHaveCount(2);
    // The API's text verbatim, then the note: the week's numbers above the card stay.
    await expect(lines.nth(0)).toHaveText(SAFE_FALLBACK);
    await expect(lines.nth(1)).toHaveText("The numbers above are still yours.");
    await expect(card.getByTestId("narrative-paragraphs")).toHaveCount(0);
    await expect(card.getByText(LABEL)).toBeVisible();
    await expect(page.getByText("Weekly total", { exact: true })).toBeVisible();
    // The exact SAFE_FALLBACK string is the only exemption from the wording rule.
    await checkLoadScreen(page);
    await expectNoSeriousAxeViolations(page);

    await card.getByRole("button", { name: "Regenerate" }).click();
    const notice = card.getByTestId("regenerate-notice");
    await expect(notice).toHaveText("You can regenerate again tomorrow.");
    await expect(notice).toHaveAttribute("role", "status");
    await expect(card.getByRole("button", { name: "Regenerate" })).toBeDisabled();
    // The fallback stays on screen.
    await expect(lines.nth(0)).toHaveText(SAFE_FALLBACK);
    await expectNoAlarmWording(page);
  });
});
