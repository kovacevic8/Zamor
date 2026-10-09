import { expect, type Page } from "@playwright/test";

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
  overrides: Partial<{ email: string; display_name: string; date_of_birth: string }> = {},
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
      timezone: "UTC",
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

/**
 * AC1.11 and docs/SAFETY_AND_LANGUAGE.md: no load numbers or wording, no risk/injury language
 * anywhere in the Phase 1 UI. "AU" is matched as a whole word so ordinary words are not hit.
 */
export async function expectSafeCopy(page: Page): Promise<void> {
  const text = await page.locator("body").innerText();
  expect(text).not.toMatch(/\bAU\b/i);
  expect(text).not.toMatch(/load/i);
  expect(text).not.toMatch(/risk/i);
  expect(text).not.toMatch(/injur/i);
}

/** The three checks every screen must pass. */
export async function checkScreen(page: Page): Promise<void> {
  await expectFitsViewport(page);
  await expectSafeCopy(page);
}

/**
 * Phase 2 screens show estimates ("AU", "load") by design, so they get the wording rules of
 * docs/SAFETY_AND_LANGUAGE.md instead of the Phase 1 no-load rule: never risk, injury,
 * danger, diagnosis or alarm framing.
 */
export async function expectNoAlarmWording(page: Page): Promise<void> {
  const text = await page.locator("body").innerText();
  expect(text).not.toMatch(/risk|injur|danger|diagnos|red[\s-]?zone/i);
}

/** The checks every Phase 2 (load) screen must pass. */
export async function checkLoadScreen(page: Page): Promise<void> {
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
}
