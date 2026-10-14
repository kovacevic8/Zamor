import { expect, test } from "@playwright/test";
import { agreeAndCreateAccount, checkScreen, expectNoSeriousAxeViolations, signUpViaApi, uniqueEmail } from "./helpers";

test("visiting the app unauthenticated redirects to /login with next=", async ({ page }) => {
  await page.goto("/today");
  await expect(page).toHaveURL(/\/login\?next=%2Ftoday$/);
  await expect(page.getByRole("heading", { level: 1, name: "Log in" })).toBeVisible();

  await page.goto("/sessions/00000000-0000-0000-0000-000000000000");
  await expect(page).toHaveURL(/\/login\?next=/);
});

test("a wrong password shows the generic message", async ({ page }) => {
  const account = await signUpViaApi(page);
  await page.context().clearCookies();

  await page.goto("/login");
  await page.getByLabel("Email").fill(account.email);
  await page.getByLabel("Password").fill("not the password");
  await page.getByRole("button", { name: "Log in" }).click();

  // Scoped by text: Next's dev route announcer is also role="alert".
  await expect(
    page.getByRole("alert").filter({ hasText: "Email or password is incorrect." }),
  ).toBeVisible();
  await expect(page).toHaveURL(/\/login$/);
  await checkScreen(page);
});

test("log in goes to the requested page; log out returns to /login and re-gates the app", async ({
  page,
}) => {
  const account = await signUpViaApi(page, { display_name: "Ana K" });
  await page.context().clearCookies();

  await page.goto("/history");
  await expect(page).toHaveURL(/\/login\?next=%2Fhistory$/);
  await page.getByLabel("Email").fill(account.email);
  await page.getByLabel("Password").fill(account.password);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/history$/);
  // The account menu: the initial avatar opens the name and Log out.
  const accountMenu = page.getByRole("button", { name: "Account menu", exact: true });
  await expect(accountMenu).toHaveText("A");
  await accountMenu.click();
  await expect(page.getByTestId("athlete-name")).toBeVisible();
  await expect(page.getByTestId("athlete-name")).toHaveText("Ana K");
  await expectNoSeriousAxeViolations(page);

  await page.getByRole("menuitem", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);

  await page.goto("/history");
  await expect(page).toHaveURL(/\/login\?next=%2Fhistory$/);
});

test("signup form creates the account and lands on /today", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Name").fill("Ana");
  await page.getByLabel("Email").fill(uniqueEmail("signup"));
  await page.getByLabel("Password").fill("correct horse battery");
  await page.getByLabel("Date of birth").fill("1995-05-05");
  await agreeAndCreateAccount(page);

  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByTestId("athlete-name")).toHaveText("Ana");
});
