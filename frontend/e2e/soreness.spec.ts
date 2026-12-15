import { expect, test, type Page } from "@playwright/test";
import { RUNNER_TIMEZONE, checkLoadScreen, checkScreen, expectNoSeriousAxeViolations, signUpViaApi } from "./helpers";

/** docs/API.md "Soreness and pain": the one backend constant the UI renders verbatim (AC3.4). */
const GUIDANCE_MESSAGE =
  "This may be worth having checked by a qualified professional, such as a physio or doctor. Zamor can't tell you what is causing it.";
/** The server's fixed reason sentences (`REASON_TEXT` in backend/app/services/soreness.py), rendered verbatim. */
const RATED_HIGH_TEXT = "You rated it 7 or more.";
const SEVERAL_DAYS_TEXT = "Logged on 3 or more days this week.";

type Guidance = { show: boolean; reasons: string[]; reason_details: Array<{ code: string; text: string }>; message: string | null };

/** `SorenessCreateResponse`: the entry, its guidance as of its date and as of today. */
type SorenessOut = {
  id: string;
  region_id: string | null;
  area: string | null;
  side: string | null;
  kind: string;
  severity: number;
  guidance: Guidance;
  guidance_today: Guidance;
};

/** "Log soreness or pain" -> the sheet -> an area in "Where?", kind, severity -> "Log it"; resolves to the API's answer. */
async function logInSheet(page: Page, areaName: string, kind: "Soreness" | "Pain", severity: number, date?: string): Promise<SorenessOut> {
  await page.getByRole("button", { name: "Log soreness or pain" }).click();
  const sheet = page.getByRole("dialog", { name: "Log soreness or pain" });
  await expect(sheet).toBeVisible();
  await expect(sheet).toContainText("Private unless you share it.");
  await sheet.getByLabel("Where?").selectOption({ label: areaName });
  await sheet.getByRole("radiogroup", { name: "What is it?" }).getByRole("radio", { name: kind, exact: true }).click();
  await sheet.getByRole("radiogroup", { name: "How much?" }).getByRole("radio", { name: String(severity), exact: true }).click();
  if (date) await sheet.getByLabel("Date").fill(date);
  await checkLoadScreen(page);
  const posted = page.waitForResponse((r) => r.url().endsWith("/api/v1/soreness") && r.request().method() === "POST");
  await sheet.getByRole("button", { name: "Log it" }).click();
  const response = await posted;
  expect(response.status()).toBe(201);
  await expect(sheet).toHaveCount(0);
  return (await response.json()) as SorenessOut;
}

/**
 * AC3.4 end to end on 375x812: pain rated 8 on one body area shows the server's guidance verbatim
 * (role status, with the server's reason); soreness rated 9 on another area, nothing ticked, does not. Both
 * entries appear in the Body list and on /you, where they can be deleted.
 */
