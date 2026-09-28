import { expect, test, type Page } from "@playwright/test";

/** True when nothing pushes the page wider than the 375px viewport. */
async function hasNoHorizontalOverflow(page: Page): Promise<boolean> {
  return page.evaluate(
    () => document.documentElement.scrollWidth <= document.documentElement.clientWidth,
  );
}

test("login page renders on a 375px phone without horizontal overflow", async ({ page }) => {
  await page.goto("/login");

  await expect(page.getByRole("heading", { level: 1, name: "Log in" })).toBeVisible();
  expect(await page.evaluate(() => window.innerWidth)).toBe(375);
  expect(await hasNoHorizontalOverflow(page)).toBe(true);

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
  expect(await hasNoHorizontalOverflow(page)).toBe(true);
  await expect(page.getByLabel("Timezone")).not.toHaveValue("");
});

test("app shell shows the bottom navigation with 44px tap targets", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/today$/);
  await expect(
    page.getByRole("heading", { level: 1, name: "What did you do today?" }),
  ).toBeVisible();
  expect(await hasNoHorizontalOverflow(page)).toBe(true);

  const nav = page.getByRole("navigation", { name: "Primary" });
  const today = nav.getByRole("link", { name: "Today" });
  const history = nav.getByRole("link", { name: "History" });
  await expect(today).toHaveAttribute("aria-current", "page");
  await expect(history).not.toHaveAttribute("aria-current", "page");

  for (const link of [today, history]) {
    const box = await link.boundingBox();
    expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
    expect(box?.width ?? 0).toBeGreaterThanOrEqual(44);
  }

  await history.click();
  await expect(page).toHaveURL(/\/history$/);
  await expect(page.getByRole("heading", { level: 1, name: "History" })).toBeVisible();
  await expect(history).toHaveAttribute("aria-current", "page");
});
