import { expect, test } from "@playwright/test";
import {
  RUNNER_TIMEZONE,
  createSessionViaApi,
  expectNoAlarmWording,
  expectNoSeriousAxeViolations,
  expectQuietLoadNumbers,
  localIsoDate,
  signUpViaApi,
  preferDetailedView
} from "./helpers";

/**
 * The desktop web app (docs/DESIGN.md section 16.4; design/zamor-handoff-v3 web-*.html): from
 * 1024px the primary navigation is a row of text links in the top bar (with Ask Zamor), the +
 * button gives way to the top bar's "Log a session" button, and Today, Body and Decode lay out
 * in columns on the open, card-free layout. Every other spec runs at 375px.
 */
test.use({ viewport: { width: 1440, height: 900 }, isMobile: false, hasTouch: false, deviceScaleFactor: 1 });

/** Nothing pushes the page wider than the window. */
async function expectNoHorizontalOverflow(page: import("@playwright/test").Page): Promise<void> {
  const widths = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth }));
  expect(widths.scroll, "page must not overflow horizontally").toBeLessThanOrEqual(widths.client);
}

test("desktop: navigation in the top bar, Log a session from any screen, and Today's numbers beside the body", async ({ page }) => {
  await preferDetailedView(page);
  await signUpViaApi(page, { display_name: "Ana", timezone: RUNNER_TIMEZONE });
  await createSessionViaApi(page, { session_date: localIsoDate(0), duration_min: 45, session_rpe: 6 });

  await page.goto("/today");
  await expect(page.getByRole("heading", { level: 1, name: "Your body this week" })).toBeVisible();

  // One primary navigation, at the top, with the four tabs and Ask Zamor, and no + button in it.
  const nav = page.getByRole("navigation", { name: "Primary" });
  await expect(nav).toHaveCount(1);
  await expect(nav.getByRole("link")).toHaveText(["Today", "Body", "Trends", "History", "Ask Zamor"]);
  await expect(nav.getByRole("link", { name: "Today" })).toHaveAttribute("aria-current", "page");
  const navBox = await nav.boundingBox();
  expect(navBox?.y ?? 999).toBeLessThan(80);
  // The way to log is one visible "Log a session" link, in the top bar (the tab bar's + is not shown).
  const log = page.getByRole("link", { name: "Log a session" });
  await expect(log).toHaveCount(1);
  await expect(log).toBeVisible();
  expect((await log.boundingBox())?.y ?? 999).toBeLessThan(80);
  // No dock at the bottom any more.
  await expect(page.getByRole("link", { name: "Tell Zamor what you trained…" })).toHaveCount(0);

  // The blocks rise in on enter: measure once the enter animations have ended.
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((animation) => animation.effect?.getComputedTiming().iterations !== Infinity)
        .map((animation) => animation.finished.catch(() => undefined)),
    ),
  );
  // Side by side: the weekly total on the left, the body on the right, overlapping vertically.
  // Polled: on a busy machine the columns can still be settling (data, the figure) when first measured.
  await expect
    .poll(async () => {
      const overall = await page.getByRole("region", { name: "Overall load" }).boundingBox();
      const body = await page.getByTestId("body-card").boundingBox();
      return Boolean(overall && body && body.x > overall.x + overall.width - 1 && body.y < overall.y + overall.height && overall.y < body.y + body.height);
    })
    .toBe(true);
  // The briefing is still on Today (Detailed), under the body.
  await expect(page.getByTestId("briefing-card")).toBeVisible();
  await expect(page.getByTestId("week-bars").getByRole("img")).toHaveAttribute("aria-label", /Day by day this week: .*270 AU/);
  expect(await expectQuietLoadNumbers(page)).toBeGreaterThan(0);
  await expectNoHorizontalOverflow(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);

  // "Log a session" opens the composer from any screen; Ask Zamor is a link of the navigation.
  await nav.getByRole("link", { name: "Trends" }).click();
  await expect(page).toHaveURL(/\/trends/);
  await expect(page.getByRole("heading", { level: 1, name: "Trends" })).toBeVisible();
  await expect(nav.getByRole("link", { name: "Trends" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByText("Weekly total", { exact: true })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await expectNoSeriousAxeViolations(page);

  await log.click();
  await expect(page).toHaveURL(/\/today#log$/);
  await expect(page.getByLabel("What did you do today?")).toBeFocused();

  await nav.getByRole("link", { name: "Ask Zamor" }).click();
  await expect(page).toHaveURL(/\/ask$/);
  await expect(nav.getByRole("link", { name: "Ask Zamor" })).toHaveAttribute("aria-current", "page");
  await expectNoHorizontalOverflow(page);

  await page.goto("/body");
  await expect(page.getByRole("heading", { level: 1, name: "Body load" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Muscle groups, estimated" })).toBeVisible();
  await expectNoHorizontalOverflow(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);
});
