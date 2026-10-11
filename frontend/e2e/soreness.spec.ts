import { expect, test, type Page } from "@playwright/test";
import { RUNNER_TIMEZONE, checkLoadScreen, checkScreen, expectNoSeriousAxeViolations, signUpViaApi } from "./helpers";

/** docs/API.md "Soreness and pain": the one backend constant the UI renders verbatim (AC3.4). */
const GUIDANCE_MESSAGE =
  "This pain has been severe or has lasted several days. It may be worth talking to a qualified professional, such as a physio or doctor. Zamor can't tell you what is causing it.";

type Guidance = { show: boolean; reasons: string[]; message: string | null };

/** `SorenessCreateResponse`: the entry, its guidance as of its date and as of today. */
type SorenessOut = {
  id: string;
  region_id: string;
  kind: string;
  severity: number;
  guidance: Guidance;
  guidance_today: Guidance;
};

/** Log mode -> tap the region on the map -> kind, severity -> "Log it"; resolves to the API's answer. */
async function logOnMap(page: Page, regionId: string, kind: "Soreness" | "Pain", severity: number, date?: string): Promise<SorenessOut> {
  await page.getByRole("button", { name: "Log soreness or pain" }).click();
  await expect(page.getByText("Tap a region on the map to log soreness or pain there.")).toBeVisible();
  await page.locator(`[role='button'][data-region-id='${regionId}']`).click();
  const sheet = page.getByRole("dialog", { name: "Log soreness or pain" });
  await expect(sheet).toBeVisible();
  await expect(sheet).toContainText("Private unless you share it. You control who sees what on Sharing.");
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
 * AC3.4 end to end on 375x812: pain rated 8 on one region shows the server's guidance verbatim
 * (role status, with why it is shown); soreness rated 9 on another region never does. Both
 * entries appear in the Body list and on /you, where they can be deleted.
 */
test("pain 8 shows the API guidance verbatim; soreness 9 shows none; entries list on Body and /you and delete", async ({ page }) => {
  // The sheet defaults to the browser's today, which must not be in the athlete's future.
  await signUpViaApi(page, { timezone: RUNNER_TIMEZONE });
  await page.goto("/body");
  await expect(page.getByRole("heading", { name: "Estimated exposure by region" })).toBeVisible();
  await expect(page.getByText("Nothing logged in the last 14 days.")).toBeVisible();

  // Log mode: the map is the input; axe and the wording rules hold with the hint showing.
  await page.getByRole("button", { name: "Log soreness or pain" }).click();
  await expect(page.getByText("Tap a region on the map to log soreness or pain there.")).toBeVisible();
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);
  await page.getByRole("button", { name: "Cancel" }).click();

  // Pain 8 on the shoulder -> the guidance box, the API's message verbatim.
  const pain = await logOnMap(page, "shoulder", "Pain", 8);
  expect(pain.guidance).toEqual({ show: true, reasons: ["severe"], message: GUIDANCE_MESSAGE });
  expect(pain.guidance_today).toEqual(pain.guidance);
  await expect(page.getByTestId("soreness-logged")).toHaveText("Logged pain 8 of 10 for Shoulder.");
  const box = page.getByTestId("soreness-log-control").getByTestId("guidance-box");
  await expect(box).toBeVisible();
  await expect(box).toHaveAttribute("role", "status");
  await expect(box.getByTestId("guidance-message")).toHaveText(pain.guidance.message!);
  await expect(box.getByTestId("guidance-reasons")).toHaveText("Shown because of severe pain.");
  // The map marks the region in words as well as with the marker.
  await expect(page.locator("[role='button'][data-region-id='shoulder']")).toHaveAttribute("aria-label", /, see note below$/);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // After a reload the save notice is gone, but "Soreness and pain" keeps the guidance verbatim.
  await page.reload();
  const section = page.getByRole("region", { name: "Soreness and pain" });
  await expect(section.getByTestId("guidance-message")).toHaveText(GUIDANCE_MESSAGE);
  await expect(section.getByTestId("guidance-box")).toContainText("Shoulder");
  await expect(page.getByTestId("soreness-log-control").getByTestId("guidance-box")).toHaveCount(0);
  await checkLoadScreen(page);

  // Soreness 9 on the knee: soreness never triggers the guidance.
  const soreness = await logOnMap(page, "knee", "Soreness", 9);
  expect(soreness.guidance).toEqual({ show: false, reasons: [], message: null });
  expect(soreness.guidance_today).toEqual(soreness.guidance);
  await expect(page.getByTestId("soreness-logged")).toHaveText("Logged soreness 9 of 10 for Knee (incl. patellar tendon).");
  await expect(page.getByTestId("soreness-log-control").getByTestId("guidance-box")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Soreness and pain" }).getByTestId("guidance-box")).toHaveCount(1);

  // Both entries in the Body list, newest first.
  const bodyList = page.getByRole("list", { name: "Soreness and pain, last 14 days" });
  await expect(bodyList.getByTestId("soreness-entry")).toHaveCount(2);
  await expect(bodyList.locator("[data-region-id='shoulder']")).toContainText("Pain · 8 of 10");
  await expect(bodyList.locator("[data-region-id='knee']")).toContainText("Soreness · 9 of 10");
  await checkLoadScreen(page);

  // /you lists them too, privately, and deletes one.
  await page.goto("/you");
  await expect(page.getByRole("heading", { level: 1, name: "You" })).toBeVisible();
  await expect(
    page.getByText(
      "Your check-ins and soreness or pain entries are private unless you share them. You control who sees what on Sharing. Your weekly check-in averages (never your notes) help write “Your week in words”.",
    ),
  ).toBeVisible();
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
  await expect(youList.locator("[data-region-id='shoulder']")).toHaveCount(0);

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
 * Back-filled persistence (AC3.4): mild pain on D-2 and D shows no guidance; back-filling D-1
 * makes three consecutive days. That entry's own guidance (as of D-1) does not apply, but its
 * `guidance_today` does: the save notice shows the persistent guidance at once, and "Soreness
 * and pain" on Body shows it too.
 */
test("back-filling the missing day of pain shows the persistent guidance in the save notice and the Body section", async ({ page }) => {
  await signUpViaApi(page, { timezone: RUNNER_TIMEZONE });
  await page.goto("/body");
  await expect(page.getByRole("heading", { name: "Estimated exposure by region" })).toBeVisible();
  const today = await browserDaysAgo(page, 0);
  const yesterday = await browserDaysAgo(page, 1);
  const twoDaysAgo = await browserDaysAgo(page, 2);
  const section = page.getByRole("region", { name: "Soreness and pain" });

  const first = await logOnMap(page, "knee", "Pain", 3, twoDaysAgo);
  expect(first.guidance.show).toBe(false);
  expect(first.guidance_today.show).toBe(false);
  const second = await logOnMap(page, "knee", "Pain", 3, today);
  expect(second.guidance.show).toBe(false);
  expect(second.guidance_today.show).toBe(false);
  await expect(section.getByTestId("soreness-entry")).toHaveCount(2);
  await expect(section.getByTestId("guidance-box")).toHaveCount(0);

  const backfill = await logOnMap(page, "knee", "Pain", 3, yesterday);
  expect(backfill.guidance.show).toBe(false);
  expect(backfill.guidance_today).toEqual({ show: true, reasons: ["persistent"], message: GUIDANCE_MESSAGE });
  const notice = page.getByTestId("soreness-log-control").getByTestId("guidance-box");
  await expect(notice).toBeVisible();
  await expect(notice).toHaveAttribute("role", "status");
  await expect(notice.getByTestId("guidance-message")).toHaveText(GUIDANCE_MESSAGE);
  await expect(notice.getByTestId("guidance-reasons")).toHaveText("Shown because of pain on 3 or more consecutive days.");
  await expect(section.getByTestId("soreness-entry")).toHaveCount(3);
  const box = section.getByTestId("guidance-box");
  await expect(box).toHaveCount(1);
  await expect(box.getByTestId("guidance-message")).toHaveText(GUIDANCE_MESSAGE);
  await expect(box.getByTestId("guidance-reasons")).toHaveText("Shown because of pain on 3 or more consecutive days.");
  await expect(box).toContainText("Knee");
  await expect(page.locator("[role='button'][data-region-id='knee']")).toHaveAttribute("aria-label", /, see note below$/);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // And it is still there after a reload.
  await page.reload();
  await expect(page.getByRole("region", { name: "Soreness and pain" }).getByTestId("guidance-message")).toHaveText(GUIDANCE_MESSAGE);
});
