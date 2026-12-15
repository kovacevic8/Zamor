import { expect, test } from "@playwright/test";
import {
  RUNNER_TIMEZONE,
  acceptInvitationsViaApi,
  checkLoadScreen,
  checkScreen,
  createSessionViaApi,
  expectNoSeriousAxeViolations,
  localIsoDate,
  signUpViaApi,
  uniqueEmail,
} from "./helpers";

/**
 * Phase 5 sharing, end to end on 375x812 against the real API with two accounts: an adult shares
 * load with a coach (each category its own opt-in), the invitation waits under the masked email
 * until the coach accepts it (launch final L3), then the coach sees the athlete and the load view
 * (AU, confidence, info control) under a banner that says views are recorded, the athlete sees that
 * view in "Who viewed what", and after "Stop sharing" the coach gets the calm not-found state
 * (the API's single 404).
 */
test("adult shares load with a coach; the coach's view is recorded; revoking ends access", async ({ page, browser }) => {
  const coachContext = await browser.newContext();
  const coach = await coachContext.newPage();
  const coachAccount = await signUpViaApi(coach, { verified: true, display_name: "Coach Kim", email: uniqueEmail("coach") });

  await signUpViaApi(page, { verified: true, display_name: "Ana", timezone: RUNNER_TIMEZONE });
  await createSessionViaApi(page, { session_date: localIsoDate(0), duration_min: 60, session_rpe: 6 });
  const athleteId = ((await (await page.request.get("/api/v1/auth/me")).json()) as { athlete: { id: string } }).athlete.id;

  // Nothing is shared by default; no indicator in the header.
  await page.goto("/you/sharing");
  await expect(page.getByRole("heading", { level: 1, name: "Sharing" })).toBeVisible();
  await expect(page.getByTestId("not-sharing")).toHaveText("You're not sharing with anyone.");
  await expect(page.getByTestId("sharing-count")).toHaveCount(0);
  await expect(page.getByTestId("shared-with-indicator")).toHaveCount(0);
  await expect(page.getByText("Sharing is always your choice. A coach can never require it.").first()).toBeVisible();

  await page.getByRole("button", { name: "Share with someone" }).click();
  const form = page.getByTestId("grant-form");
  // Five category opt-ins, (Phase 7b, adults) restriction summaries in the staff-notes group, plus
  // the coach's weekly overview (offered for coach, S&C and physio), all off.
  await expect(form.locator("[data-category]")).toHaveCount(6);
  await expect(form.getByRole("checkbox")).toHaveCount(7);
  await expect(form.getByRole("checkbox", { name: "Include me in their weekly overview" })).not.toBeChecked();
  await expect(form.getByRole("group", { name: "Health-related" })).toBeVisible();
  await form.getByLabel("Their account email").fill(coachAccount.email);
  await form.getByRole("checkbox", { name: /^Load/ }).check();
  await form.getByLabel("What it's for").fill("Autumn block");
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);
  await form.getByRole("button", { name: "Send invitation" }).click();

  // An invitation: the masked email, no name, not counted as sharing until accepted.
  await expect(page.getByTestId("invitation-sent")).toHaveText("Saved. They'll see your invitation when they sign in to Zamor with this email. Nothing is shared until they accept.");
  const card = page.getByRole("list", { name: "People you share with" }).getByTestId("grant-card");
  const hint = `${coachAccount.email.slice(0, 1)}***@example.com`;
  await expect(card).toContainText(hint);
  await expect(card).toContainText("Waiting for them to accept");
  await expect(card).not.toContainText("Coach Kim");
  await expect(page.getByTestId("sharing-count")).toHaveCount(0);
  await expect(page.getByTestId("sharing-waiting-count")).toHaveText("1 waiting to accept");
  await expect(page.getByTestId("shared-with-indicator")).toHaveText("1 waiting to accept");
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // The coach accepts (signed in as the coach); the athlete then sees the name and the count.
  await acceptInvitationsViaApi(coach);
  await page.reload();
  await expect(card).toContainText("Coach Kim");
  await expect(card).toContainText("Active");
  await expect(card.getByRole("list", { name: "Shared with Coach Kim" })).toHaveText("Load");
  await expect(page.getByTestId("sharing-count")).toHaveText("Shared with 1 person");
  await expect(page.getByTestId("shared-with-indicator")).toHaveText("Shared with 1 person");

  // The coach sees the athlete and the load view, read-only.
  await coach.goto("/shared");
  const row = coach.getByTestId("shared-athlete");
  await expect(row).toContainText("Ana");
  await expect(row).toContainText("As their coach");
  // The category chip says "Load", so these screens get the load-screen wording rules.
  await checkLoadScreen(coach);
  await expectNoSeriousAxeViolations(coach);
  await row.getByRole("link").click();
  await expect(coach).toHaveURL(new RegExp(`/shared/${athleteId}$`));
  await expect(coach.getByTestId("shared-banner")).toHaveText("Ana shared this with you. Views are recorded and visible to them.");
  const total = coach.getByTestId("load-stat").first();
  await expect(total).toContainText("Weekly total");
  await expect(total).toContainText("AU");
  // The total shows its source; confidence sits on the body-region rows it describes (2026-12-02).
  await expect(total).toContainText("Reported by you");
  await expect(total).not.toContainText(/confidence/i);
  await checkLoadScreen(coach);
  await expectNoSeriousAxeViolations(coach);

  // The athlete sees who viewed what.
  await page.goto("/you/sharing/history");
  const views = page.getByRole("list", { name: "Views of your data, newest first" }).getByTestId("access-row");
  await expect(views.first()).toContainText("Coach Kim");
  await expect(views.first()).toContainText("Coach · Load");
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // Stop sharing (after a confirmation): the coach's next look is the not-found state.
  await page.goto("/you/sharing");
  await page.getByRole("button", { name: "Stop sharing with Coach Kim" }).click();
  await page.getByRole("group", { name: /Stop sharing with Coach Kim\?/ }).getByRole("button", { name: "Stop sharing" }).click();
  await expect(page.getByRole("list", { name: "Ended sharing" }).getByTestId("grant-card")).toContainText("Revoked");
  await expect(page.getByTestId("not-sharing")).toHaveText("You're not sharing with anyone.");
  await expect(page.getByTestId("shared-with-indicator")).toHaveCount(0);

  await coach.reload();
  await expect(coach.getByTestId("shared-not-found")).toBeVisible();
  await expect(coach.getByText("Weekly total", { exact: true })).toHaveCount(0);
  await checkScreen(coach);
  await expectNoSeriousAxeViolations(coach);
  await coach.goto("/shared");
  await expect(coach.getByText("No one is sharing with you right now.")).toBeVisible();
  await checkScreen(coach);
  await expectNoSeriousAxeViolations(coach);
  await coachContext.close();
});
