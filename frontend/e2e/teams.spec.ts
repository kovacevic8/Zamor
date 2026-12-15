import { expect, test, type Browser, type Page } from "@playwright/test";
import {
  RUNNER_TIMEZONE,
  acceptInvitationsViaApi,
  checkScreen,
  expectNoAlarmWording,
  expectNoSeriousAxeViolations,
  signUpViaApi,
  uniqueEmail,
} from "./helpers";

async function newAccount(browser: Browser, name: string, primaryUse: "athlete" | "staff" = "staff"): Promise<{ page: Page; email: string }> {
  const context = await browser.newContext();
  const page = await context.newPage();
  const email = uniqueEmail(name.toLowerCase().replace(/\W+/g, ""));
  await signUpViaApi(page, { verified: true, display_name: name, email, timezone: RUNNER_TIMEZONE, primary_use: primaryUse });
  return { page, email };
}

/** The invited person answers their team invitation through the API (the UI path is covered for the athlete). */
async function acceptTeamInvitationViaApi(page: Page): Promise<void> {
  const listed = await page.request.get("/api/v1/memberships/invitations");
  expect(listed.status(), await listed.text()).toBe(200);
  const { items } = (await listed.json()) as { items: { id: string }[] };
  expect(items.length).toBeGreaterThan(0);
  for (const item of items) {
    const answered = await page.request.post(`/api/v1/memberships/invitations/${item.id}/accept`);
    expect(answered.status(), await answered.text()).toBe(200);
  }
}

/**
 * Phase 7b end to end (AC7b.6, AC7b.8, ROADMAP 7b item 5) on 375x812 with four accounts:
 * an admin creates an organization and its first team on /teams and invites an athlete, a coach
 * and a physio from the team page; the athlete joins from the invitation on /teams; the athlete
 * shares training and restriction summaries with the coach through the team (Share with
 * someone, "Through a team") and clinical notes with the physio; the physio's record editor on
 * the athlete page offers a restriction summary and no clinical note (CLINICAL_NOTES_ENABLED is
 * off in e2e, AC7b.8); the share dialog shows exactly who will see it, which fields and until
 * when before approving; the coach finds it on their home. The athlete leaves the team and the
 * transition report lists what was shared, with whom and until when, and the summary the coach
 * no longer sees; the coach's home no longer shows it.
 */
