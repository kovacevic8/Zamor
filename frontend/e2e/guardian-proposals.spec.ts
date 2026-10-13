import { expect, test } from "@playwright/test";
import { RUNNER_TIMEZONE, checkLoadScreen, checkScreen, expectNoSeriousAxeViolations, signUpViaApi, uniqueEmail } from "./helpers";

/** A date of birth `years` years before today (minus one day so the birthday has passed). */
function yearsAgo(years: number): string {
  const date = new Date();
  date.setFullYear(date.getFullYear() - years);
  date.setDate(date.getDate() - 1);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(date.getFullYear())}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/**
 * Proposals sent to a minor, guardian side and minor side, on 375x812. The guardian link is set
 * up through the API (code, redeem, accept); its 48-hour waiting period can't be fast-forwarded
 * in e2e, so the guardian's copy of proposals is not readable yet: the page shows the linked
 * athlete without a proposals list and the API answers its single 404. The full path (active
 * link, a coach's proposal, the guardian reading it) is covered by the backend tests. The minor's
 * Plans screen says "Your guardian can see proposals sent to you."
 */
test("guardian page before the link is active, and the minor's proposal line", async ({ page, browser }) => {
  const guardianContext = await browser.newContext();
  const guardian = await guardianContext.newPage();
  await signUpViaApi(guardian, { verified: true, display_name: "Alex", email: uniqueEmail("guardian") });

  // No linked athletes yet: the calm empty state, nothing about proposals.
  await guardian.goto("/guardian");
  await expect(guardian.getByText("No athletes linked to you yet.")).toBeVisible();
  await expect(guardian.getByTestId("guardian-proposals")).toHaveCount(0);
  await checkScreen(guardian);
  await expectNoSeriousAxeViolations(guardian);

  await signUpViaApi(page, { verified: true, display_name: "Nora", date_of_birth: yearsAgo(15), timezone: RUNNER_TIMEZONE });
  const minorId = ((await (await page.request.get("/api/v1/auth/me")).json()) as { athlete: { id: string } }).athlete.id;
  const invite = await page.request.post("/api/v1/sharing/guardian-invites");
  expect(invite.status()).toBe(201);
  const { code } = (await invite.json()) as { code: string };
  const redeemed = await guardian.request.post("/api/v1/guardian/redeem", { data: { code } });
  expect(redeemed.status(), await redeemed.text()).toBe(201);
  const links = (await (await page.request.get("/api/v1/sharing/guardian-links")).json()) as { items: { id: string }[] };
  const accepted = await page.request.post(`/api/v1/sharing/guardian-links/${links.items[0]!.id}/accept`);
  expect(accepted.status()).toBe(200);

  // Cooling off: the guardian sees the link, not the proposals (the API denies them too).
  await guardian.reload();
  const minor = guardian.getByTestId("linked-minor");
  await expect(minor).toContainText("Nora");
  await expect(guardian.getByTestId("cooling-off-status")).toContainText("Active from");
  await expect(minor.getByTestId("guardian-proposals")).toHaveCount(0);
  const denied = await guardian.request.get(`/api/v1/guardian/minors/${minorId}/proposals`);
  expect(denied.status()).toBe(404);
  await checkScreen(guardian);
  await expectNoSeriousAxeViolations(guardian);

  // The minor's Plans screen says the guardian can see proposals.
  await page.goto("/plans");
  await expect(page.getByRole("heading", { level: 1, name: "Plans" })).toBeVisible();
  await expect(page.getByTestId("guardian-sees-proposals")).toHaveText("Your guardian can see proposals sent to you.");
  await expect(page.getByText("No open proposals.")).toBeVisible();
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  await guardianContext.close();
});
