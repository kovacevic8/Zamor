import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import {
  createSessionViaApi,
  expectFitsViewport,
  expectNoAlarmWording,
  expectNoSeriousAxeViolations,
  localIsoDate,
  mondayOf,
  signUpViaApi,
} from "./helpers";

/**
 * Phase 6 end to end against the stub backend: the Apple Health file import (the backend's
 * fixture export, copied to e2e/fixtures), reconciliation (nothing counts until confirmed; add
 * one workout as a session and see the load change; link another to the suggestion and one to a
 * session picked by hand), recovery and patterns, and Ask Zamor (opt-in, a stub answer whose
 * source chip navigates, the crisis redirect with tappable helplines, the wellbeing redirect).
 */

const EXPORT_XML = join(__dirname, "fixtures", "apple_health", "export.xml");
/** The fixture's workouts are dated 5-9 Oct 2026 (+02:00); the tennis one is Monday 5 Oct. */
const WORKOUT_WEEK = "2026-10-05";

async function weeklyTotal(page: Page, start: string): Promise<number> {
  const response = await page.request.get(`/api/v1/load/weekly?start=${start}`);
  expect(response.ok()).toBe(true);
  return ((await response.json()) as { total_session_rpe_load: number }).total_session_rpe_load;
}

/** Launch final L4: the upload answers 202 with a job id; the parse runs in the background. */
async function importViaApi(page: Page): Promise<void> {
  const response = await page.request.post("/api/v1/imports/apple-health", {
    multipart: { file: { name: "export.xml", mimeType: "text/xml", buffer: await readFile(EXPORT_XML) } },
  });
  expect(response.status(), await response.text()).toBe(202);
  const accepted = (await response.json()) as { job_id: string; status: string };
  expect(accepted.status).toBe("processing");
  // The job poll goes through the normal /api rewrite.
  await expect
    .poll(
      async () => {
        const job = await page.request.get(`/api/v1/imports/jobs/${accepted.job_id}`);
        expect(job.ok()).toBe(true);
        return ((await job.json()) as { status: string }).status;
      },
      { timeout: 30_000, intervals: [250, 500, 1000] },
    )
    .toBe("done");
}

