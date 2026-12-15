import { expect, test } from "@playwright/test";
import {
  RUNNER_TIMEZONE,
  checkLoadScreen,
  createSessionViaApi,
  expectInfoControlWorksByKeyboard,
  expectNoSeriousAxeViolations,
  expectQuietLoadNumbers,
  localIsoDate,
  signUpViaApi,
} from "./helpers";

/**
 * Phase 7b AC7b.13 ("quieter estimates", ROADMAP 7b item 8): on every load screen (Today,
 * Trends Simple and Detailed, Body, a region detail, the session detail) no load number says
 * "Estimated"; every load number has an info control, named "About <name>: how it is worked
 * out, confidence and source", that opens from the keyboard with the method, the confidence and
 * the source, closes on Escape and returns focus. The AI-written narrative is prose, not a load
 * number, and is left out of the word check. Axe (serious/critical = 0) on each screen.
 */
test("no load number says Estimated; each has a keyboard-accessible info control with method, confidence and source", async ({ page }) => {
  await signUpViaApi(page, { display_name: "Ana", timezone: RUNNER_TIMEZONE });
  const sessionId = await createSessionViaApi(page, { session_date: localIsoDate(0), duration_min: 45, session_rpe: 6 });

  await page.goto("/today");
  await expect(page.getByText("Weekly total", { exact: true })).toBeVisible();
  await expect(page.getByTestId("load-stat-value").first()).toHaveText("270 AU");
  expect(await expectQuietLoadNumbers(page)).toBeGreaterThan(0);
  await expect(page.getByRole("button", { name: "About Weekly total: how it is worked out, what it rests on and source" })).toBeVisible();
  await expectInfoControlWorksByKeyboard(page);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  await page.goto("/trends");
  await expect(page.getByText("Weekly total", { exact: true })).toBeVisible();
  expect(await expectQuietLoadNumbers(page)).toBeGreaterThan(0);
  await expectInfoControlWorksByKeyboard(page);
  await page.getByRole("tab", { name: "Detailed" }).click();
  await expect(page.getByText("Rolling daily average (7 days)", { exact: true })).toBeVisible();
  // The narrative ("Your week in words") is AI-written prose with its own label; it is not a load number.
  // At least the weekly total and the two rolling averages (monotony and strain, two more load
  // numbers, left the screen on 2026-12-02). Every number found must still have its info control.
  expect(await expectQuietLoadNumbers(page, ["[data-testid=narrative-paragraphs]", "[data-testid=narrative-fallback]"])).toBeGreaterThanOrEqual(3);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  await page.goto("/body");
  await expect(page.getByRole("heading", { name: "Muscle groups, estimated", exact: true })).toBeVisible();
  expect(await expectQuietLoadNumbers(page)).toBeGreaterThan(0);
  await expectInfoControlWorksByKeyboard(page);
  await expectNoSeriousAxeViolations(page);
  await page.goto("/body?region=forearm_wrist");
  await expect(page.getByText("Region this week", { exact: true })).toBeVisible();
  expect(await expectQuietLoadNumbers(page)).toBeGreaterThan(0);
  await expectInfoControlWorksByKeyboard(page);
  await checkLoadScreen(page);

  await page.goto(`/sessions/${sessionId}`);
  await expect(page.getByText("Session load", { exact: true })).toBeVisible();
  await expect(page.getByTestId("load-stat-value").first()).toHaveText("270 AU");
  expect(await expectQuietLoadNumbers(page)).toBeGreaterThan(0);
  // A pointer user opens it too, and sees the session's own confidence and source.
  const info = page.getByRole("button", { name: "About Session load: how it is worked out, what it rests on and source" });
  await info.click();
  const panel = page.locator(`[id="${(await info.getAttribute("aria-controls")) ?? ""}"]`);
  await expect(panel).toContainText("Effort (RPE 0–10) × minutes: 60 minutes at RPE 6 is 360 AU.");
  await expect(panel.getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science#session-load");
  await expect(panel).toContainText("From the duration and effort rating logged");
  await expect(panel).not.toContainText(/(low|medium|high) confidence/i);
  await expect(panel).toContainText("Reported by you");
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);
});
