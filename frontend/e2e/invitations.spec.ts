import { expect, test, type Page } from "@playwright/test";
import {
  RUNNER_TIMEZONE,
  checkLoadScreen,
  createSessionViaApi,
  expectNoSeriousAxeViolations,
  localIsoDate,
  signUpViaApi,
  uniqueEmail,
} from "./helpers";

/** `POST /sharing/grants` as the signed-in owner on `page`; returns the grant id. */
async function inviteViaApi(page: Page, granteeEmail: string, categories: string[]): Promise<string> {
  const endsAt = new Date(Date.now() + 60 * 24 * 3600 * 1000).toISOString();
  const response = await page.request.post("/api/v1/sharing/grants", {
    data: { grantee_email: granteeEmail, role: "coach", categories, purpose: "Autumn block", ends_at: endsAt, digest: false },
  });
  expect(response.status(), await response.text()).toBe(201);
  const grant = (await response.json()) as { id: string; status: string; grantee_display_name: string | null };
  expect(grant.status).toBe("pending_acceptance");
  expect(grant.grantee_display_name).toBeNull();
  return grant.id;
}

/**
 * Launch final L3, the grantee's side on 375x812 against the real API: two athletes invite the
 * same coach; the coach opens Shared with you (where the invitation email links), sees both
 * invitations at the top in calm words, accepts one (the athlete then appears in the list and
 * the read-only view opens) and declines the other after a confirmation. The athlete who was
 * declined sees "Declined" under Ended sharing, still without the coach's name.
 */
test("a coach accepts one invitation and declines another on Shared with you", async ({ page, browser }) => {
  const coachContext = await browser.newContext();
  const coach = await coachContext.newPage();
  const benContext = await browser.newContext();
  const ben = await benContext.newPage();
  const coachAccount = await signUpViaApi(coach, { verified: true, display_name: "Coach Kim", email: uniqueEmail("coach") });

  await signUpViaApi(page, { verified: true, display_name: "Ana", timezone: RUNNER_TIMEZONE });
  await createSessionViaApi(page, { session_date: localIsoDate(0), duration_min: 60, session_rpe: 6 });
  await inviteViaApi(page, coachAccount.email, ["training", "load"]);
  await signUpViaApi(ben, { verified: true, display_name: "Ben", timezone: RUNNER_TIMEZONE });
  await inviteViaApi(ben, coachAccount.email, ["training"]);

  // Both invitations, at the top, before anyone shares anything.
  await coach.goto("/shared");
  const invitations = coach.getByRole("region", { name: "Invitations" });
  const cards = invitations.getByTestId("invitation");
  await expect(cards).toHaveCount(2);
  const anaCard = cards.filter({ hasText: "Ana" });
  await expect(anaCard.getByTestId("invitation-text")).toHaveText(
    /^Ana wants to share some of their data with you as their coach: Training, Load\. Until .+\.$/,
  );
  await expect(coach.getByText("No one is sharing with you right now.")).toBeVisible();
  // The category names include "Load", so the load-screen wording rules apply.
  await checkLoadScreen(coach);
  await expectNoSeriousAxeViolations(coach);

  // Accept Ana's: the calm note (never whether a guardian approves first), then Ana in the list.
  await anaCard.getByRole("button", { name: "Accept Ana's invitation" }).click();
  await expect(coach.getByTestId("invitation-notice")).toHaveText("Accepted. It will appear here once it's active.");
  const row = coach.getByTestId("shared-athlete");
  await expect(row).toContainText("Ana");
  await expect(row).toContainText("As their coach");
  await expect(cards).toHaveCount(1);
  await checkLoadScreen(coach);
  await expectNoSeriousAxeViolations(coach);

  // Decline Ben's, after a confirmation.
  const benCard = cards.filter({ hasText: "Ben" });
  await benCard.getByRole("button", { name: "Decline Ben's invitation" }).click();
  const confirm = benCard.getByRole("group", { name: /^Decline Ben's invitation\?/ });
  await expectNoSeriousAxeViolations(coach);
  await confirm.getByRole("button", { name: "Decline" }).click();
  await expect(coach.getByTestId("invitation-notice")).toHaveText("Declined. Nothing is shared.");
  await expect(invitations).toHaveCount(0);
  await expect(coach.getByTestId("shared-athlete")).toHaveCount(1);

  // The shared view opens for the accepted one.
  await row.getByRole("link").click();
  await expect(coach.getByTestId("shared-banner")).toHaveText("Ana shared this with you. Views are recorded and visible to them.");
  await checkLoadScreen(coach);

  // Ana sees the coach's name now; Ben sees "Declined", still without a name.
  await page.goto("/you/sharing");
  const anaGrant = page.getByRole("list", { name: "People you share with" }).getByTestId("grant-card");
  await expect(anaGrant).toContainText("Coach Kim");
  await expect(anaGrant).toContainText("Active");
  await expect(page.getByTestId("sharing-count")).toHaveText("Shared with 1 person");

  await ben.goto("/you/sharing");
  const declined = ben.getByRole("list", { name: "Ended sharing" }).getByTestId("grant-card");
  await expect(declined).toContainText("Declined");
  await expect(declined).toContainText(`${coachAccount.email.slice(0, 1)}***@example.com`);
  await expect(declined).not.toContainText("Coach Kim");
  await expect(ben.getByTestId("not-sharing")).toHaveText("You're not sharing with anyone.");
  await checkLoadScreen(ben);
  await expectNoSeriousAxeViolations(ben);

  await coachContext.close();
  await benContext.close();
});
