import { expect, test } from "@playwright/test";
import {
  RUNNER_TIMEZONE,
  checkLoadScreen,
  checkScreen,
  expectNoAlarmWording,
  expectNoSeriousAxeViolations,
  localIsoDate,
  mondayOf,
  signUpViaApi,
} from "./helpers";

const EXPLAIN = "How was this calculated?";
const EXPERT = "expert estimate, not yet reviewed";
const SURFACE_NOTE = `Includes a surface adjustment (${EXPERT})`;

/**
 * Phase 4 load depth end to end on 375x812 with the stub parser: a clay serve session mapped to
 * Serve practice on the detail with a count of 80 -> the Trends Serves card shows 80 serves; the
 * shoulder detail shows the dominant-side split with the expert-estimate flag while the dominant
 * hand is set, and the link to /you once it is cleared; the explain sheet shows the clay factor;
 * the session load card shows the session's split; Trends and the knee (serve practice has knee
 * impact, which clay adjusts) carry the surface-adjusted note, the shoulder does not.
 */
test("serves on Trends, the dominant-side split and the surface factor", async ({ page }) => {
  await signUpViaApi(page, { timezone: RUNNER_TIMEZONE, handedness: "right" });
  await page.goto("/today");
  await page.getByLabel("What did you do today?").fill("20 min serve basket on clay");
  await page.getByRole("button", { name: "Parse" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Decode session" })).toBeVisible();
  await page.locator("#review-session-surface").selectOption("clay");
  await page.getByLabel("Session RPE (0-10)").fill("6");
  await page.getByRole("button", { name: "Add to my body load" }).click();
  await expect(page).toHaveURL(/\/sessions\/[0-9a-f-]{36}$/);

  // The stub matches nothing: map the drill to Serve practice on the detail and add the count.
  const card = page.getByRole("listitem").filter({ hasText: "Activity 1" });
  await card.getByRole("button", { name: "Help us understand this drill" }).click();
  const picker = page.getByRole("dialog", { name: "Help us understand this drill" });
  await picker.getByLabel("Search activities").fill("serve");
  await picker.getByRole("list", { name: "Activities" }).getByRole("button", { name: /Serve practice/ }).click();
  await expect(picker).toHaveCount(0);
  const more = page.getByTestId("more-fields");
  if ((await more.getAttribute("open")) === null) await more.locator("summary").click();
  await page.locator("input[name='count']").fill("80");
  await page.locator("input[name='count_unit']").fill("serves");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Changes saved." })).toBeVisible();
  await expect(page.getByRole("list", { name: "Corrections" })).toContainText("tennis_serve_practice");
  await checkLoadScreen(page);

  // The explain sheet: the clay factor on the tennis activity, flagged as an unreviewed estimate.
  await page.getByRole("region", { name: "Estimated load" }).getByRole("button", { name: EXPLAIN }).click();
  const sheet = page.getByRole("dialog", { name: EXPLAIN });
  await expect(sheet.getByText(new RegExp(`^Clay: impact x0\\.9.*, ${EXPERT}$`))).toBeVisible();
  await expect(sheet.getByText(`Dominant-side share: 90%, ${EXPERT}`)).toBeVisible();
  await expectNoAlarmWording(page);
  await sheet.getByRole("button", { name: "Done" }).click();

  // The session load card: the shoulder's split with its confidence and the expert-estimate flag.
  const sessionSplit = page.getByTestId("session-side-split");
  const sessionShoulder = sessionSplit.locator('[data-region-id="shoulder"]');
  await expect(sessionShoulder.getByTestId("side-split-text")).toHaveText(
    /^About \d+% of this estimated tennis load was on your dominant \(right\) side$/,
  );
  await expect(sessionShoulder).toContainText(/confidence/i);
  await expect(sessionShoulder.getByText("Expert estimate, not yet reviewed")).toBeVisible();
  await expectNoSeriousAxeViolations(page);

  // Trends: the Serves card, a reported count with its confidence and source, 80 on today.
  const weekStart = mondayOf(localIsoDate(0));
  await page.goto(`/trends?start=${weekStart}`);
  const serves = page.getByRole("region", { name: "Serves" });
  await expect(serves.getByTestId("serves-total")).toHaveText("80 serves");
  await expect(serves.getByText("A count from your log, not a load estimate.", { exact: false })).toBeVisible();
  await expect(serves).toContainText(/confidence/i);
  await expect(serves.getByText("Reported by you")).toBeVisible();
  await expect(serves.getByRole("list", { name: "Serves by day" }).getByTestId("serve-day")).toHaveCount(7);
  await expect(serves.getByRole("list", { name: "Serves by day" }).getByText(/: 80 serves$/)).toHaveCount(1);
  // The week includes a clay-adjusted estimate: one neutral note.
  await expect(page.getByTestId("surface-adjusted-note")).toHaveText(SURFACE_NOTE);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // Shoulder detail: the split sentence, its confidence and the expert-estimate flag.
  await page.goto(`/body?start=${weekStart}&region=shoulder`);
  const shoulder = page.getByRole("region", { name: "Shoulder" });
  await expect(shoulder.getByRole("heading", { level: 1, name: "Shoulder" })).toBeVisible();
  const split = page.getByTestId("side-split");
  await expect(split.getByTestId("side-split-text")).toHaveText(/^About \d+% of this estimated tennis load was on your dominant \(right\) side$/);
  await expect(split).toContainText(/confidence/i);
  await expect(split.getByText("Expert estimate, not yet reviewed")).toBeVisible();
  // Serve practice reaches the shoulder through no load type clay changes.
  await expect(shoulder.getByTestId("surface-adjusted-note")).toHaveCount(0);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // The knee's impact was adjusted for clay: its detail says so.
  await page.goto(`/body?start=${weekStart}&region=knee`);
  const knee = page.getByRole("region", { name: "Knee" });
  await expect(knee.getByRole("heading", { level: 1, name: "Knee" })).toBeVisible();
  await expect(knee.getByTestId("surface-adjusted-note")).toHaveText(SURFACE_NOTE);
  await checkLoadScreen(page);

  // Clear the dominant hand on /you: the split gives way to a link back to /you.
  await page.goto("/you");
  const hand = page.getByRole("radiogroup", { name: "Dominant hand" });
  await expect(hand.getByRole("radio", { name: "Right" })).toHaveAttribute("aria-checked", "true");
  await hand.getByRole("radio", { name: "Not said" }).click();
  await expect
    .poll(async () => ((await (await page.request.get("/api/v1/auth/me")).json()) as { athlete: { handedness: string | null } }).athlete.handedness)
    .toBeNull();
  await checkScreen(page);
  await page.goto(`/body?start=${weekStart}&region=shoulder`);
  const prompt = page.getByTestId("side-split").getByRole("link", { name: "Set your dominant hand on You to see the split" });
  await expect(prompt).toHaveAttribute("href", "/you");
  await expect(page.getByTestId("side-split-text")).toHaveCount(0);
  await checkLoadScreen(page);
  await prompt.click();
  await expect(page).toHaveURL(/\/you$/);
});
