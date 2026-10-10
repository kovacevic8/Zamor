import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { checkLoadScreen, expectNoAlarmWording, mondayOf, uniqueEmail } from "./helpers";

const EXPLAIN = "How was this calculated?";

/** Serious or critical axe violations on the current page (the bar for AC2.5 in a real browser). */
async function seriousViolations(page: Page) {
  const results = await new AxeBuilder({ page }).analyze();
  return results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
}

/**
 * AC2.4 / AC2.5 / AC2.6 end to end on 375x812 against the stub parser: log a session, set its
 * RPE, read its estimated load on the detail screen, open "How was this calculated?", correct
 * the session RPE through PATCH /sessions/{id}, see the week and the body map, map the unmatched
 * drill through "Help us understand this drill" and see the region estimates appear.
 */
test("session load, weekly total, body map and the unmapped-drill picker", async ({ page }) => {
  // Sign up (adult) through the form and log a session.
  await page.goto("/signup");
  await page.getByLabel("Name").fill("Ana");
  await page.getByLabel("Email").fill(uniqueEmail("load"));
  await page.getByLabel("Password").fill("correct horse battery");
  await page.getByLabel("Date of birth").fill("1995-05-05");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/today$/);

  await page.getByLabel("What did you do today?").fill("45 min rallying, felt good");
  await page.getByRole("button", { name: "Parse" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Decode session" })).toBeVisible();
  await expect(page.getByLabel("Total duration (min)")).toHaveValue("45");
  await page.getByLabel("Session RPE (0-10)").fill("6");
  await page.getByRole("button", { name: "Add to my body load" }).click();
  await expect(page).toHaveURL(/\/sessions\/[0-9a-f-]{36}$/);
  const sessionId = page.url().split("/").at(-1)!;
  // The rule-set versions the page must print come from the API itself, so a knowledge-base or
  // engine bump never silently passes with a stale string.
  const estimate = await page.request.get(`/api/v1/load/sessions/${sessionId}`);
  expect(estimate.ok()).toBe(true);
  const { kb_version, engine_version } = (await estimate.json()) as { kb_version: string; engine_version: string };
  expect(kb_version).toMatch(/^\d+\.\d+\.\d+$/);
  expect(engine_version).toMatch(/^\d+\.\d+\.\d+$/);
  const versionsLine = `Knowledge base version ${kb_version} · Engine version ${engine_version}`;

  // Detail: the estimated session load, 45 min x RPE 6 = 270 AU, with confidence and source.
  const loadCard = page.getByRole("region", { name: "Estimated load" });
  await expect(loadCard.getByText("Estimated session load")).toBeVisible();
  await expect(loadCard.getByTestId("load-stat-value")).toHaveText("270 AU");
  await expect(loadCard.getByTestId("load-stat")).toContainText(/confidence/i);
  await expect(loadCard.getByText("Reported by you")).toBeVisible();
  await checkLoadScreen(page);

  // AC2.4: tap "How was this calculated?" -> activity, formula, versions, assumptions.
  await loadCard.getByRole("button", { name: EXPLAIN }).click();
  const sheet = page.getByRole("dialog", { name: EXPLAIN });
  await expect(sheet).toBeVisible();
  // Once as the activity row, once under "Not included".
  await expect(sheet.getByText("45 min rallying, felt good")).toHaveCount(2);
  await expect(sheet.getByText(/Session load = duration \(minutes\) x session RPE/)).toBeVisible();
  await expect(sheet.getByTestId("explain-formula")).toContainText("session_rpe");
  await expect(sheet.getByTestId("explain-versions")).toHaveText(versionsLine);
  await expect(sheet.getByText("Session load uses the session's duration and RPE as you logged them.")).toBeVisible();
  await expect(sheet.getByText("Not matched: We couldn't match this to an activity we know.")).toBeVisible();
  await expectNoAlarmWording(page);
  await sheet.getByRole("button", { name: "Done" }).click();
  await expect(sheet).toHaveCount(0);

  // Session-level correction: RPE 6 -> 7 through PATCH /sessions/{id}; the load becomes 315 AU.
  await page.getByRole("button", { name: "Edit session" }).click();
  const rpe = page.getByLabel("Session RPE (0-10)");
  await expect(rpe).toHaveValue("6");
  await rpe.fill("7");
  await page.getByRole("button", { name: "Save session" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Session saved. 1 correction recorded." })).toBeVisible();
  await expect(loadCard.getByTestId("load-stat-value")).toHaveText("315 AU");
  await expect(page.getByTestId("session-rpe")).toHaveText("7");
  const corrections = page.getByRole("list", { name: "Corrections" });
  await expect(corrections).toContainText("Session Session RPE 6 -> 7");
  await expect(corrections.locator("[data-field='session_rpe']")).toHaveText("Session RPE");
  await checkLoadScreen(page);

  // Trends: the weekly total is 315 AU "Estimated"; Detailed shows the day (315) and the averages;
  // the explanation lists the session. The old /week link redirects here with its ?start=.
  const detail = await page.request.get(`/api/v1/sessions/${sessionId}`);
  expect(detail.ok()).toBe(true);
  const sessionDate = ((await detail.json()) as { session_date: string }).session_date;
  const weekStart = mondayOf(sessionDate);
  await page.goto(`/week?start=${weekStart}`);
  await expect(page).toHaveURL(`/trends?start=${weekStart}`);
  await expect(page.getByRole("heading", { level: 1, name: "Trends" })).toBeVisible();
  await expect(page.getByText("Estimated weekly total")).toBeVisible();
  const weeklyTotal = page.getByTestId("load-stat").first();
  await expect(weeklyTotal.getByTestId("load-stat-value")).toHaveText("315 AU");
  // The week's numbers carry a confidence and the least certain source among its sessions.
  await expect(weeklyTotal).toContainText(/confidence/i);
  await expect(weeklyTotal.getByText("Reported by you")).toBeVisible();
  await expect(page.getByText("1 of 7 days logged")).toBeVisible();
  await checkLoadScreen(page);
  expect(await seriousViolations(page)).toEqual([]);

  // The heatmap (engine 0.2.3 `by_day`): 16 region rows, Mon-Sun, every cell named with its AU value;
  // the region estimates are still 0 before the drill is matched, so every cell reads 0.
  const heatmap = page.getByRole("region", { name: "Estimated exposure by region" });
  const weekGrid = heatmap.getByRole("table", { name: "Estimated exposure by region and day this week, in AU" });
  await expect(weekGrid.getByRole("rowheader")).toHaveCount(16);
  await expect(weekGrid.getByRole("cell")).toHaveCount(16 * 7);
  await expect(weekGrid.getByRole("cell", { name: /^Quadriceps, \w+day, estimated 0 AU$/ })).toHaveCount(7);
  await expect(heatmap.getByText("Levels are relative to the largest cell in the grid.", { exact: false })).toBeVisible();
  // 4 weeks: the four weeks ending with the shown one, each column named "week of <Monday>".
  await page.getByRole("tablist", { name: "Period" }).getByRole("tab", { name: "4 weeks" }).click();
  const fourWeeks = heatmap.getByRole("table", { name: "Estimated exposure by region over the four weeks ending with this one, in AU" });
  await expect(fourWeeks.getByRole("columnheader")).toHaveCount(5);
  await expect(fourWeeks.getByRole("cell", { name: /^Quadriceps, week of \w{3} \d+ \w+, estimated 0 AU$/ })).toHaveCount(4);
  await expect(heatmap.getByText(/couldn't be fetched/)).toHaveCount(0);
  await checkLoadScreen(page);
  expect(await seriousViolations(page)).toEqual([]);
  await page.getByRole("tablist", { name: "Period" }).getByRole("tab", { name: "Week", exact: true }).click();

  await page.getByRole("tab", { name: "Detailed" }).click();
  await expect(page.getByTestId("day-value").filter({ hasText: /^315$/ })).toHaveCount(1);
  await expect(page.getByText("Estimated rolling daily average (7 days)")).toBeVisible();
  await expect(page.getByText("Estimated rolling daily average (28 days)")).toBeVisible();
  const sessionsList = page.getByRole("list", { name: "Sessions this week" });
  await expect(sessionsList.getByRole("link")).toHaveCount(1);
  await expect(sessionsList).toContainText("315 AU estimated");
  await checkLoadScreen(page);
  expect(await seriousViolations(page)).toEqual([]);

  await page.getByRole("button", { name: EXPLAIN }).first().click();
  const weekSheet = page.getByRole("dialog", { name: EXPLAIN });
  await expect(weekSheet.getByText("Weekly total", { exact: true })).toBeVisible();
  const sheetSessions = weekSheet.getByRole("list", { name: "Sessions this week" });
  await expect(sheetSessions.getByRole("link")).toHaveCount(1);
  await expect(sheetSessions.getByRole("link")).toHaveAttribute("href", `/sessions/${sessionId}`);
  await expect(sheetSessions).toContainText("315 AU estimated");
  await expect(sheetSessions).toContainText("Reported by you");
  await expect(sheetSessions).toContainText("1 not matched");
  await expect(
    weekSheet.getByText("The confidence shown is for the knowledge-base matching of this week's activities. Session loads use the durations and RPEs you logged."),
  ).toBeVisible();
  await expectNoAlarmWording(page);
  await weekSheet.getByRole("button", { name: "Done" }).click();

  // The bottom nav keeps the shown week when switching to Body.
  await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Body" }).click();
  await expect(page).toHaveURL(`/body?start=${weekStart}`);
  await expect(page.getByRole("heading", { level: 1, name: "Body load" })).toBeVisible();

  // AC2.6: the unmatched drill is listed with "Help us understand this drill".
  const unmapped = page.getByRole("region", { name: "Not included yet" });
  await expect(unmapped.getByText("45 min rallying, felt good")).toBeVisible();
  await expect(unmapped.getByText("We couldn't match this to an activity we know.")).toBeVisible();
  await expect(unmapped.getByRole("link", { name: "Open session" })).toHaveAttribute("href", `/sessions/${sessionId}`);
  // Before the match every region reads 0.
  await expect(page.getByTestId("region-label-quadriceps")).toHaveText("0");
  await checkLoadScreen(page);

  await unmapped.getByRole("button", { name: "Help us understand this drill" }).click();
  const picker = page.getByRole("dialog", { name: "Help us understand this drill" });
  await picker.getByLabel("Search activities").fill("rally");
  const choice = picker.getByRole("list", { name: "Activities" }).getByRole("button", { name: /Groundstroke rallying/ });
  await expect(choice).toBeVisible();
  await choice.click();

  // The item disappears, the estimates refresh and the map shows numbers.
  // The notice uses the knowledge-base name the athlete picked, not the id.
  await expect(page.getByRole("status")).toContainText('Matched "45 min rallying, felt good" to Groundstroke rallying.');
  await expect(unmapped.getByText("Every activity this week was matched to the knowledge base.")).toBeVisible();
  await expect(page.getByTestId("region-label-quadriceps")).toHaveText(/^[1-9]\d*$/);
  const quads = page.getByRole("button", { name: /^Quadriceps: \d+ AU estimated, .*confidence$/ });
  await expect(quads).toHaveAttribute("aria-label", /AU estimated/);
  // The stat cards name the region with its estimate and link to its detail.
  const mostLoaded = page.locator("[data-stat-card='mostLoaded']");
  await expect(mostLoaded).toContainText(/Estimated \d+ AU/);
  await expect(mostLoaded).toHaveAttribute("href", /\/body\?start=.*&region=/);
  await checkLoadScreen(page);
  expect(await seriousViolations(page)).toEqual([]);

  // Tap the region: the detail (/body?region=quadriceps) has the level pill, the total and
  // "What built it" with the contributor and its percentage.
  await quads.click();
  await expect(page).toHaveURL(`/body?start=${weekStart}&region=quadriceps`);
  const breakdown = page.getByRole("region", { name: "Quadriceps" });
  await expect(breakdown.getByRole("heading", { level: 1, name: "Quadriceps" })).toBeVisible();
  await expect(breakdown.getByText("relative to your other regions this week")).toBeVisible();
  await expect(breakdown.getByText("Estimated region total")).toBeVisible();
  await expect(breakdown.getByText("Groundstroke rallying")).toBeVisible();
  await expect(breakdown.getByText(/\d+ AU · 100%/).first()).toBeVisible();
  // The "Last 28 days" card: 28 bars, each named with its date and AU value, the mean printed.
  const history = breakdown.getByRole("region", { name: "Last 28 days" });
  await expect(history.getByText("daily estimate (AU)")).toBeVisible();
  const bars = history.getByTestId("history-bar");
  await expect(bars).toHaveCount(28);
  for (const bar of await bars.all()) {
    expect(await bar.getAttribute("aria-label")).toMatch(/^\w{3} \d+ \w+, estimated \d+ AU$/);
  }
  await expect(history.locator("[data-testid='history-bar'][data-current='true']")).toHaveCount(7);
  await expect(history.getByTestId("history-mean")).toContainText(/Average of the 28 days shown: Estimated \d+ AU/);
  await expect(history.getByTestId("history-mean")).toContainText(/confidence/i);
  await expect(history.getByText(/couldn't be fetched/)).toHaveCount(0);
  // The session's day carries the region's estimate; the other 27 days read 0.
  await expect(history.locator("[data-testid='history-bar'][aria-label$=', estimated 0 AU']")).toHaveCount(27);
  await checkLoadScreen(page);
  expect(await seriousViolations(page)).toEqual([]);

  // ... and its own "How was this calculated?" opens the sheet.
  await breakdown.getByRole("button", { name: EXPLAIN }).click();
  const regionSheet = page.getByRole("dialog", { name: EXPLAIN });
  await expect(regionSheet).toBeVisible();
  await expect(regionSheet.getByText("Contributed", { exact: false })).toBeVisible();
  await expect(regionSheet.getByTestId("explain-versions")).toHaveText(versionsLine);
  await expectNoAlarmWording(page);
  await regionSheet.getByRole("button", { name: "Done" }).click();

  // Back returns to the map with the week kept.
  await page.getByRole("button", { name: "Back to all regions" }).click();
  await expect(page).toHaveURL(`/body?start=${weekStart}`);
  await expect(page.getByRole("heading", { level: 1, name: "Body load" })).toBeVisible();

  // Today shows the same week with the stat cards and the composer below.
  await page.goto("/today");
  await expect(page.getByRole("heading", { level: 1, name: "Your body this week" })).toBeVisible();
  await expect(page.getByText("Estimated weekly total")).toBeVisible();
  await expect(page.locator("[data-stat-card='mostLoaded']")).toContainText("Quadriceps");
  await expect(page.getByRole("heading", { level: 2, name: "What did you do today?" })).toBeVisible();
  await checkLoadScreen(page);
  expect(await seriousViolations(page)).toEqual([]);

  // The detail now lists the session's own region estimates and the activity-level correction.
  await page.goto(`/sessions/${sessionId}`);
  const regions = page.getByRole("list", { name: "Regions this session" });
  await expect(regions.getByRole("listitem").first()).toContainText(/\d+ AU estimated/);
  await expect(page.getByRole("list", { name: "Corrections" })).toContainText("Activity 1 Matched activity empty -> tennis_groundstroke_rally");
  await checkLoadScreen(page);
});