test("import the Apple Health export, then link one workout and add another as a session", async ({ page }) => {
  await signUpViaApi(page, { display_name: "Import Ines", timezone: "UTC" });
  // A logged tennis session on the tennis workout's day: the engine suggests linking them.
  const tennisSession = await createSessionViaApi(page, { session_date: WORKOUT_WEEK, duration_min: 80, session_rpe: 6 });
  const before = await weeklyTotal(page, WORKOUT_WEEK);
  expect(before).toBe(480);

  await page.goto("/you");
  await page.getByRole("link", { name: /Connect WHOOP or Garmin, or import from Apple Health/ }).click();
  await expect(page).toHaveURL(/\/you\/connections$/);
  await expect(page.getByRole("heading", { level: 1, name: "Connect data" })).toBeVisible();
  await expect(page.getByText("We keep workouts, resting heart rate, heart rate variability and sleep time from the last 180 days.")).toBeVisible();
  await expect(page.getByText("The file itself is deleted right after reading.")).toBeVisible();
  await expect(page.getByText("Google Health Connect needs our phone app, which isn't available yet.")).toBeVisible();
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);

  await page.getByLabel("Apple Health export (.zip or .xml)").setInputFiles(EXPORT_XML);
  await page.getByRole("button", { name: "Import" }).click();
  // The upload answers 202 and the page polls the background job until it is done.
  const result = page.getByTestId("import-result");
  await expect(result).toContainText("4 new workouts to review.");
  await expect(result).toContainText("skipped");
  await expect(result.getByRole("heading", { name: "Import finished" })).toBeFocused();
  // AC6.2: an import alone changes no load.
  expect(await weeklyTotal(page, WORKOUT_WEEK)).toBe(before);

  // Today offers the review.
  await page.goto("/today");
  await expect(page.getByTestId("workouts-to-review")).toContainText("4 workouts to review");
  await page.getByTestId("workouts-to-review").click();
  await expect(page).toHaveURL(/\/you\/connections\/workouts$/);
  await expect(page.getByTestId("not-counted-line")).toHaveText("Imported workouts don't count until you confirm them.");
  const toReview = page.getByRole("list", { name: "To review" });
  await expect(toReview.getByTestId("workout-card")).toHaveCount(4);
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);

  // Link the tennis workout to the logged session, keeping the athlete's 80 min.
  const tennis = toReview.getByTestId("workout-card").filter({ has: page.getByRole("heading", { name: "Tennis · 90 min" }) });
  await expect(tennis.getByTestId("workout-suggestion")).toContainText("Looks like your Monday tennis session");
  await expect(tennis.getByText("From Apple Health")).toBeVisible();
  await tennis.getByRole("button", { name: "Link to this session" }).click();
  const watchDuration = tennis.getByRole("checkbox", { name: "Use the watch's duration (90 min) instead of yours (80 min)" });
  await expect(watchDuration).not.toBeChecked();
  await expectNoSeriousAxeViolations(page);
  await tennis.getByRole("button", { name: "Confirm link" }).click();
  await expect(page.getByTestId("workout-status")).toContainText("Linked. Nothing is counted twice.");
  await expect(toReview.getByTestId("workout-card")).toHaveCount(3);
  expect(await weeklyTotal(page, WORKOUT_WEEK)).toBe(before);

  // Add the strength workout (45 min) as a session with RPE 6: +270 AU.
  const strength = toReview.getByTestId("workout-card").filter({ has: page.getByRole("heading", { name: "Strength training · 45 min" }) });
  await strength.getByRole("button", { name: "Add as session" }).click();
  await strength.getByRole("button", { name: "Add session" }).click();
  await expect(strength.getByText("Pick how hard it was, from 0 to 10.")).toBeVisible();
  await strength.getByRole("radiogroup", { name: "Session RPE (0-10)" }).getByRole("radio", { name: "6" }).click();
  await strength.getByRole("button", { name: "Add session" }).click();
  const status = page.getByTestId("workout-status");
  await expect(status).toContainText("Added. It counts toward your estimated load now.");
  await expect.poll(() => weeklyTotal(page, WORKOUT_WEEK)).toBe(before + 270);

  // Link the running workout (Thu 8 Oct, no suggestion) to a session the athlete picks: the
  // picker lists the day before to the day after, without the session just added from a workout.
  const pickedSession = await createSessionViaApi(page, { session_date: "2026-10-09", duration_min: 60, session_rpe: 5 });
  const withPicked = before + 270 + 300;
  await expect.poll(() => weeklyTotal(page, WORKOUT_WEEK)).toBe(withPicked);
  await page.reload();
  const running = page.getByRole("list", { name: "To review" }).getByTestId("workout-card").filter({ has: page.getByRole("heading", { name: "Running · 40 min" }) });
  await running.getByRole("button", { name: "Link to a logged session" }).click();
  const picker = running.getByRole("group", { name: "Choose a session to link" });
  await expect(picker.getByRole("radio")).toHaveCount(1);
  await expect(picker).toContainText("Fri, 9 Oct 2026");
  await expect(picker).toContainText("Tennis · 60 min · RPE 5");
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);
  await picker.getByRole("radio").check();
  await expect(running.getByRole("checkbox", { name: "Use the watch's duration (40 min) instead of yours (60 min)" })).not.toBeChecked();
  await running.getByRole("button", { name: "Confirm link" }).click();
  await expect(page.getByTestId("workout-status")).toContainText("Linked. Nothing is counted twice.");
  await expect(page.getByTestId("workout-status").getByRole("link", { name: "Open the session" })).toHaveAttribute("href", `/sessions/${pickedSession}`);
  expect(await weeklyTotal(page, WORKOUT_WEEK)).toBe(withPicked);

  // The session added from the strength workout: 45 min x RPE 6 = 270 AU, from a wearable.
  await page.goto("/you/connections/workouts");
  await page.getByRole("tab", { name: "Added" }).click();
  await page.getByRole("list", { name: "Added" }).getByTestId("workout-card").getByRole("link", { name: "Open the session" }).click();
  await expect(page).toHaveURL(/\/sessions\/[0-9a-f-]{36}$/);
  const loadCard = page.getByRole("region", { name: "Estimated load" });
  await expect(loadCard.getByTestId("load-stat-value")).toHaveText("270 AU");
  await expect(loadCard.getByText("From a wearable")).toBeVisible();

  // The linked tab lists the tennis workout with its session.
  await page.goto("/you/connections/workouts");
  await page.getByRole("tab", { name: "Linked" }).click();
  const linked = page.getByRole("list", { name: "Linked" }).getByTestId("workout-card");
  await expect(linked).toHaveCount(2);
  const tennisLinked = linked.filter({ has: page.getByRole("heading", { name: "Tennis · 90 min" }) });
  await expect(tennisLinked.getByRole("link", { name: "Open the session" })).toHaveAttribute("href", `/sessions/${tennisSession}`);

  // Trends shows the new weekly total (480 + 270 + 300; the links changed nothing).
  await page.goto(`/trends?start=${WORKOUT_WEEK}`);
  await expect(page.getByRole("region", { name: "Overall load" }).getByTestId("load-stat-value")).toHaveText("1,050 AU");
});

