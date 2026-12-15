import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { agreeAndCreateAccount, checkLoadScreen, expectNoAlarmWording, mondayOf, uniqueEmail, preferDetailedView } from "./helpers";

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
  await preferDetailedView(page);
  await page.goto("/signup");
  await page.getByLabel("Name").fill("Ana");
  await page.getByLabel("Email").fill(uniqueEmail("load"));
  await page.getByLabel("Password").fill("correct horse battery");
  await page.getByLabel("Date of birth").fill("1995-05-05");
  await agreeAndCreateAccount(page);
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
  const loadCard = page.getByRole("region", { name: "Load", exact: true });
  await expect(loadCard.getByText("Session load", { exact: true })).toBeVisible();
  await expect(loadCard.getByTestId("load-stat-value")).toHaveText("270 AU");
  // 2026-12-02: no Low / Medium / High confidence word on screens; facts instead (docs/DESIGN.md 16.10).
  await expect(loadCard.getByTestId("load-stat-basis")).toHaveText("From the duration and effort rating logged");
  await expect(loadCard.getByTestId("load-stat")).not.toContainText(/confidence/i);
  await expect(loadCard.getByText("Reported by you")).toBeVisible();
  await checkLoadScreen(page);

  // AC2.4: tap "How was this calculated?" -> activity, formula, versions, assumptions.
  await loadCard.getByRole("button", { name: EXPLAIN }).click();
  const sheet = page.getByRole("dialog", { name: EXPLAIN });
  await expect(sheet).toBeVisible();
  // Once as the activity row, once under "Not included".
  await expect(sheet.getByText("45 min rallying, felt good")).toHaveCount(2);
  await expect(sheet.getByTestId("explain-rule")).toHaveText("Session load = minutes × session RPE (0–10).");
  await expect(sheet.getByTestId("explain-formula")).toContainText("session_rpe");
  await expect(sheet.getByTestId("explain-versions")).toHaveText(versionsLine);
  await expect(sheet.getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science#session-load");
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

  // Trends: the weekly total is 315 AU (no "Estimated" since Phase 7b); Detailed shows the day (315) and the averages;
  // the explanation lists the session. The old /week link redirects here with its ?start=.
  const detail = await page.request.get(`/api/v1/sessions/${sessionId}`);
  expect(detail.ok()).toBe(true);
  const sessionDate = ((await detail.json()) as { session_date: string }).session_date;
  const weekStart = mondayOf(sessionDate);
  await page.goto(`/week?start=${weekStart}`);
  await expect(page).toHaveURL(`/trends?start=${weekStart}`);
  await expect(page.getByRole("heading", { level: 1, name: "Trends" })).toBeVisible();
  await expect(page.getByText("Weekly total", { exact: true })).toBeVisible();
  const weeklyTotal = page.getByTestId("load-stat").first();
  await expect(weeklyTotal.getByTestId("load-stat-value")).toHaveText("315 AU");
  // The weekly total shows the least certain source among its sessions and, this being the
  // current week, reads "so far" with no percentage against a full week. It shows no confidence
  // badge: the week's confidence describes the body-region estimates (2026-12-02, audit A6, B2).
  await expect(weeklyTotal).not.toContainText(/confidence/i);
  await expect(weeklyTotal).toContainText("so far");
  await expect(page.getByTestId("overall-change")).toHaveCount(0);
  // "so far" says it: no sentence about the week being in progress (2026-12-03).
  await expect(page.getByTestId("overall-in-progress")).toHaveCount(0);
  await expect(weeklyTotal.getByText("Reported by you")).toBeVisible();
  await expect(page.getByTestId("overall-basis")).toContainText(/^1 session( ·|$)/);
  await checkLoadScreen(page);
  expect(await seriousViolations(page)).toEqual([]);

  // The heatmap (engine 0.2.3 `by_day`): 16 region rows, Mon-Sun, every cell named with its AU value;
  // the region estimates are still 0 before the drill is matched, so every cell reads 0.
  const heatmap = page.getByRole("region", { name: "Muscle groups, estimated", exact: true });
  const weekGrid = heatmap.getByRole("table", { name: "Estimated muscle-group involvement by day this week, as a level against your highest group day" });
  await expect(weekGrid.getByRole("rowheader")).toHaveCount(21);
  await expect(weekGrid.getByRole("cell")).toHaveCount(21 * 7);
  await expect(weekGrid.getByRole("cell", { name: /^Quadriceps, \w+day, none$/ })).toHaveCount(7);
  await expect(heatmap.getByTestId("heatmap-unit")).toHaveCount(0);
  // 4 weeks: the four weeks ending with the shown one, each column named "week of <Monday>".
  await page.getByRole("tablist", { name: "Period" }).getByRole("tab", { name: "4 weeks" }).click();
  const fourWeeks = heatmap.getByRole("table", { name: "Estimated muscle-group involvement over the four weeks ending with this one, as a level against your highest group week" });
  await expect(fourWeeks.getByRole("columnheader")).toHaveCount(5);
  await expect(fourWeeks.getByRole("cell", { name: /^Quadriceps, week of \w{3} \d+ \w+, none$/ })).toHaveCount(4);
  await expect(heatmap.getByText(/couldn't be fetched/)).toHaveCount(0);
  await checkLoadScreen(page);
  expect(await seriousViolations(page)).toEqual([]);
  await page.getByRole("tablist", { name: "Period" }).getByRole("tab", { name: "Week", exact: true }).click();

  await page.getByRole("tab", { name: "Detailed" }).click();
  await expect(page.getByTestId("day-value").filter({ hasText: /^315\s*AU$/ })).toHaveCount(1);
  await expect(page.getByText("Rolling daily average (7 days)", { exact: true })).toBeVisible();
  await expect(page.getByText("Rolling daily average (28 days)", { exact: true })).toBeVisible();
  const sessionsList = page.getByRole("list", { name: "Sessions this week" });
  await expect(sessionsList.getByRole("link")).toHaveCount(1);
  await expect(sessionsList).toContainText("315 AU");
  await checkLoadScreen(page);
  expect(await seriousViolations(page)).toEqual([]);

  await page.getByRole("button", { name: EXPLAIN }).first().click();
  const weekSheet = page.getByRole("dialog", { name: EXPLAIN });
  await expect(weekSheet.getByText("Weekly total", { exact: true })).toBeVisible();
  const sheetSessions = weekSheet.getByRole("list", { name: "Sessions this week" });
  await expect(sheetSessions.getByRole("link")).toHaveCount(1);
  await expect(sheetSessions.getByRole("link")).toHaveAttribute("href", `/sessions/${sessionId}`);
  await expect(sheetSessions).toContainText("315 AU");
  await expect(sheetSessions).toContainText("Reported by you");
  await expect(sheetSessions).toContainText("1 not matched");
  // 2026-12-03: one rule line and facts; the method in full is one link away.
  await expect(weekSheet.getByTestId("explain-rule")).toHaveText("Weekly total = every session load in the week, added up.");
  await expect(weekSheet.getByTestId("explain-facts")).toContainText("1 activity not matched");
  await expect(weekSheet.getByText(/The confidence shown is for/)).toHaveCount(0);
  await expect(weekSheet.getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science#session-load");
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
  // Nothing left to act on: the "Not included yet" section is gone (2026-12-03).
  await expect(unmapped).toHaveCount(0);
  // 2026-12-02: the region's share of the athlete's reference (a number on the drawn figure,
  // words in the list), and its level in the accessible name; never an AU figure.
  await expect(page.getByTestId("region-label-quadriceps")).toHaveText(/^([1-9]\d*|about \d+%)$/);
  const quads = page.getByRole("button", { name: /^Quadriceps: (low|moderate|high|very high), about \d+%$/ });
  await expect(quads).not.toHaveAttribute("aria-label", /estimated/i);
  // Body's Simple view names the top regions once, in "Carrying the most"; the stat cards that
  // repeated it are gone (2026-12-02, docs/research/app-data-audit.md noise 2).
  await page.getByRole("tab", { name: "Simple" }).click();
  await expect(page.locator("[data-carrying='quadriceps']:visible").first()).toBeVisible();
  await expect(page.locator("[data-stat-card]")).toHaveCount(0);
  await expect(page.getByText(/Engine version/)).toHaveCount(0);
  await checkLoadScreen(page);
  expect(await seriousViolations(page)).toEqual([]);

  // Tap the region: the detail (/body?region=quadriceps) has the level pill, the share and
  // "What built it" with the contributor. On Body it carries no percentage and no bar: the body
  // shows the muscular estimate, and the API's contributor shares are of the all-types total.
  await quads.click();
  await expect(page).toHaveURL(`/body?start=${weekStart}&region=quadriceps`);
  const breakdown = page.getByRole("region", { name: "Quadriceps" });
  await expect(breakdown.getByRole("heading", { level: 1, name: "Quadriceps" })).toBeVisible();
  await expect(breakdown.getByText("relative to your other regions this week")).toHaveCount(0);
  await expect(breakdown.getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science#body-regions");
  await expect(breakdown.getByText("Region this week", { exact: true })).toBeVisible();
  await expect(breakdown.getByText("Groundstroke rallying")).toBeVisible();
  await expect(breakdown.getByTestId("load-stat-value")).toHaveText(/^(About \d+%|Under 5%)$/);
  await expect(breakdown.getByRole("list", { name: "Contributing activities" })).not.toContainText("%");
  await expect(breakdown.getByTestId("contributor-bar")).toHaveCount(0);
  // No "Last 28 days" region chart and no "Type of load" (medical-biomechanics review 4.2, 2026-12-04).
  await expect(breakdown.getByRole("region", { name: "Last 28 days" })).toHaveCount(0);
  await expect(breakdown.getByRole("heading", { name: "Type of load" })).toHaveCount(0);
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

  // Today shows the same week with "Carrying the most" and the composer below.
  await page.goto("/today");
  await expect(page.getByRole("heading", { level: 1, name: "Your body this week" })).toBeVisible();
  await expect(page.getByText("Weekly total", { exact: true })).toBeVisible();
  await expect(page.locator("[data-carrying='quadriceps']:visible").first()).toBeVisible();
  await expect(page.locator("[data-stat-card]")).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 2, name: "What did you do today?" })).toBeVisible();
  await checkLoadScreen(page);
  expect(await seriousViolations(page)).toEqual([]);

  // The detail now lists the session's own region estimates and the activity-level correction.
  await page.goto(`/sessions/${sessionId}`);
  const regions = page.getByRole("list", { name: "Muscle groups this session" });
  await expect(regions.getByRole("listitem").first()).toContainText(/about \d+%/);
  await expect(page.getByRole("list", { name: "Corrections" })).toContainText("Activity 1 Matched activity empty -> tennis_groundstroke_rally");
  await checkLoadScreen(page);
});