test("pain 8 shows the API guidance verbatim; soreness 9 shows none; entries list on Body and /you and delete", async ({ page }) => {
  // The sheet defaults to the browser's today, which must not be in the athlete's future.
  await signUpViaApi(page, { timezone: RUNNER_TIMEZONE });
  await page.goto("/body");
  await expect(page.getByRole("heading", { name: "Muscle groups, estimated", exact: true })).toBeVisible();
  await expect(page.getByText("Nothing logged in the last 14 days.")).toBeVisible();

  // The button opens the sheet directly: the 18 body areas in "Where?", nothing to tap on the figure.
  await page.getByRole("button", { name: "Log soreness or pain" }).click();
  const opened = page.getByRole("dialog", { name: "Log soreness or pain" });
  await expect(opened.getByLabel("Where?").locator("option")).toHaveCount(19);
  await expect(opened.getByText("Symptoms during exercise")).toBeVisible();
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);
  await opened.getByRole("button", { name: "Close" }).click();
  await expect(opened).toHaveCount(0);

  // Pain 8 on the shoulder -> the guidance box, the API's message and reason verbatim.
  const pain = await logInSheet(page, "Shoulder", "Pain", 8);
  expect(pain.area).toBe("shoulder");
  expect(pain.guidance).toMatchObject({ show: true, reasons: ["rated_high"], reason_details: [{ code: "rated_high", text: RATED_HIGH_TEXT }], message: GUIDANCE_MESSAGE });
  expect(pain.guidance_today).toEqual(pain.guidance);
  await expect(page.getByTestId("soreness-logged")).toHaveText("Logged pain 8 of 10 for Shoulder.");
  const box = page.getByTestId("soreness-log-control").getByTestId("guidance-box");
  await expect(box).toBeVisible();
  await expect(box).toHaveAttribute("role", "status");
  await expect(box.getByTestId("guidance-message")).toHaveText(pain.guidance.message!);
  await expect(box.getByTestId("guidance-reasons")).toContainText("Shown because:");
  await expect(box.getByTestId("guidance-reasons").getByRole("listitem")).toHaveText([RATED_HIGH_TEXT]);
  // Pain is never drawn on the muscle figure: no marker, in the picture or in a region's name.
  await expect(page.locator("[data-testid^='region-marker-']")).toHaveCount(0);
  await expect(page.locator("[role='button'][data-region-id='shoulder']").first()).not.toHaveAttribute("aria-label", /see note below/);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // After a reload the save notice is gone, but "Soreness and pain" keeps the guidance verbatim.
  await page.reload();
  const section = page.getByRole("region", { name: "Soreness and pain" });
  await expect(section.getByTestId("guidance-message")).toHaveText(GUIDANCE_MESSAGE);
  await expect(section.getByTestId("guidance-box")).toContainText("Shoulder");
  await expect(page.getByTestId("soreness-log-control").getByTestId("guidance-box")).toHaveCount(0);
  await checkLoadScreen(page);

  // Soreness 9 on the knee, nothing ticked: a rating alone never shows the guidance for soreness.
  const soreness = await logInSheet(page, "Knee", "Soreness", 9);
  expect(soreness.guidance).toMatchObject({ show: false, reasons: [], reason_details: [], message: null });
  expect(soreness.guidance_today).toEqual(soreness.guidance);
  await expect(page.getByTestId("soreness-logged")).toHaveText("Logged soreness 9 of 10 for Knee.");
  await expect(page.getByTestId("soreness-log-control").getByTestId("guidance-box")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Soreness and pain" }).getByTestId("guidance-box")).toHaveCount(1);

  // Both entries in the Body list, newest first.
  const bodyList = page.getByRole("list", { name: "Soreness and pain, last 14 days" });
  await expect(bodyList.getByTestId("soreness-entry")).toHaveCount(2);
  await expect(bodyList.locator("[data-area-id='shoulder']")).toContainText("Pain · 8 of 10");
  await expect(bodyList.locator("[data-area-id='knee']")).toContainText("Soreness · 9 of 10");
  await checkLoadScreen(page);

  // /you lists them too, privately, and deletes one.
  await page.goto("/you");
  await expect(page.getByRole("heading", { level: 1, name: "You" })).toBeVisible();
  // Trim of 2026-12-03: no paragraph under the title; the method is one link away.
  await expect(page.getByText(/are private unless you share them/)).toHaveCount(0);
  await expect(page.getByTestId("you-science-link")).toHaveAttribute("href", "/science");
  // The shoulder guidance is on /you too, verbatim.
  await expect(page.getByTestId("soreness-guidance").getByTestId("guidance-message")).toHaveText(GUIDANCE_MESSAGE);
  const youList = page.getByRole("list", { name: "Soreness and pain, last 14 days" });
  await expect(youList.getByTestId("soreness-entry")).toHaveCount(2);
  // /you shows no load numbers, so it gets the stricter no-load wording rule.
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);

  const deleted = page.waitForResponse((r) => r.url().includes(`/api/v1/soreness/${pain.id}`) && r.request().method() === "DELETE");
  await youList.getByRole("button", { name: /^Delete pain for Shoulder on / }).click();
  expect((await deleted).status()).toBe(204);
  await expect(youList.getByTestId("soreness-entry")).toHaveCount(1);
  await expect(youList.locator("[data-area-id='shoulder']")).toHaveCount(0);

  // Back on Body the list agrees, and the remaining entry deletes there as well.
  await page.goto("/body");
  const after = page.getByRole("list", { name: "Soreness and pain, last 14 days" });
  await expect(after.getByTestId("soreness-entry")).toHaveCount(1);
  await after.getByRole("button", { name: /^Delete soreness for Knee/ }).click();
  await expect(page.getByText("Nothing logged in the last 14 days.")).toBeVisible();
});

