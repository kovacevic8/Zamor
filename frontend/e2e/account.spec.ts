import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import {
  createSessionViaApi,
  expectFitsViewport,
  expectNoAlarmWording,
  expectNoSeriousAxeViolations,
  localIsoDate,
  signUpViaApi,
} from "./helpers";

/** Phase 6 "Your data": export (JSON download) and account deletion against the stub backend. */

test("Your data: the JSON export downloads under the API's filename with the athlete's data", async ({ page }) => {
  const account = await signUpViaApi(page, { display_name: "Export Ana" });
  await createSessionViaApi(page, { session_date: localIsoDate(), duration_min: 60, session_rpe: 6 });

  await page.goto("/you");
  await page.getByRole("link", { name: /Get a copy of your data or delete your account/ }).click();
  await expect(page).toHaveURL(/\/you\/data$/);
  await expect(page.getByRole("heading", { level: 1, name: "Your data" })).toBeVisible();
  await expect(page.getByText("Your export includes everything you've logged. Keep the file somewhere safe.")).toBeVisible();
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);

  const downloadPromise = page.waitForEvent("download");
  await page.getByTestId("export-json").click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/^zamor-export-\d{4}-\d{2}-\d{2}\.json$/);
  await expect(page.getByTestId("export-status")).toHaveText(`Downloaded ${download.suggestedFilename()}.`);

  const path = await download.path();
  const body = JSON.parse(await readFile(path, "utf8")) as {
    export_version: string;
    profile: { email: string; display_name: string };
    tables: { sessions: unknown[] };
  };
  expect(body.export_version).toBe("1");
  expect(body.profile.email).toBe(account.email);
  expect(body.profile.display_name).toBe("Export Ana");
  expect(body.tables.sessions).toHaveLength(1);
});

test("Delete account: wrong password stays inline, then the account is deleted and login fails", async ({ page }) => {
  const account = await signUpViaApi(page, { display_name: "Delete Dan" });

  await page.goto("/you/data");
  await page.getByRole("link", { name: "Delete my account" }).click();
  await expect(page).toHaveURL(/\/you\/data\/delete$/);
  await expect(page.getByRole("heading", { level: 1, name: "Delete your account" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Download your data first" })).toBeVisible();
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);

  const continueButton = page.getByRole("button", { name: "Continue" });
  await page.getByLabel("Your password").fill("not the password");
  await page.getByLabel("Type DELETE to confirm").fill("delete");
  await expect(continueButton).toBeDisabled();
  await page.getByLabel("Type DELETE to confirm").fill("DELETE");
  await expect(continueButton).toBeEnabled();
  await continueButton.click();
  await expect(page.getByRole("heading", { name: "Delete your account now?" })).toBeFocused();
  await expectNoSeriousAxeViolations(page);
  await page.getByRole("button", { name: "Yes, delete my account" }).click();

  // A wrong password is not "logged out": the athlete stays here with an inline error.
  await expect(page.getByText("Password is incorrect.")).toBeVisible();
  await expect(page.getByLabel("Your password")).toBeFocused();
  await expect(page).toHaveURL(/\/you\/data\/delete$/);

  await page.getByLabel("Your password").fill(account.password);
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Yes, delete my account" }).click();

  await expect(page).toHaveURL(/\/\?account=deleted$/);
  await expect(page.getByTestId("account-deleted-notice")).toHaveText("Your account has been deleted.");
  await expectNoAlarmWording(page);

  // The cookie is gone and the account no longer exists.
  await page.goto("/you");
  await expect(page).toHaveURL(/\/login\?next=%2Fyou$/);
  await page.getByLabel("Email").fill(account.email);
  await page.getByLabel("Password").fill(account.password);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Email or password is incorrect." })).toBeVisible();
  await expect(page).toHaveURL(/\/login/);
});

test("Delete account: a minor sees the same flow with the parent or guardian line", async ({ page }) => {
  const year = new Date().getFullYear() - 15;
  await signUpViaApi(page, { display_name: "Mia", date_of_birth: `${String(year)}-01-15` });
  await page.goto("/you/data/delete");
  await expect(page.getByText("If you're under 18, you might want to talk to a parent or guardian first.")).toBeVisible();
  await expect(page.getByLabel("Your password")).toBeVisible();
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
});
