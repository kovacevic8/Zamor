import { expect, test } from "@playwright/test";
import {
  RUNNER_TIMEZONE,
  checkLoadScreen,
  checkScreen,
  createSessionViaApi,
  expectNoSeriousAxeViolations,
  localIsoDate,
  signUpViaApi,
} from "./helpers";

/**
 * Phase 4 tournaments end to end on 375x812: a tournament created on History's Tournaments tab
 * (yesterday to tomorrow) lists today's session and its match; its brief counts the session three
 * days ago as plain facts with the estimated AU, a confidence and a source; edit; delete returns to
 * the list and the match stays on its session.
 */
test("create a tournament, read its brief, edit it, delete it and keep the match", async ({ page }) => {
  await signUpViaApi(page, { timezone: RUNNER_TIMEZONE });
  // Before the tournament: 60 min x RPE 6 = 360 AU, three days ago.
  await createSessionViaApi(page, { session_date: localIsoDate(-3), duration_min: 60, session_rpe: 6, surface: "clay" });

  await page.goto("/history?tab=tournaments");
  await expect(page.getByRole("tab", { name: "Tournaments" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByText("No tournaments yet.", { exact: false })).toBeVisible();
  await checkScreen(page);
  await page.getByRole("button", { name: "Add a tournament" }).click();
  await page.locator("#new-tournament-name").fill("Autumn Open");
  await page.locator("#new-tournament-start_date").fill(localIsoDate(-1));
  await page.locator("#new-tournament-end_date").fill(localIsoDate(1));
  await page.locator("#new-tournament-surface").selectOption("clay");
  await page.getByRole("button", { name: "Save tournament" }).click();
  await expect(page).toHaveURL(/\/tournaments\/[0-9a-f-]{36}$/);
  const tournamentId = page.url().split("/").at(-1)!;
  await expect(page.getByRole("heading", { level: 1, name: "Autumn Open" })).toBeVisible();

  // Today's match, linked to the tournament (the review has no tournament picker; the API does).
  const sessionId = await createSessionViaApi(
    page,
    { session_date: localIsoDate(0), duration_min: 90, session_rpe: 7, surface: "clay", canonical_id: "tennis_match", kind: "match", name_raw: "match" },
    { matches: [{ score: "6-3 6-4", result: "won", opponent_level: "4.5", surface: null, self_rating: 8, tournament_id: tournamentId }] },
  );
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Autumn Open" })).toBeVisible();
  await expect(page.getByTestId("tournament-meta")).toContainText("Clay");

  const matchesCard = page.getByRole("region", { name: "Matches" });
  const match = matchesCard.getByTestId("tournament-match");
  await expect(match).toHaveCount(1);
  await expect(match).toContainText("Won · 6-3 6-4 · vs 4.5 · Clay · Your rating 8/10");
  await expect(match).toHaveAttribute("href", `/sessions/${sessionId}`);
  const sessionsCard = page.getByRole("region", { name: "Sessions during the tournament" });
  await expect(sessionsCard.getByTestId("tournament-session")).toHaveCount(1);
  await expect(sessionsCard.getByTestId("tournament-session")).toContainText("Tennis · 90 min · Clay · 1 match");

  // The brief: facts from the athlete's own log, the estimate with its confidence and source.
  const brief = page.getByRole("region", { name: "Before the tournament" });
  await expect(brief.getByTestId("brief-start")).toHaveText("Started yesterday");
  await expect(brief.getByTestId("brief-intro")).toHaveText(/^Facts from your own log\. Nothing here is advice\. Counted up to /);
  await expect(brief.getByText("the day before the first day", { exact: false })).toBeVisible();
  const week = brief.getByTestId("brief-7");
  await expect(week).toContainText("Last 7 days: 1 session, 360 AU, 0 matches");
  // 2026-12-02: no Low / Medium / High confidence word on screens; facts instead (docs/DESIGN.md 16.10).
  await expect(week).not.toContainText(/confidence/i);
  await expect(week.getByText("Reported by you")).toBeVisible();
  await expect(brief.getByTestId("brief-28")).toContainText("Last 28 days: 1 session, 360 AU, 0 matches");
  await expect(brief.getByTestId("brief-surfaces")).toContainText("Last 28 days on clay: 60 min");
  await expect(brief.getByTestId("brief-surfaces")).toContainText("Matches on clay in the last 28 days: 0");
  // The method is on the Science page (trim of 2026-12-03).
  await expect(brief.getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science#session-load");
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // Edit: rename and add a location.
  await page.getByRole("button", { name: "Edit tournament" }).click();
  await page.locator("#edit-tournament-name").fill("Autumn Open 2026");
  await page.locator("#edit-tournament-location").fill("Riverside Club");
  await page.getByRole("button", { name: "Save tournament" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Autumn Open 2026" })).toBeVisible();
  await expect(page.getByTestId("tournament-meta")).toContainText("Clay · Riverside Club");
  await checkLoadScreen(page);

  // The list shows it; the row opens the tournament.
  await page.getByRole("link", { name: "Back to tournaments" }).click();
  await expect(page).toHaveURL(/\/history\?tab=tournaments$/);
  const list = page.getByRole("list", { name: "Tournaments" });
  await expect(list.getByRole("link")).toHaveCount(1);
  await expect(list.getByRole("link")).toContainText("Autumn Open 2026");
  await expect(list.getByRole("link")).toContainText("Riverside Club");
  await checkScreen(page);
  await list.getByRole("link").click();
  await expect(page).toHaveURL(`/tournaments/${tournamentId}`);

  // Delete: confirmation says the matches stay; back on the list it is gone.
  await page.getByRole("button", { name: "Delete tournament" }).click();
  await expect(page.getByText("Delete this tournament? Its matches stay with their sessions.")).toBeVisible();
  await page.getByRole("button", { name: "Yes, delete" }).click();
  await expect(page).toHaveURL(/\/history\?tab=tournaments$/);
  await expect(page.getByText("No tournaments yet.", { exact: false })).toBeVisible();

  // The match is still on its session, now without a tournament.
  await page.goto(`/sessions/${sessionId}`);
  await expect(page.getByRole("region", { name: "Matches" }).getByTestId("match-summary")).toHaveText("Won · 6-3 6-4 · vs 4.5 · Clay · Your rating 8/10");
  const detail = await page.request.get(`/api/v1/sessions/${sessionId}`);
  expect(((await detail.json()) as { matches: Array<{ tournament_id: string | null }> }).matches).toEqual([
    expect.objectContaining({ tournament_id: null }),
  ]);
});