/** The browser's today minus `days`, as `YYYY-MM-DD` (the sheet's date field uses the device timezone). */
async function browserDaysAgo(page: Page, days: number): Promise<string> {
  return page.evaluate((offset) => {
    const date = new Date();
    date.setDate(date.getDate() - offset);
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${String(date.getFullYear())}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
  }, days);
}

/**
 * Back-filled entry (AC3.4): mild pain on D-2 and D shows no guidance; back-filling D-1 makes
 * three days of the week. That entry's own guidance (as of D-1) does not apply, but its
 * `guidance_today` does: the save notice shows the guidance with the "3 or more days" reason
 * at once, and "Soreness and pain" on Body shows it too.
 */
test("back-filling a third day of pain shows the guidance with its reason in the save notice and the Body section", async ({ page }) => {
  await signUpViaApi(page, { timezone: RUNNER_TIMEZONE });
  await page.goto("/body");
  await expect(page.getByRole("heading", { name: "Muscle groups, estimated", exact: true })).toBeVisible();
  const today = await browserDaysAgo(page, 0);
  const yesterday = await browserDaysAgo(page, 1);
  const twoDaysAgo = await browserDaysAgo(page, 2);
  const section = page.getByRole("region", { name: "Soreness and pain" });

  const first = await logInSheet(page, "Knee", "Pain", 3, twoDaysAgo);
  expect(first.guidance.show).toBe(false);
  expect(first.guidance_today.show).toBe(false);
  const second = await logInSheet(page, "Knee", "Pain", 3, today);
  expect(second.guidance.show).toBe(false);
  expect(second.guidance_today.show).toBe(false);
  await expect(section.getByTestId("soreness-entry")).toHaveCount(2);
  await expect(section.getByTestId("guidance-box")).toHaveCount(0);

  const backfill = await logInSheet(page, "Knee", "Pain", 3, yesterday);
  expect(backfill.guidance.show).toBe(false);
  expect(backfill.guidance_today).toMatchObject({ show: true, reasons: ["several_days"], reason_details: [{ code: "several_days", text: SEVERAL_DAYS_TEXT }], message: GUIDANCE_MESSAGE });
  const notice = page.getByTestId("soreness-log-control").getByTestId("guidance-box");
  await expect(notice).toBeVisible();
  await expect(notice).toHaveAttribute("role", "status");
  await expect(notice.getByTestId("guidance-message")).toHaveText(GUIDANCE_MESSAGE);
  await expect(notice.getByTestId("guidance-reasons").getByRole("listitem")).toHaveText([SEVERAL_DAYS_TEXT]);
  await expect(section.getByTestId("soreness-entry")).toHaveCount(3);
  const box = section.getByTestId("guidance-box");
  await expect(box).toHaveCount(1);
  await expect(box.getByTestId("guidance-message")).toHaveText(GUIDANCE_MESSAGE);
  await expect(box.getByTestId("guidance-reasons").getByRole("listitem")).toHaveText([SEVERAL_DAYS_TEXT]);
  await expect(box).toContainText("Knee");
  await expect(page.locator("[data-testid^='region-marker-']")).toHaveCount(0);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // And it is still there after a reload.
  await page.reload();
  await expect(page.getByRole("region", { name: "Soreness and pain" }).getByTestId("guidance-message")).toHaveText(GUIDANCE_MESSAGE);
});
