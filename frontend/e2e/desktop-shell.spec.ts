import { expect, test } from "@playwright/test";
import { createSessionViaApi, expectNoAlarmWording, expectNoSeriousAxeViolations, localIsoDate, RUNNER_TIMEZONE, signUpViaApi } from "./helpers";

/**
 * The responsive shell from 1024px (docs/DESIGN.md section 16): a left sidebar with the
 * wordmark, "Log a session", seven destinations and the account menu; no bottom pill; content
 * up to 1100px with the two-column Today. The 375px specs cover the mobile shell.
 */
test.describe("desktop shell (1440px)", () => {
  test.use({ viewport: { width: 1440, height: 900 }, isMobile: false, hasTouch: false, deviceScaleFactor: 1 });

  test("sidebar navigation, the Log a session button, the account menu and two columns on Today", async ({ page }) => {
    await signUpViaApi(page, { display_name: "Ana", timezone: RUNNER_TIMEZONE });
    await createSessionViaApi(page, { session_date: localIsoDate(0), duration_min: 60, session_rpe: 6 });
    await page.goto("/today");
    await expect(page.getByRole("heading", { level: 1, name: "Today" })).toBeVisible();

    const nav = page.getByRole("navigation", { name: "Primary" });
    await expect(nav).toHaveCount(1);
    await expect(nav.getByRole("link")).toHaveText(["Today", "Body", "Trends", "History", "Plans", "Ask Zamor", "You"]);
    await expect(nav.getByRole("link", { name: "Today" })).toHaveAttribute("aria-current", "page");

    // Two columns: the composer on the left, the check-in on the right of it.
    const composer = await page.getByRole("heading", { name: "What did you do today?" }).boundingBox();
    const checkin = await page.getByTestId("checkin-card").boundingBox();
    expect(checkin?.x ?? 0).toBeGreaterThan((composer?.x ?? 0) + 300);
    // The week's estimates keep their label, unit and confidence.
    await expect(page.getByText("Estimated weekly total")).toBeVisible();
    await expect(page.getByTestId("load-stat").first()).toContainText(/AU/);
    await expect(page.getByTestId("load-stat").first()).toContainText(/confidence/i);
    await expectNoAlarmWording(page);
    await expectNoSeriousAxeViolations(page);

    // "Log a session" focuses the composer.
    await page.getByRole("link", { name: "Log a session" }).click();
    await expect(page.getByRole("textbox", { name: "What did you do today?" })).toBeFocused();

    // Account menu from the keyboard: open on the first item, Escape returns to the button.
    const button = page.getByRole("button", { name: "Account menu", exact: true });
    await button.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("menuitem", { name: "You", exact: true })).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(page.getByRole("menuitem", { name: "Your data" })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("menu")).toBeHidden();
    await expect(button).toBeFocused();

    await nav.getByRole("link", { name: "Trends" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Trends" })).toBeVisible();
    await expect(page.getByRole("table")).toBeVisible();
    await expectNoSeriousAxeViolations(page);
  });

  test("log in shows the brand panel next to the form", async ({ page }) => {
    await page.goto("/login");
    await expect(page.getByText("Know what training does to")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1, name: "Log in" })).toBeVisible();
    await expectNoSeriousAxeViolations(page);
  });
});
