import { expect, test, type Route } from "@playwright/test";
import { checkLoadScreen, expectNoSeriousAxeViolations, signUpViaApi, uniqueEmail } from "./helpers";

/**
 * Guardian approval on 375x812 (docs/API.md "POST /guardian/grants/{id}/approve"). A guardian
 * link only becomes active 48 hours after the minor accepts, which can't be fast-forwarded in
 * e2e, so the guardian signs in for real and `GET /guardian/minors` plus the approve call are
 * served by the page (the API rules themselves are covered by the backend tests). Checked here:
 * the approve body repeats what the card shows; a 409 "changed since you opened it" shows the
 * API's message, fetches the list again and the new version is approved; a grant to the
 * guardian themselves (`is_you`) has no Approve button; the Training line for a coach.
 */
const NORA_ID = "a1a10000-0000-4000-8000-0000000000e3";
const KIM_GRANT = "5c1f0000-0000-4000-8000-0000000000e1";
const SELF_GRANT = "5c1f0000-0000-4000-8000-0000000000e2";
const ENDS_AT = "2027-01-09T23:59:00Z";
const CHANGED = "This sharing has changed since you opened it. Please review it again.";

type Grant = {
  id: string;
  role: "coach";
  categories: string[];
  grantee_display_name: string;
  status: "pending_guardian" | "active";
  digest: boolean;
  ends_at: string;
  is_you: boolean;
};

function minorsBody(grants: Grant[]) {
  return {
    items: [
      {
        link_id: "11110000-0000-4000-8000-0000000000e1",
        minor_athlete_id: NORA_ID,
        minor_display_name: "Nora",
        status: "active",
        active_from: "2026-09-03T09:00:00Z",
        grants,
      },
    ],
  };
}

test("guardian approves what they saw; a changed grant is shown again; no self-approval", async ({ page }) => {
  await signUpViaApi(page, { display_name: "Alex", email: uniqueEmail("guardian") });

  let kim: Grant = {
    id: KIM_GRANT,
    role: "coach",
    categories: ["training", "load"],
    grantee_display_name: "Coach Kim",
    status: "pending_guardian",
    digest: false,
    ends_at: ENDS_AT,
    is_you: false,
  };
  const self: Grant = { ...kim, id: SELF_GRANT, categories: ["training"], grantee_display_name: "Alex", is_you: true };
  let minorsFetches = 0;
  const approveBodies: unknown[] = [];

  await page.route("**/api/v1/guardian/minors", async (route: Route) => {
    minorsFetches += 1;
    await route.fulfill({ json: minorsBody([kim, self]) });
  });
  await page.route(`**/api/v1/guardian/minors/${NORA_ID}/proposals`, (route) => route.fulfill({ json: { items: [] } }));
  await page.route(`**/api/v1/guardian/grants/${KIM_GRANT}/approve`, async (route) => {
    const body = route.request().postDataJSON() as { categories: string[]; digest: boolean; ends_at: string };
    approveBodies.push(body);
    if (approveBodies.length === 1) {
      // The minor dropped Training and turned the overview on after the guardian opened the page.
      kim = { ...kim, categories: ["load"], digest: true };
      await route.fulfill({ status: 409, json: { detail: { code: "invalid_grant_state", message: CHANGED } } });
      return;
    }
    kim = { ...kim, status: "active" };
    await route.fulfill({ json: kim });
  });

  await page.goto("/guardian");
  const waiting = page.getByRole("region", { name: "Waiting for your approval, Nora" });
  const rows = waiting.getByTestId("guardian-grant");
  await expect(rows).toHaveCount(2);
  const kimRow = rows.filter({ hasText: "Coach Kim, coach" });
  const selfRow = rows.filter({ hasText: "Alex, coach" });

  // Coach with Training: approving also lets them propose; the self grant can't be approved here.
  await expect(kimRow.getByTestId("training-proposals-note")).toHaveText(
    "Approving Training also lets them propose planned sessions. You can see every proposal under this athlete's plans.",
  );
  await expect(selfRow.getByTestId("is-you-note")).toHaveText("You can't approve sharing with yourself. Another guardian needs to approve it.");
  await expect(selfRow.getByRole("button", { name: /^Approve/ })).toHaveCount(0);
  await expect(selfRow.getByRole("button", { name: "Decline: Alex, coach" })).toBeVisible();
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // First approval: the body is what the card showed; the API says it changed.
  await kimRow.getByRole("button", { name: "Approve: Coach Kim, coach" }).click();
  await expect(waiting.getByTestId("grant-changed-notice")).toHaveText(CHANGED);
  expect(approveBodies[0]).toEqual({ categories: ["training", "load"], digest: false, ends_at: ENDS_AT });
  await expect.poll(() => minorsFetches).toBeGreaterThanOrEqual(2);
  await expect(kimRow.getByRole("list", { name: "Shared with Coach Kim" })).toHaveText("Load");
  await expect(kimRow).toContainText("Includes the coach's summary of changes");
  await expect(kimRow.getByTestId("training-proposals-note")).toHaveCount(0);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // Second approval sends the new version and succeeds.
  await kimRow.getByRole("button", { name: "Approve: Coach Kim, coach" }).click();
  const active = page.getByRole("region", { name: "Active sharing, Nora" });
  await expect(active.getByTestId("guardian-grant")).toHaveCount(1);
  expect(approveBodies[1]).toEqual({ categories: ["load"], digest: true, ends_at: ENDS_AT });
  await expect(page.getByTestId("grant-changed-notice")).toHaveCount(0);
  await expect(rows).toHaveCount(1);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);
});
