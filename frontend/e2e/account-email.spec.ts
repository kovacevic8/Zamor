import { expect, test } from "@playwright/test";
import {
  E2E_PASSWORD,
  checkScreen,
  expectFitsViewport,
  expectNoAlarmWording,
  expectNoSeriousAxeViolations,
  issueAuthToken,
  signUpViaApi,
  uniqueEmail,
} from "./helpers";

/**
 * Launch final L5: email verification, password reset, email change and the verified-email gates
 * against the real backend. The e2e backend logs account emails without their links, so the
 * "inbox" is `issueAuthToken` (a token issued with the backend's own code straight into the e2e
 * database, see e2e/scripts/issue_auth_token.py); the specs then open the link exactly as an
 * athlete would.
 */
test.skip(!!process.env.E2E_BASE_URL, "needs the local e2e backend's database for the emailed tokens");

const BANNER = "Confirm your email so your account is fully set up.";

test("signup through the form, the banner, then the emailed link confirms the email", async ({ page }) => {
  const email = uniqueEmail("verify");
  await page.goto("/signup");
  await page.getByLabel("Name").fill("Vera");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(E2E_PASSWORD);
  await page.getByLabel("Date of birth").fill("1995-05-05");
  // Phase 7: the main sport is required too; choose one so the agreement is the only thing missing.
  await page.getByLabel("Main sport", { exact: true }).selectOption("tennis");
  // Without the agreement nothing is sent.
  await page.getByRole("button", { name: "Create account" }).click();
  const agree = page.getByRole("checkbox", { name: /I agree to the Terms/ });
  await expect(agree).toBeFocused();
  await expect(page.getByText("Please agree to the Terms and the Privacy notice to create an account.")).toBeVisible();
  await expect(page).toHaveURL(/\/signup$/);
  await agree.check();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/today$/);

  const banner = page.getByTestId("verify-email-banner");
  await expect(banner).toContainText(BANNER);
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);
  await banner.getByRole("button", { name: "Resend email" }).click();
  await expect(banner.getByRole("status")).toHaveText(`We sent a new link to ${email}. It works for 24 hours.`);

  // /you says it in words too.
  await page.goto("/you");
  await expect(page.getByTestId("account-email")).toHaveText(email);
  await expect(page.getByTestId("account-email-status")).toHaveText("Not confirmed yet");
  await checkScreen(page);

  const token = issueAuthToken(email, "verify_email");
  await page.goto(`/verify-email#token=${token}`);
  const confirm = page.getByRole("button", { name: "Confirm my email" });
  await expect(confirm).toBeVisible();
  // The token is gone from the address bar, and opening the page confirmed nothing.
  expect(page.url()).not.toContain(token);
  expect(new URL(page.url()).hash).toBe("");
  const before = (await (await page.request.get("/api/v1/auth/me")).json()) as { user: { email_verified: boolean } };
  expect(before.user.email_verified).toBe(false);
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);
  await confirm.click();
  await expect(page.getByRole("heading", { level: 1, name: "Email confirmed" })).toBeFocused();
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);

  await page.getByRole("link", { name: "Continue to Zamor" }).click();
  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByRole("heading", { level: 1, name: "Your body this week" })).toBeVisible();
  await expect(page.getByTestId("verify-email-banner")).toHaveCount(0);

  // A used link gets the one invalid-link answer.
  await page.goto(`/verify-email#token=${token}`);
  await page.getByRole("button", { name: "Confirm my email" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "This link doesn't work" })).toBeVisible();
  await expect(page.getByRole("alert").filter({ hasText: "This link is invalid or has expired. Please ask for a new one." })).toBeVisible();
});

test("forgot password: same answer for any address, the emailed link sets a new password, then log in", async ({ page }) => {
  const account = await signUpViaApi(page, { display_name: "Rhea" });
  await page.context().clearCookies();

  await page.goto("/login");
  await page.getByRole("link", { name: "Forgot password?" }).click();
  await expect(page).toHaveURL(/\/forgot-password$/);
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);
  await page.getByLabel("Email").fill(account.email);
  await page.getByRole("button", { name: "Send link" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Check your email" })).toBeFocused();
  await expect(page.getByText("If an account uses that email, we've sent it a link to reset your password.")).toBeVisible();

  const token = issueAuthToken(account.email, "reset_password");
  await page.goto(`/reset-password#token=${token}`);
  await expect(page.getByRole("heading", { level: 1, name: "Choose a new password" })).toBeVisible();
  expect(page.url()).not.toContain(token);
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);
  const newPassword = "a brand new password";
  await page.getByLabel("New password").fill(newPassword);
  await page.getByRole("button", { name: "Save new password" }).click();

  await expect(page).toHaveURL(/\/login\?reset=1$/);
  await expect(page.getByTestId("reset-done")).toHaveText(
    "Your password is changed and you're logged out everywhere. Log in with your new password.",
  );
  await page.getByLabel("Email").fill(account.email);
  await page.getByLabel("Password").fill(newPassword);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/today$/);
  // The reset link proved the address: no confirmation banner.
  await expect(page.getByRole("heading", { level: 1, name: "Your body this week" })).toBeVisible();
  await expect(page.getByTestId("verify-email-banner")).toHaveCount(0);

  // The link works once.
  await page.goto(`/reset-password#token=${token}`);
  await page.getByLabel("New password").fill("yet another password");
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "This link doesn't work" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Ask for a new link" })).toHaveAttribute("href", "/forgot-password");
});

