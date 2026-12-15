import { expect, test } from "@playwright/test";
import { E2E_PASSWORD, RUNNER_TIMEZONE, agreeAndCreateAccount, checkScreen, expectNoSeriousAxeViolations, logOutFromHeader, uniqueEmail } from "./helpers";

/**
 * Phase 7b AC7b.12 (ROADMAP 7b item 7): signup asks "How will you use Zamor?". A coach / staff
 * account records `primary_use: "staff"`, lands on the supporter home (my athletes, invitations,
 * my teams, weekly overview, own log) instead of the logging screen, and can still open its own
 * log; logging in again lands there too. A parent / guardian account under 18 is refused with
 * the plain adults-only message and nothing is created (age rules unchanged).
 */
test("a coach signs up, lands on the supporter home and can still open their own log", async ({ page }) => {
  const email = uniqueEmail("staff");
  await page.goto("/signup");
  const question = page.getByRole("group", { name: "How will you use Zamor?" });
  await expect(question).toBeVisible();
  // Athlete is the default choice.
  await expect(question.getByRole("radio", { name: /As an athlete/ })).toBeChecked();
  await question.getByRole("radio", { name: /As a coach or staff member/ }).check();
  await page.getByLabel("Name").fill("Coach Kim");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(E2E_PASSWORD);
  await page.getByLabel("Date of birth").fill("1985-03-03");
  await page.getByLabel("Timezone").fill(RUNNER_TIMEZONE);
  await agreeAndCreateAccount(page);

  await expect(page).toHaveURL(/\/home$/);
  const home = page.getByTestId("supporter-home");
  await expect(home.getByRole("heading", { level: 1, name: "Hi, Coach Kim" })).toBeVisible();
  await expect(home.getByRole("heading", { name: "Your athletes" })).toBeVisible();
  await expect(home.getByRole("heading", { name: "Waiting for you" })).toBeVisible();
  await expect(home.getByRole("heading", { name: "Your teams" })).toBeVisible();
  await expect(home.getByRole("heading", { name: "Weekly overview" })).toBeVisible();
  await expect(home.getByText("No one shares with you yet.", { exact: false })).toBeVisible();
  const me = (await (await page.request.get("/api/v1/auth/me")).json()) as { user: { primary_use: string } };
  expect(me.user.primary_use).toBe("staff");
  // The navigation leads with Home and keeps the + for their own log.
  const nav = page.getByRole("navigation", { name: "Primary" });
  await expect(nav.getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
  await expect(nav.getByRole("link", { name: "Log a session" })).toBeVisible();
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);

  await home.getByTestId("home-own-log").click();
  await expect(page).toHaveURL(/\/today#log$/);
  await expect(page.getByLabel("What did you do today?")).toBeVisible();
  await expect(page.getByLabel("What did you do today?")).toBeFocused();

  // Logging in again lands on the supporter home.
  await logOutFromHeader(page);
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(E2E_PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/home$/);
});

test("an athlete still lands on the logging screen", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Name").fill("Ana");
  await page.getByLabel("Email").fill(uniqueEmail("athlete"));
  await page.getByLabel("Password").fill(E2E_PASSWORD);
  await page.getByLabel("Date of birth").fill("1995-05-05");
  await page.getByLabel("Timezone").fill(RUNNER_TIMEZONE);
  await agreeAndCreateAccount(page);
  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByLabel("What did you do today?")).toBeVisible();
});

test("a 15-year-old choosing parent or guardian gets the plain adults-only message", async ({ page }) => {
  const year = new Date().getFullYear() - 15;
  await page.goto("/signup");
  await page.getByRole("group", { name: "How will you use Zamor?" }).getByRole("radio", { name: /As a parent or guardian/ }).check();
  await page.getByLabel("Name").fill("Theo");
  await page.getByLabel("Email").fill(uniqueEmail("minor"));
  await page.getByLabel("Password").fill(E2E_PASSWORD);
  await page.getByLabel("Date of birth").fill(`${String(year)}-01-15`);
  await page.getByLabel("Timezone").fill(RUNNER_TIMEZONE);
  await agreeAndCreateAccount(page);
  await expect(page.getByText("Coach, staff and parent accounts are for people aged 18 or over. Choose “As an athlete” to continue.")).toBeVisible();
  await expect(page).toHaveURL(/\/signup$/);
  expect((await page.request.get("/api/v1/auth/me")).status()).toBe(401);
});
