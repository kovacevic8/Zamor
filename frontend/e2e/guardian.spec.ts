import { expect, test } from "@playwright/test";
import {
  RUNNER_TIMEZONE,
  acceptInvitationsViaApi,
  checkLoadScreen,
  checkScreen,
  expectNoSeriousAxeViolations,
  signUpViaApi,
  uniqueEmail,
} from "./helpers";

/** A date of birth `years` years before today (minus one day so the birthday has passed). */
function yearsAgo(years: number): string {
  const date = new Date();
  date.setFullYear(date.getFullYear() - years);
  date.setDate(date.getDate() - 1);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(date.getFullYear())}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/**
 * Phase 5 guardian link, end to end with three accounts: a 15-year-old makes a one-time code, an
 * adult redeems it on Guardian, the minor accepts, and both see the 48-hour waiting period
 * ("Active from ..."; the waiting period itself can't be fast-forwarded here, the API tests cover
 * the backdated clock). The minor's grant to a coach waits for the coach to accept, then for
 * guardian approval, and the coach sees nothing: no athlete in the list and the not-found state
 * for the minor's page.
 */
test("minor links a guardian with a code; a coach grant waits for approval and the coach sees nothing", async ({ page, browser }) => {
  const guardianContext = await browser.newContext();
  const guardian = await guardianContext.newPage();
  const coachContext = await browser.newContext();
  const coach = await coachContext.newPage();
  await signUpViaApi(guardian, { verified: true, display_name: "Alex", email: uniqueEmail("guardian") });
  const coachAccount = await signUpViaApi(coach, { verified: true, display_name: "Coach Kim", email: uniqueEmail("coach") });

  await signUpViaApi(page, { verified: true, display_name: "Nora", date_of_birth: yearsAgo(15), timezone: RUNNER_TIMEZONE });
  const minorId = ((await (await page.request.get("/api/v1/auth/me")).json()) as { athlete: { id: string } }).athlete.id;

  // The minor makes a code and sees how to use it.
  await page.goto("/you/sharing");
  const section = page.getByTestId("guardian-link-section");
  await expect(section).toContainText("A guardian sees nothing about you unless you share something with them here.");
  await section.getByRole("button", { name: "Add a guardian" }).click();
  const code = (await section.getByTestId("guardian-code-value").innerText()).trim();
  expect(code).toMatch(/^[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}$/);
  await expect(section.getByTestId("guardian-code")).toContainText("Valid until");
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // The adult redeems it.
  await guardian.goto("/guardian");
  await expect(guardian.getByRole("heading", { level: 1, name: "Guardian" })).toBeVisible();
  await guardian.getByRole("textbox", { name: "Code" }).fill(code.toLowerCase());
  await guardian.getByRole("button", { name: "Link" }).click();
  await expect(guardian.getByText("Waiting for Nora to accept.")).toBeVisible();
  await checkScreen(guardian);
  await expectNoSeriousAxeViolations(guardian);

  // The minor accepts: the 48-hour waiting period starts.
  await page.reload();
  const link = page.getByTestId("guardian-link").first();
  await expect(link).toContainText("Alex entered your code. Accept if this is your guardian.");
  await link.getByRole("button", { name: "Accept Alex as your guardian" }).click();
  await expect(page.getByTestId("cooling-off-status")).toContainText(/^Active from .+\. Either of you can cancel before then\.$/);

  await guardian.reload();
  await expect(guardian.getByTestId("cooling-off-status")).toContainText("Active from");

  // A grant to a coach waits for the guardian.
  await page.getByRole("button", { name: "Share with someone" }).click();
  const form = page.getByTestId("grant-form");
  await expect(form.getByTestId("minor-approval-line")).toHaveText("Your guardian needs to approve this before it starts.");
  await form.getByLabel("Their account email").fill(coachAccount.email);
  await form.getByRole("checkbox", { name: /^Load/ }).check();
  await form.getByLabel("What it's for").fill("Club training");
  await form.getByRole("button", { name: "Send invitation" }).click();
  const card = page.getByRole("list", { name: "People you share with" }).getByTestId("grant-card");
  await expect(card).toContainText("Waiting for them to accept");

  // The coach accepts (signed in as the coach); the grant then waits for the guardian.
  await acceptInvitationsViaApi(coach);
  await page.reload();
  await expect(card).toContainText("Coach Kim");
  await expect(card).toContainText("Waiting for guardian approval");
  await expect(page.getByTestId("shared-with-indicator")).toHaveCount(0);

  // The coach sees nothing.
  await coach.goto("/shared");
  await expect(coach.getByText("No one is sharing with you right now.")).toBeVisible();
  await coach.goto(`/shared/${minorId}`);
  await expect(coach.getByTestId("shared-not-found")).toBeVisible();
  await checkScreen(coach);
  await expectNoSeriousAxeViolations(coach);

  await guardianContext.close();
  await coachContext.close();
});