test("change email with the password, then the link on the new address switches it", async ({ page }) => {
  const account = await signUpViaApi(page, { display_name: "Cleo", verified: true });
  const newEmail = uniqueEmail("changed");

  await page.goto("/you");
  const settings = page.getByTestId("account-settings");
  await expect(settings.getByTestId("account-email-status")).toHaveText("Confirmed");
  await settings.getByRole("button", { name: "Change email" }).click();
  const form = page.getByTestId("change-email-form");
  await expect(form.getByLabel("New email")).toBeFocused();
  await form.getByLabel("New email").fill(newEmail);
  await form.getByLabel("Current password").fill("not my password");
  await form.getByRole("button", { name: "Send confirmation link" }).click();
  await expect(form.getByText("That password isn't right.")).toBeVisible();
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);

  await form.getByLabel("Current password").fill(account.password);
  await form.getByRole("button", { name: "Send confirmation link" }).click();
  await expect(page.getByTestId("change-email-sent")).toHaveText(
    `We sent a link to ${newEmail}. Your email changes when you open it. The link works for 24 hours.`,
  );
  await expect(settings.getByTestId("account-email")).toHaveText(account.email);

  const token = issueAuthToken(account.email, "change_email", newEmail);
  await page.goto(`/confirm-email-change#token=${token}`);
  const confirmChange = page.getByRole("button", { name: "Confirm new email" });
  await expect(confirmChange).toBeVisible();
  expect(page.url()).not.toContain(token);
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);
  await confirmChange.click();
  await expect(page.getByRole("heading", { level: 1, name: "Email changed" })).toBeFocused();
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);
  await page.getByRole("link", { name: "Go to your account" }).click();
  await expect(page.getByTestId("account-email")).toHaveText(newEmail);
  await expect(page.getByTestId("account-email-status")).toHaveText("Confirmed");
});

test("display name with contact details is refused in plain words", async ({ page }) => {
  await signUpViaApi(page, { display_name: "Dora" });
  await page.goto("/you");
  const name = page.getByLabel("Your name");
  await expect(name).toHaveValue("Dora");
  await name.fill("Dora @doratennis");
  await page.getByRole("button", { name: "Save name" }).click();
  await expect(page.getByText("Names can't include contact details like phone numbers, emails or social handles.")).toBeVisible();
  await expect(name).toBeFocused();
  await name.fill("Dora K");
  await page.getByRole("button", { name: "Save name" }).click();
  await expect(page.getByTestId("display-name-saved")).toHaveText("Name saved.");
  await expect(page.getByTestId("athlete-name")).toHaveText("Dora K");
});

test("unconfirmed accounts get the confirm-email notice on sharing and connecting apps", async ({ page }) => {
  await signUpViaApi(page, { display_name: "Gina" });

  await page.goto("/you/sharing");
  await page.getByRole("button", { name: "Share with someone" }).click();
  const form = page.getByTestId("grant-form");
  await form.getByLabel("Their account email").fill(uniqueEmail("coach"));
  await form.getByRole("checkbox", { name: /^Training/ }).check();
  await form.getByLabel("What it's for").fill("Autumn block");
  await form.getByRole("button", { name: "Send invitation" }).click();
  const gate = form.getByTestId("email-gate");
  await expect(gate).toContainText("Confirm your email first");
  await expect(gate).toContainText("To share or accept sharing, link or approve as a guardian, send proposals or connect apps, confirm your email address.");
  await expect(page.getByText("Please confirm your email address first", { exact: false })).toHaveCount(0);
  await expectNoSeriousAxeViolations(page);
  await gate.getByRole("button", { name: "Resend email" }).click();
  await expect(gate.getByRole("status")).toContainText("We sent a new link");

  // Invitations to the caller need a confirmed email too.
  await page.goto("/shared");
  const invitations = page.getByRole("region", { name: "Invitations" });
  await expect(invitations.getByTestId("email-gate")).toContainText("Confirm your email first");
  await expectNoSeriousAxeViolations(page);

  await page.goto("/you/connections");
  await page.getByTestId("provider-whoop").getByRole("button", { name: "Connect WHOOP" }).click();
  const consent = page.getByTestId("consent-step");
  await consent.getByRole("button", { name: "Continue to WHOOP" }).click();
  await expect(consent.getByTestId("email-gate")).toContainText("Confirm your email first");
  await expect(page).toHaveURL(/\/you\/connections$/);
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);
});
