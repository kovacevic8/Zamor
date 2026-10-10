import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";
import { BANNED_WORDING, withoutSafeFallback } from "../src/test/wording";

/** Unique per run so tests never collide on the "email already exists" rule. */
export function uniqueEmail(prefix = "e2e"): string {
  return `${prefix}.${String(Date.now())}.${Math.random().toString(36).slice(2, 8)}@example.com`;
}

export const E2E_PASSWORD = "correct horse battery";

/**
 * Creates an account through the API using the page's request context, so the auth cookie
 * from the response lands in the browser context and the next `page.goto` is signed in.
 */
export async function signUpViaApi(
  page: Page,
  overrides: Partial<{ email: string; display_name: string; date_of_birth: string; timezone: string }> = {},
): Promise<{ email: string; password: string; display_name: string }> {
  const email = overrides.email ?? uniqueEmail();
  const display_name = overrides.display_name ?? "Ana";
  const response = await page.request.post("/api/v1/auth/signup", {
    data: {
      email,
      password: E2E_PASSWORD,
      display_name,
      date_of_birth: overrides.date_of_birth ?? "1995-05-05",
      primary_sport: "tennis",
      handedness: "right",
      timezone: overrides.timezone ?? "UTC",
      units: "metric",
    },
  });
  expect(response.status(), await response.text()).toBe(201);
  return { email, password: E2E_PASSWORD, display_name };
}

/** True when nothing pushes the page wider than the 375px viewport. */
export async function expectFitsViewport(page: Page): Promise<void> {
  const widths = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    client: document.documentElement.clientWidth,
  }));
  expect(widths.scroll, "page must not overflow horizontally").toBeLessThanOrEqual(375);
  expect(widths.scroll).toBeLessThanOrEqual(widths.client);
}

/** Monday (`YYYY-MM-DD`) of the week containing an ISO date, as the Trends/Body screens compute it. */
export function mondayOf(isoDate: string): string {
  const [y, m, d] = isoDate.split("-").map(Number) as [number, number, number];
  const date = new Date(y, m - 1, d);
  const day = date.getDay();
  date.setDate(date.getDate() + (day === 0 ? -6 : 1 - day));
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(date.getFullYear())}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/**
 * AC1.11 and docs/SAFETY_AND_LANGUAGE.md: no load numbers or wording, no risk/injury language
 * anywhere in the load-free screens (History, auth). "AU" is matched as a whole word so
 * ordinary words are not hit. From the Zamor design on (docs/DESIGN.md), Today shows the week's
 * estimates and the Decode screen's primary button says "Add to my body load", so those screens
 * and the session detail are checked with `checkLoadScreen` instead.
 */
export async function expectSafeCopy(page: Page): Promise<void> {
  const text = await page.locator("body").innerText();
  expect(text).not.toMatch(/\bAU\b/i);
  expect(text).not.toMatch(/load/i);
  expect(text).not.toMatch(/risk/i);
  expect(text).not.toMatch(/injur/i);
  expect(text).not.toMatch(BANNED_WORDING);
}

/** The three checks every screen must pass. */
export async function checkScreen(page: Page): Promise<void> {
  await expectFitsViewport(page);
  await expectSafeCopy(page);
}

/**
 * Load screens (Today, Decode session, Trends, Body, session detail) show estimates ("AU",
 * "load") by design, so they get the wording rules of docs/SAFETY_AND_LANGUAGE.md instead of
 * the no-load rule: the same `BANNED_WORDING` as the unit copy scan (`src/test/wording.ts`:
 * risk, injury, danger, diagnosis, alarm framing, weight-loss and calorie wording). The one exemption is
 * the backend's exact SAFE_FALLBACK string (its safety-approved "pain or injury questions"
 * pointer to a professional; docs/PROGRESS.md Decisions 2026-10-10): it is removed verbatim
 * before matching, and any other occurrence of the words still fails.
 */
export async function expectNoAlarmWording(page: Page): Promise<void> {
  const text = withoutSafeFallback(await page.locator("body").innerText());
  expect(text).not.toMatch(BANNED_WORDING);
}

/** The athlete's timezone for signups whose dates must match the browser's "today" (the runner's own zone). */
export const RUNNER_TIMEZONE = Intl.DateTimeFormat().resolvedOptions().timeZone;

/** Serious or critical axe violations on the current page (the accessibility bar in a real browser). */
export async function expectNoSeriousAxeViolations(page: Page): Promise<void> {
  const results = await new AxeBuilder({ page }).analyze();
  const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}

/** The checks every Phase 2 (load) screen must pass. */
export async function checkLoadScreen(page: Page): Promise<void> {
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
}
