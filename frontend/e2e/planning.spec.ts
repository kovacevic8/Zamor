import { expect, test } from "@playwright/test";
import {
  RUNNER_TIMEZONE,
  acceptInvitationsViaApi,
  checkLoadScreen,
  expectFitsViewport,
  expectNoAlarmWording,
  expectNoSeriousAxeViolations,
  localIsoDate,
  signUpViaApi,
  uniqueEmail,
} from "./helpers";

/**
 * Phase 5 planning end to end on 375x812 against the real API (stub parser), with a coach and an
 * adult athlete (AC5.7, AC5.8, AC5.9 UI): the athlete shares Training and Load with the coach
 * (through the API, with the weekly overview option on); the coach proposes a group session
 * titled from the fixed list and built with the Decode review; the
 * athlete accepts it after adjusting the duration; the session detail shows planned vs logged
 * (AU, confidence, info control); the coach sees "Accepted" and the same comparison; the coach's
 * weekly overview renders with its "not warnings" line.
 */
test("coach proposes a group session; the athlete accepts with an adjustment; both see planned vs logged", async ({ page, browser }) => {
  const coachContext = await browser.newContext();
  const coach = await coachContext.newPage();
  const coachAccount = await signUpViaApi(coach, { verified: true, display_name: "Coach Kim", email: uniqueEmail("coach"), timezone: RUNNER_TIMEZONE });

  await signUpViaApi(page, { verified: true, display_name: "Ana", timezone: RUNNER_TIMEZONE });
  const endsAt = new Date(Date.now() + 30 * 24 * 3600 * 1000).toISOString();
  const grant = await page.request.post("/api/v1/sharing/grants", {
    data: { grantee_email: coachAccount.email, role: "coach", categories: ["training", "load"], purpose: "Autumn block", ends_at: endsAt, digest: true },
  });
  expect(grant.status(), await grant.text()).toBe(201);
  // Nothing is shared until the coach accepts the invitation.
  await acceptInvitationsViaApi(coach);

  // The coach builds the plan: a title from the fixed list (no free text), date, a description, then the review.
  await coach.goto("/coach");
  await expect(coach.getByRole("heading", { level: 1, name: "Coach" })).toBeVisible();
  await coach.getByRole("button", { name: "Propose a group session" }).click();
  const builder = coach.getByTestId("plan-builder");
  const picker = builder.getByTestId("athlete-picker");
  await expect(picker.getByRole("checkbox")).toHaveCount(1);
  await picker.getByRole("checkbox", { name: "Ana" }).check();
  const titles = builder.getByRole("group", { name: "Title" });
  await expect(titles.getByRole("radio")).toHaveCount(10);
  await expect(builder.getByTestId("title-counter")).toHaveCount(0);
  await expect(builder.getByRole("textbox", { name: "Title" })).toHaveCount(0);
  // Nothing chosen yet: a plain error, nothing parsed.
  await builder.getByLabel("Describe the session").fill("rally 60 min");
  await builder.getByRole("button", { name: "Build the plan" }).click();
  await expect(titles).toContainText("Choose a title.");
  await expect(coach.getByRole("heading", { level: 2, name: "Check the plan" })).toHaveCount(0);
  await titles.getByRole("radio", { name: "Technique session" }).check();
  await builder.getByLabel("Planned date").fill(localIsoDate(0));
  await expectFitsViewport(coach);
  await expectNoAlarmWording(coach);
  await expectNoSeriousAxeViolations(coach);
  await builder.getByRole("button", { name: "Build the plan" }).click();

  await expect(coach.getByRole("heading", { level: 2, name: "Check the plan" })).toBeVisible();
  await expect(coach.getByLabel(/Notes/)).toHaveCount(0);
  await coach.getByLabel("Session RPE (0-10)").fill("6");
  const card = coach.getByRole("listitem").filter({ hasText: "Activity 1" });
  await card.getByRole("button", { name: "Help us understand this drill" }).click();
  const kbPicker = coach.getByRole("dialog", { name: "Help us understand this drill" });
  await kbPicker.getByLabel("Search activities").fill("rally");
  await kbPicker.getByRole("button", { name: /Groundstroke rally/ }).first().click();
  await expect(kbPicker).toHaveCount(0);
  await checkLoadScreen(coach);
  await expectNoSeriousAxeViolations(coach);
  await coach.getByRole("button", { name: "Propose to 1 athlete" }).click();
  await expect(coach.getByTestId("proposal-notice")).toHaveText("Proposed. Each athlete decides whether to accept.");
  const group = coach.getByRole("list", { name: "Your proposals" }).getByTestId("group-card").first();
  await expect(group).toContainText("Technique session");
  await expect(group.getByTestId("recipient")).toContainText("Not answered yet");

  // The athlete sees the proposal from Today's Plans link and accepts it after an adjustment.
  await page.goto("/today");
  await expect(page.getByTestId("plans-link")).toContainText("1 proposed to you");
  await page.getByTestId("plans-link").click();
  await expect(page.getByRole("heading", { level: 1, name: "Plans" })).toBeVisible();
  const proposal = page.getByRole("list", { name: "Proposed to you" }).getByTestId("plan-card");
  await expect(proposal).toContainText("Technique session");
  await expect(proposal).toContainText("Proposed by Coach Kim");
  await expect(proposal).toContainText("Tennis · 60 min · Session RPE 6");
  // A stored plan carries the knowledge-base name, never the coach's own words.
  await expect(proposal).not.toContainText("rally 60 min");
  await expect(page.getByTestId("guardian-sees-proposals")).toHaveCount(0);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  await proposal.getByRole("button", { name: "Accept: Technique session" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Accept this plan" })).toBeVisible();
  const duration = page.getByLabel("Total duration (min)");
  await expect(duration).toHaveValue("60");
  await duration.fill("70");
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);
  await page.getByRole("button", { name: "Accept and log" }).click();

  // The new session is the athlete's own, with planned vs logged.
  await expect(page).toHaveURL(/\/sessions\/[0-9a-f-]+$/);
  const pva = page.getByTestId("pva-card");
  await expect(pva.getByRole("heading", { name: "Planned vs logged" })).toBeVisible();
  const stats = pva.getByTestId("load-stat");
  await expect(stats.nth(0)).toContainText("Planned session load");
  await expect(stats.nth(0)).toContainText("360 AU");
  await expect(stats.nth(1)).toContainText("Logged session load");
  await expect(stats.nth(1)).toContainText("420 AU");
  // 2026-12-02: no Low / Medium / High confidence word on screens; facts instead (docs/DESIGN.md 16.10).
  await expect(stats.nth(0)).not.toContainText(/confidence/i);
  await expect(stats.nth(1)).not.toContainText(/confidence/i);
  await expect(pva.getByTestId("pva-change")).toHaveText("About 15% more than planned");
  await expect(pva.getByRole("list", { name: "Top regions, planned and logged" }).getByRole("listitem").first()).toContainText(/planned|plan|logged/i);
  // Phase 7b (AC7b.13): no "Estimated" on the numbers; the regions have their info control.
  await expect(pva.getByRole("list", { name: "Top regions, planned and logged" })).not.toContainText(/estimated/i);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // The coach sees the answer and the same comparison (the athlete shares Load).
  await coach.reload();
  const answered = coach.getByRole("list", { name: "Your proposals" }).getByTestId("group-card").first();
  await expect(answered.getByTestId("recipient")).toContainText("Accepted");
  await answered.getByRole("button", { name: "Planned vs logged: Ana" }).click();
  const coachView = answered.getByTestId("planned-vs-actual");
  await expect(coachView.getByTestId("pva-change")).toHaveText("About 15% more than planned");
  await expect(coachView).toContainText("AU");
  await checkLoadScreen(coach);
  await expectNoSeriousAxeViolations(coach);

  // The weekly overview renders: descriptions to review, never warnings.
  await coach.getByRole("link", { name: /Weekly overview/ }).click();
  await expect(coach).toHaveURL(/\/coach\/digest\?start=\d{4}-\d{2}-\d{2}$/);
  await expect(coach.getByRole("heading", { level: 1, name: "Weekly overview" })).toBeVisible();
  await expect(coach.getByTestId("digest-not-warnings")).toHaveText("These are descriptions to review, not warnings.");
  const entry = coach.getByTestId("digest-entry").filter({ hasText: "Ana" });
  await expect(entry).toContainText("of 7 days logged this week");
  await expect(entry).not.toContainText(/(low|medium|high) confidence/i);
  await checkLoadScreen(coach);
  await expectNoSeriousAxeViolations(coach);

  await coachContext.close();
});