test("teams, a restriction summary shared through the team, and the transition report after leaving", async ({ page, browser }) => {
  test.setTimeout(150_000);
  const admin = await newAccount(browser, "Jo Admin");
  const coach = await newAccount(browser, "Coach Kim");
  const physio = await newAccount(browser, "Lee Physio");
  const athleteEmail = uniqueEmail("ana");
  await signUpViaApi(page, { verified: true, display_name: "Ana", email: athleteEmail, timezone: RUNNER_TIMEZONE });
  const athleteId = ((await (await page.request.get("/api/v1/auth/me")).json()) as { athlete: { id: string } }).athlete.id;

  // The admin creates the organization with its first team.
  await admin.page.goto("/teams");
  await expect(admin.page.getByRole("heading", { level: 1, name: "Teams" })).toBeVisible();
  await admin.page.getByLabel("Organization name").fill("Riverside Club");
  await admin.page.getByLabel("First team name (optional)").fill("Riverside U18");
  await admin.page.getByRole("button", { name: "Create organization" }).click();
  await expect(admin.page.getByTestId("teams-notice")).toHaveText("Organization created.");
  await admin.page.getByTestId("team-row").filter({ hasText: "Riverside U18" }).click();
  await expect(admin.page.getByRole("heading", { level: 1, name: "Riverside U18" })).toBeVisible();
  const teamId = admin.page.url().split("/teams/")[1]!;

  // Invitations by role from the team page; each waits under a masked email.
  const invites = [
    [athleteEmail, "Athlete"],
    [coach.email, "Coach"],
    [physio.email, "Physio"],
  ] as const;
  for (const [index, [email, role]] of invites.entries()) {
    await admin.page.getByLabel("Their email").fill(email);
    await admin.page.getByLabel("Role").selectOption({ label: role });
    await admin.page.getByRole("button", { name: "Send invitation" }).click();
    await expect(admin.page.getByTestId("team-notice")).toHaveText("Invitation saved. They'll see it when they sign in with this email.");
    // The form clears once saved; wait for it before typing the next address.
    await expect(admin.page.getByTestId("sent-invitation")).toHaveCount(index + 1);
    await expect(admin.page.getByLabel("Their email")).toHaveValue("");
  }
  await expect(admin.page.getByTestId("sent-invitation")).toHaveCount(3);
  await checkScreen(admin.page);
  await expectNoSeriousAxeViolations(admin.page);

  // The athlete joins from /teams; membership alone shares nothing.
  await page.goto("/teams");
  const invitation = page.getByTestId("team-invitation");
  await expect(invitation).toContainText("Jo Admin invited you to join Riverside U18 (Riverside Club) as an athlete.");
  await invitation.getByRole("button", { name: "Join team" }).click();
  await expect(page.getByTestId("teams-notice")).toHaveText("You joined the team. It sees your name and role, nothing else.");
  await expect(page.getByTestId("team-row").filter({ hasText: "Riverside U18" })).toBeVisible();
  await acceptTeamInvitationViaApi(coach.page);
  await acceptTeamInvitationViaApi(physio.page);

  // The team switcher in the header lists the team.
  await page.getByTestId("team-switcher").click();
  await expect(page.getByRole("list", { name: "Switch team" }).getByRole("link", { name: /Riverside U18/ })).toBeVisible();
  await page.keyboard.press("Escape");

  // The athlete shares with the coach through the team, each category its own opt-in.
  await page.goto("/you/sharing");
  await page.getByRole("button", { name: "Share with someone" }).click();
  const form = page.getByTestId("grant-form");
  await form.getByLabel("Their account email").fill(coach.email);
  await form.getByLabel("Through a team").selectOption({ label: "Riverside U18 (Riverside Club)" });
  await form.getByRole("checkbox", { name: /^Training/ }).check();
  await form.getByRole("checkbox", { name: /^Restriction summaries/ }).check();
  await form.getByLabel("What it's for").fill("Riverside season");
  await form.getByRole("button", { name: "Send invitation" }).click();
  await expect(page.getByTestId("invitation-sent")).toBeVisible();
  await expect(page.getByTestId("grant-team-scope")).toHaveText("Through a team. Ends when either of you leaves it.");
  // ... and clinical notes with the physio (through the API, same rules).
  const endsAt = new Date(Date.now() + 60 * 24 * 3600 * 1000).toISOString();
  const physioGrant = await page.request.post("/api/v1/sharing/grants", {
    data: { grantee_email: physio.email, role: "physio", categories: ["clinical"], purpose: "Riverside physio", ends_at: endsAt, digest: false, team_id: teamId },
  });
  expect(physioGrant.status(), await physioGrant.text()).toBe(201);
  await acceptInvitationsViaApi(coach.page);
  await acceptInvitationsViaApi(physio.page);

  // The physio's editor: a restriction summary, and no clinical note while the setting is off (AC7b.8).
  await physio.page.goto(`/shared/${athleteId}`);
  await expect(physio.page.getByRole("heading", { level: 1, name: "Ana" })).toBeVisible();
  const tabs = physio.page.getByRole("tablist", { name: "Sections" });
  await expect(tabs.getByRole("tab")).toHaveText(["Timeline", "Team & Access"]);
  await tabs.getByRole("tab", { name: "Timeline" }).click();
  await physio.page.getByRole("button", { name: "Write a note" }).click();
  const editor = physio.page.getByTestId("record-editor");
  await expect(editor.getByTestId("record-type-fixed")).toHaveText("Restriction summary");
  await expect(editor.getByText("Clinical note")).toHaveCount(0);
  expect((await (await physio.page.request.get("/api/v1/records/capabilities")).json()) as unknown).toEqual({ clinical_notes_enabled: false });
  await editor.getByLabel("Line 1").fill("No overhead serving");
  await editor.getByRole("checkbox", { name: "Coach Kim · Coach" }).check();
  const endsOn = await editor.getByLabel("Until (at most 90 days later)").inputValue();
  await editor.getByRole("button", { name: "Save draft" }).click();
  await expect(physio.page).toHaveURL(/\/records\//);
  await expect(physio.page.getByTestId("record-status")).toHaveText("Draft");

  // The share dialog: exactly who, which fields and until when, before approving.
  await physio.page.getByRole("button", { name: "Approve" }).click();
  const dialog = physio.page.getByRole("dialog", { name: "Check before you share" });
  await expect(dialog.getByTestId("coaches-see-only")).toHaveText("Coaches see only these lines.");
  await expect(dialog.getByTestId("share-recipients")).toHaveText("Coach Kim · Coach");
  await expect(dialog.getByTestId("share-fields")).toContainText("The restriction lines");
  await expect(dialog.getByTestId("share-fields")).toContainText("The end date");
  await expect(dialog.getByTestId("share-lines")).toHaveText("No overhead serving");
  const until = new Intl.DateTimeFormat("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" }).format(new Date(`${endsOn}T12:00:00`));
  await expect(dialog.getByTestId("share-period")).toContainText(`until ${until}`);
  await expect(dialog).toContainText("They never see a clinical note.");
  await expectNoSeriousAxeViolations(physio.page);
  await dialog.getByRole("button", { name: "Approve and share" }).click();
  await expect(physio.page.getByTestId("record-status")).toHaveText("Approved");

  // The coach finds it on their home.
  await coach.page.goto("/home");
  await expect(coach.page.getByTestId("home-summary")).toContainText("No overhead serving");
  await expectNoAlarmWording(coach.page);

  // The athlete leaves the team: the transition report says what was shared, with whom, until when.
  await page.goto(`/teams/${teamId}`);
  await expect(page.getByText("You see the staff and yourself.")).toBeVisible();
  const own = page.getByTestId("roster-member").filter({ hasText: "(you)" });
  await own.getByRole("button", { name: "Leave team" }).click();
  await own.getByRole("button", { name: "Leave team" }).click();
  await expect(page.getByTestId("team-ended-notice")).toHaveText("2 sharings through this team ended.");
  const report = page.getByTestId("transition-report");
  await expect(report).toContainText("You left Riverside U18 (Riverside Club).");
  const grants = report.getByTestId("report-grant");
  await expect(grants).toHaveCount(2);
  const coachRow = grants.filter({ hasText: "Coach Kim" });
  await expect(coachRow).toContainText("Coach Kim · Coach");
  await expect(coachRow).toContainText("Training, Restriction summaries");
  await expect(coachRow).toContainText(/Was shared until \w{3},? \d+ \w{3} \d{4}\. Ended \w{3},? \d+ \w{3} \d{4}\./);
  await expect(grants.filter({ hasText: "Lee Physio" })).toContainText("Clinical notes");
  await expect(report.getByTestId("report-summary")).toContainText("Coach Kim");
  await expect(report.getByTestId("report-summary")).toContainText(`Was visible until ${until}.`);
  // The API's fixed note, shown verbatim (its wording lives in backend/app/schemas/teams.py).
  await expect(report.getByTestId("report-records-note")).toContainText("Records written in this team's context stay part of your record.");
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);

  // The report stays reachable from /teams.
  await page.goto("/teams");
  await page.getByTestId("transition-row").first().click();
  await expect(page.getByRole("heading", { level: 1, name: "What changed" })).toBeVisible();
  await expect(page.getByTestId("report-grant")).toHaveCount(2);

  // The coach no longer sees the summary.
  await coach.page.goto("/home");
  await expect(coach.page.getByRole("heading", { name: "Your athletes" })).toBeVisible();
  await expect(coach.page.getByTestId("home-summary")).toHaveCount(0);
});