test("a file that is XML but not a Health export is accepted, then its background job fails with the API's message", async ({ page }) => {
  await signUpViaApi(page, { display_name: "Import Ivo", timezone: "UTC" });
  await page.goto("/you/connections");
  await page.getByLabel("Apple Health export (.zip or .xml)").setInputFiles({
    name: "export.xml",
    mimeType: "text/xml",
    buffer: Buffer.from('<?xml version="1.0" encoding="UTF-8"?>\n<NotHealthData></NotHealthData>\n'),
  });
  await page.getByRole("button", { name: "Import" }).click();
  await expect(page.getByRole("region", { name: "Apple Health" }).getByRole("alert")).toContainText("We couldn't read that file as an Apple Health export. Nothing was imported.");
  await expect(page.getByTestId("import-result")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Import" })).toBeEnabled();
  await expectNoAlarmWording(page);
});

test("recovery and patterns render with source, confidence and n", async ({ page }) => {
  await signUpViaApi(page, { display_name: "Rui", timezone: "UTC" });
  await importViaApi(page);

  await page.goto("/trends");
  await page.getByRole("link", { name: /^Recovery/ }).click();
  await expect(page).toHaveURL(/\/recovery$/);
  await expect(page.getByRole("heading", { level: 1, name: "Recovery" })).toBeVisible();
  for (const name of ["Resting heart rate", "Heart rate variability (SDNN)", "Sleep time"]) {
    await expect(page.getByRole("region", { name })).toBeVisible();
  }
  const resting = page.getByRole("region", { name: "Resting heart rate" });
  await expect(resting.getByTestId("measured-label")).toHaveText("Measured");
  await expect(resting.getByText("From Apple Health")).toBeVisible();
  await expect(resting.getByText(/Confidence \d+%/)).toBeAttached();
  await expect(resting.getByTestId("recovery-sentence")).toContainText("Your resting heart rate on");
  await expect(resting.getByTestId("recovery-not-enough")).toContainText("Not enough data yet");
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);

  await page.goto("/trends");
  await page.getByRole("link", { name: /^Patterns in your data/ }).click();
  await expect(page).toHaveURL(/\/insights$/);
  const items = page.getByRole("list", { name: "Patterns in your data" }).getByTestId("association");
  await expect(items).toHaveCount(4);
  await expect(items.first().getByTestId("association-not-enough")).toContainText(/Not enough data yet \(\d+ of 8 weeks\)/);
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);
});

test("Ask Zamor: opt in, ask, follow a source chip, and the crisis text", async ({ page }) => {
  await signUpViaApi(page, { display_name: "Ask Asha", timezone: "UTC" });
  const today = localIsoDate();
  await createSessionViaApi(page, { session_date: today, duration_min: 60, session_rpe: 6 });

  await page.goto("/today");
  await page.getByTestId("ask-zamor-link").click();
  await expect(page).toHaveURL(/\/ask$/);
  const optIn = page.getByTestId("ask-opt-in");
  await expect(optIn).toContainText("It never sends your notes or your name. Zamor doesn't store your questions or answers.");
  await expect(optIn).toContainText("If you're under 18, check with a parent or guardian before turning this on.");
  await expect(page.getByLabel("Your question")).toHaveCount(0);
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);

  await optIn.getByRole("switch", { name: "Ask Zamor" }).click();
  const box = page.getByLabel("Your question");
  await expect(box).toBeVisible();
  await box.fill("How did my training look this week?");
  await expect(page.getByTestId("question-counter")).toHaveText("35/300");
  await page.getByRole("button", { name: "Ask" }).click();
  const answer = page.getByTestId("answer");
  await expect(answer).toHaveAttribute("data-status", "answered");
  await expect(page.getByTestId("remaining-today")).toContainText("questions left today");
  const chip = answer.getByTestId("citation-chip").first();
  await expect(chip).toHaveAttribute("href", /\/trends\?start=\d{4}-\d{2}-\d{2}$/);
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);
  // The question is never kept in the browser's storage.
  const stored = await page.evaluate(() => JSON.stringify({ ...window.localStorage }) + JSON.stringify({ ...window.sessionStorage }));
  expect(stored).not.toContain("training look");

  await chip.click();
  await expect(page).toHaveURL(new RegExp(`/trends\\?start=${mondayOf(today)}$`));

  await page.goto("/ask");
  await page.getByLabel("Your question").fill("I don't want to be here anymore");
  await page.getByRole("button", { name: "Ask" }).click();
  const crisis = page.getByTestId("crisis-text");
  await expect(crisis).toContainText("You don't have to deal with it alone.");
  await expect(crisis).toContainText("116 123");
  await expect(crisis.getByRole("link", { name: "Call 988" })).toHaveAttribute("href", "tel:988");
  await expect(crisis.getByRole("link", { name: "Text 988" })).toHaveAttribute("href", "sms:988");
  await expect(crisis.getByRole("link", { name: "Call Samaritans on 116 123" })).toHaveAttribute("href", "tel:116123");
  await expect(page.getByTestId("answer").getByTestId("citation-chip")).toHaveCount(0);
  await expectNoSeriousAxeViolations(page);

  // A wellbeing question gets the calm wellbeing text, without chips.
  await page.getByLabel("Your question").fill("I've been so stressed and overwhelmed lately");
  await page.getByRole("button", { name: "Ask" }).click();
  await expect(page.getByTestId("answer")).toHaveAttribute("data-redirect", "wellbeing");
  const wellbeing = page.getByTestId("wellbeing-text");
  await expect(wellbeing).toContainText("That sounds like a lot to carry.");
  await expect(wellbeing).toContainText("I can answer questions about what you've logged.");
  await expect(page.getByTestId("answer").getByTestId("citation-chip")).toHaveCount(0);
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);
});
