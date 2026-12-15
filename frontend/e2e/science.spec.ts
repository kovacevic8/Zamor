import { expect, test } from "@playwright/test";
import { AUTH_COOKIE } from "../src/proxy";
import { expectFitsViewport, expectNoAlarmWording, expectNoSeriousAxeViolations } from "./helpers";

/**
 * The Science page (`/science`, owner 2026-12-03): the one place for the method, the evidence
 * and the limits. Public: it opens without the auth cookie and with it, fits the viewport,
 * carries no alarm wording, passes axe, and has the section ids the app and the landing page
 * link to.
 */
const IDS = ["session-load", "body-regions", "muscles-tendons", "levels", "trends", "limits", "sources"];

test("opens signed out at 375px: title, the seven sections, no alarm wording, fits, axe clean", async ({ page }) => {
  await page.goto("/science");
  await expect(page).toHaveURL(/\/science$/);
  await expect(page).toHaveTitle("Science · Zamor");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Science");
  await expect(page.getByText("How each number is worked out, what it rests on, and where it stops.")).toBeVisible();
  expect(await page.locator("main section[id]").evaluateAll((sections) => sections.map((section) => section.id))).toEqual(IDS);
  // The header keeps its one action on a phone.
  await expect(page.getByRole("banner").getByRole("link", { name: "Get early access" })).toBeVisible();
  await expect(page.getByText("BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International", { exact: false })).toBeVisible();
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);
});

test("a link to a section lands on it, and the landing page links here", async ({ page }) => {
  await page.goto("/science#muscles-tendons");
  await expect(page.getByRole("heading", { level: 2, name: "Muscles and tendons" })).toBeInViewport();
  await page.goto("/");
  await page.getByRole("contentinfo").getByRole("link", { name: "How Zamor works" }).click();
  await expect(page).toHaveURL(/\/science$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Science");
});

test.describe("at 1280px", () => {
  test.use({ viewport: { width: 1280, height: 900 }, isMobile: false, hasTouch: false, deviceScaleFactor: 1 });

  test("signed in it is the same page, with the way back into the app instead of the public links", async ({ page, context, baseURL }) => {
    // The proxy only checks that the cookie is there; the page calls no API.
    await context.addCookies([{ name: AUTH_COOKIE, value: "present", url: baseURL! }]);
    await page.goto("/science#limits");
    await expect(page).toHaveURL(/\/science#limits$/);
    await expect(page.getByRole("heading", { level: 2, name: "Limits" })).toBeInViewport();
    const banner = page.getByRole("banner");
    await expect(banner.getByRole("link", { name: "Back to the app" })).toHaveAttribute("href", "/");
    await expect(banner.getByRole("link", { name: "Log in" })).toHaveCount(0);
    await expect(page.getByRole("navigation", { name: "On this page" }).getByRole("link")).toHaveCount(7);
    const widths = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
    expect(widths[0]).toBeLessThanOrEqual(widths[1]!);
    await expectNoSeriousAxeViolations(page);
  });
});
