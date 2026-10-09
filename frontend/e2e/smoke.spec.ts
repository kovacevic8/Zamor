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

test("app shell shows the bottom navigation with 44px tap targets", async ({ page }) => {
  await signUpViaApi(page);
  await page.goto("/");
  await expect(page).toHaveURL(/\/today$/);
  await expect(
    page.getByRole("heading", { level: 1, name: "What did you do today?" }),
  ).toBeVisible();
  await checkScreen(page);

  const nav = page.getByRole("navigation", { name: "Primary" });
  const today = nav.getByRole("link", { name: "Today" });
  const week = nav.getByRole("link", { name: "Week" });
  const body = nav.getByRole("link", { name: "Body" });
  const history = nav.getByRole("link", { name: "History" });
  await expect(nav.getByRole("link")).toHaveCount(4);
  await expect(today).toHaveAttribute("aria-current", "page");
  await expect(history).not.toHaveAttribute("aria-current", "page");

  for (const link of [today, week, body, history]) {
    const box = await link.boundingBox();
    expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
    expect(box?.width ?? 0).toBeGreaterThanOrEqual(44);
  }

  await history.click();
  await expect(page).toHaveURL(/\/history$/);
  await expect(page.getByRole("heading", { level: 1, name: "History" })).toBeVisible();
  await expect(history).toHaveAttribute("aria-current", "page");
  await checkScreen(page);
});

test("week and body screens open from the navigation, default to the current week and fit 375px", async ({
  page,
}) => {
  await signUpViaApi(page);
  await page.goto("/today");
  const nav = page.getByRole("navigation", { name: "Primary" });

  await nav.getByRole("link", { name: "Week" }).click();
  // No ?start= given: the screen replaces the URL with Monday of the current week (device tz).
  await expect(page).toHaveURL(/\/week\?start=\d{4}-\d{2}-\d{2}$/);
  await expect(page.getByRole("heading", { level: 1, name: "Week" })).toBeVisible();
  await expect(nav.getByRole("link", { name: "Week" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByText("Estimated weekly total")).toBeVisible();
  await checkLoadScreen(page);

  await nav.getByRole("link", { name: "Body" }).click();
  await expect(page).toHaveURL(/\/body\?start=\d{4}-\d{2}-\d{2}$/);
  await expect(page.getByRole("heading", { level: 1, name: "Body" })).toBeVisible();
  await expect(nav.getByRole("link", { name: "Body" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByText("Estimated whole body (systemic)")).toBeVisible();
  await checkLoadScreen(page);
});
