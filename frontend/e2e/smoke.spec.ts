import { expect, test } from "@playwright/test";
import { checkLoadScreen, checkScreen, expectFitsViewport, signUpViaApi } from "./helpers";

test("login page renders on a 375px phone without horizontal overflow", async ({ page }) => {
  await page.goto("/login");

  await expect(page.getByRole("heading", { level: 1, name: "Log in" })).toBeVisible();
  expect(await page.evaluate(() => window.innerWidth)).toBe(375);
  await expectFitsViewport(page);

  // Auth screens do not show the app navigation.
  await expect(page.getByRole("navigation", { name: "Primary" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Create an account" })).toHaveAttribute(
    "href",
    "/signup",
  );
});

test("signup page fits the viewport and auto-fills the timezone", async ({ page }) => {
  await page.goto("/signup");

  await expect(page.getByRole("heading", { level: 1, name: "Create your account" })).toBeVisible();
  await expectFitsViewport(page);
  await expect(page.getByLabel("Timezone")).not.toHaveValue("");
});

test("app shell shows the floating bottom navigation with 44px tap targets and the + button", async ({ page }) => {
  await signUpViaApi(page);
  // Signed in, the landing root goes straight to Today (src/proxy.ts).
  await page.goto("/");
  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByRole("heading", { level: 1, name: "Your body this week" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "What did you do today?" })).toBeVisible();
  // Today shows the week's estimates from the Zamor design on, so it is checked as a load screen.
  await checkLoadScreen(page);

  const nav = page.getByRole("navigation", { name: "Primary" });
  const today = nav.getByRole("link", { name: "Today" });
  const body = nav.getByRole("link", { name: "Body" });
  const plus = nav.getByRole("link", { name: "Log a session" });
  const trends = nav.getByRole("link", { name: "Trends" });
  const history = nav.getByRole("link", { name: "History" });
  await expect(nav.getByRole("link")).toHaveCount(5);
  await expect(today).toHaveAttribute("aria-current", "page");
  await expect(history).not.toHaveAttribute("aria-current", "page");
  await expect(plus).toHaveAttribute("href", "/today#log");

  for (const link of [today, body, plus, trends, history]) {
    const box = await link.boundingBox();
    expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
    expect(box?.width ?? 0).toBeGreaterThanOrEqual(44);
  }
  const plusBox = await plus.boundingBox();
  expect(plusBox?.width).toBe(56);
  expect(plusBox?.height).toBe(56);
  // The pill floats 16px from the sides of the 375px viewport.
  const navBox = await nav.boundingBox();
  expect(navBox?.x).toBe(16);
  expect(navBox?.width).toBe(375 - 32);

  // "+" focuses the composer.
  await plus.click();
  await expect(page).toHaveURL(/\/today#log$/);
  await expect(page.getByLabel("What did you do today?")).toBeFocused();

  await history.click();
  await expect(page).toHaveURL(/\/history$/);
  await expect(page.getByRole("heading", { level: 1, name: "History" })).toBeVisible();
  await expect(history).toHaveAttribute("aria-current", "page");
  await checkScreen(page);
});

test("trends and body screens open from the navigation, default to the current week and fit 375px", async ({
  page,
}) => {
  await signUpViaApi(page);
  await page.goto("/today");
  const nav = page.getByRole("navigation", { name: "Primary" });

  await nav.getByRole("link", { name: "Trends" }).click();
  // No ?start= given: the screen replaces the URL with Monday of the current week (device tz).
  await expect(page).toHaveURL(/\/trends\?start=\d{4}-\d{2}-\d{2}$/);
  await expect(page.getByRole("heading", { level: 1, name: "Trends" })).toBeVisible();
  await expect(nav.getByRole("link", { name: "Trends" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByText("Weekly total", { exact: true })).toBeVisible();
  await expect(page.getByRole("tablist", { name: "View" })).toBeVisible();
  await checkLoadScreen(page);

  await nav.getByRole("link", { name: "Body" }).click();
  await expect(page).toHaveURL(/\/body\?start=\d{4}-\d{2}-\d{2}$/);
  await expect(page.getByRole("heading", { level: 1, name: "Body load" })).toBeVisible();
  await expect(nav.getByRole("link", { name: "Body" })).toHaveAttribute("aria-current", "page");
  // No whole-body stat (review 2.2, 2026-12-04); Simple / Detailed is the first control under the title.
  await expect(page.getByText("Whole body (systemic)", { exact: true })).toHaveCount(0);
  await expect(page.getByTestId("screen-head").getByRole("tablist", { name: "View" })).toBeVisible();
  await checkLoadScreen(page);

  // The Simple / Detailed choice is remembered per screen.
  await page.getByRole("tab", { name: "Detailed" }).click();
  await expect(page.getByRole("heading", { name: "All 21 regions" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("tab", { name: "Detailed" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("heading", { name: "All 21 regions" })).toBeVisible();
  await checkLoadScreen(page);
});

test("the old /week route redirects to /trends and keeps the shown week", async ({ page }) => {
  await signUpViaApi(page);
  await page.goto("/week?start=2026-09-28");
  await expect(page).toHaveURL(/\/trends\?start=2026-09-28$/);
  await expect(page.getByRole("heading", { level: 1, name: "Trends" })).toBeVisible();
  await expect(page.getByTestId("week-range")).toContainText("28 Sep");
});
