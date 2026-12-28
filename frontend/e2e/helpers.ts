import AxeBuilder from "@axe-core/playwright";
import { expect, type APIRequestContext, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { BANNED_WORDING, withoutSafeFallback } from "../src/test/wording";

/** Unique per run so tests never collide on the "email already exists" rule. */
export function uniqueEmail(prefix = "e2e"): string {
  return `${prefix}.${String(Date.now())}.${Math.random().toString(36).slice(2, 8)}@example.com`;
}

export const E2E_PASSWORD = "correct horse battery";

/** `GET /legal`: the versions every signup must accept (launch final L1). */
export type LegalVersions = { terms_version: string; privacy_version: string; is_template: boolean; signups_open: boolean };

/** The current legal versions, read from the backend (cached per worker; the files never change mid-run). */
let legalVersions: LegalVersions | null = null;
export async function currentLegalVersions(request: APIRequestContext): Promise<LegalVersions> {
  if (legalVersions) return legalVersions;
  const response = await request.get("/api/v1/legal");
  expect(response.status(), await response.text()).toBe(200);
  legalVersions = (await response.json()) as LegalVersions;
  return legalVersions;
}

/**
 * Creates an account through the API using the page's request context, so the auth cookie
 * from the response lands in the browser context and the next `page.goto` is signed in. Sends
 * the current legal versions like the signup form does. New accounts start unverified;
 * `verified: true` confirms the email through a real verification token (`issueAuthToken`), for
 * specs that share, link a guardian or connect apps (`403 email_not_verified` otherwise).
 */
export async function signUpViaApi(
  page: Page,
  overrides: Partial<{
    email: string;
    display_name: string;
    date_of_birth: string;
    timezone: string;
    handedness: "right" | "left" | null;
    verified: boolean;
    /** Phase 7: the main sport (default tennis, which every older spec assumes) and other sports. */
    primary_sport: string;
    secondary_sports: string[];
    /** Phase 7b: how the account will use Zamor (default: the API's default, athlete). */
    primary_use: "athlete" | "staff" | "guardian";
  }> = {},
): Promise<{ email: string; password: string; display_name: string }> {
  const email = overrides.email ?? uniqueEmail();
  const display_name = overrides.display_name ?? "Ana";
  const legal = await currentLegalVersions(page.request);
  const response = await page.request.post("/api/v1/auth/signup", {
    data: {
      email,
      password: E2E_PASSWORD,
      display_name,
      date_of_birth: overrides.date_of_birth ?? "1995-05-05",
      primary_sport: overrides.primary_sport ?? "tennis",
      secondary_sports: overrides.secondary_sports ?? [],
      handedness: overrides.handedness === undefined ? "right" : overrides.handedness,
      timezone: overrides.timezone ?? "UTC",
      units: "metric",
      ...(overrides.primary_use ? { primary_use: overrides.primary_use } : {}),
      accepted_terms_version: legal.terms_version,
      accepted_privacy_version: legal.privacy_version,
    },
  });
  expect(response.status(), await response.text()).toBe(201);
  if (overrides.verified) await verifyEmailViaApi(page, email);
  return { email, password: E2E_PASSWORD, display_name };
}

/**
 * Ticks "I agree to the Terms and the Privacy notice" and submits the signup form, for specs
 * that sign up through the UI (the form then sends the current `GET /legal` versions). Phase 7:
 * the main sport is required with no default; a spec that did not choose one gets tennis, which
 * is what every pre-Phase 7 spec assumes.
 */
export async function agreeAndCreateAccount(page: Page): Promise<void> {
  const sport = page.getByLabel("Main sport", { exact: true });
  if ((await sport.inputValue()) === "") await sport.selectOption("tennis");
  await page.getByRole("checkbox", { name: /I agree to the Terms/ }).check();
  await page.getByRole("button", { name: "Create account" }).click();
}

export type AuthTokenPurpose = "verify_email" | "reset_password" | "change_email";

const BACKEND_DIR = path.resolve(__dirname, "../../backend");
const API_PORT = process.env.E2E_API_PORT ?? "8000";
/** The e2e backend's SQLite file (playwright.config.ts `E2E_DB`). */
const E2E_DB = path.join(BACKEND_DIR, API_PORT === "8000" ? "e2e.db" : `e2e-${API_PORT}.db`);

/**
 * The "inbox" of the e2e run: the backend sends account emails to its console backend, which
 * never logs a link, so this issues a token for `email` with the backend's own `issue_token`
 * straight into the e2e SQLite database (`e2e/scripts/issue_auth_token.py`) and returns it, as
 * if the spec had opened the email. Only for the local e2e stack (not `E2E_BASE_URL`).
 */
export function issueAuthToken(email: string, purpose: AuthTokenPurpose, newEmail?: string): string {
  if (process.env.E2E_BASE_URL) throw new Error("issueAuthToken needs the local e2e backend (no E2E_BASE_URL)");
  const venvPython = path.join(BACKEND_DIR, ".venv", "bin", "python");
  const script = path.resolve(__dirname, "scripts", "issue_auth_token.py");
  const args = [script, E2E_DB, email, purpose, ...(newEmail ? [newEmail] : [])];
  const [command, commandArgs] = existsSync(venvPython)
    ? [venvPython, args]
    : ["uv", ["run", "--project", BACKEND_DIR, "python", ...args]];
  const output = execFileSync(command, commandArgs, {
    cwd: BACKEND_DIR,
    env: { ...process.env, PYTHONPATH: BACKEND_DIR },
    encoding: "utf8",
  });
  return output.trim();
}

/** Confirms the account's email with a fresh verification token (`POST /auth/verify-email`). */
export async function verifyEmailViaApi(page: Page, email: string): Promise<void> {
  const token = issueAuthToken(email, "verify_email");
  const response = await page.request.post("/api/v1/auth/verify-email", { data: { token } });
  expect(response.status(), await response.text()).toBe(204);
}

/**
 * The grantee answers every invitation waiting for them (launch final L3: no grant is live until
 * its grantee accepts; an accept repeats the role, categories, digest and end date it was shown). `grantee` is the page of the grantee's own signed-in browser context (a
 * verified adult, `signUpViaApi(..., { verified: true })`); listing the invitations also attaches
 * any made before they had an account. Returns the grant ids answered; expects at least one.
 */
export async function acceptInvitationsViaApi(grantee: Page, decision: "accept" | "decline" = "accept"): Promise<string[]> {
  const listed = await grantee.request.get("/api/v1/sharing/invitations");
  expect(listed.status(), await listed.text()).toBe(200);
  type Invitation = { id: string; role: string; categories: string[]; digest: boolean; ends_at: string };
  const { items } = (await listed.json()) as { items: Invitation[] };
  expect(items.length, "the grantee should have an invitation waiting").toBeGreaterThan(0);
  for (const item of items) {
    // Accept "as seen" (L6 decision b): the body repeats what the list showed.
    const data = decision === "accept" ? { role: item.role, categories: item.categories, digest: item.digest, ends_at: item.ends_at } : undefined;
    const answered = await grantee.request.post(`/api/v1/sharing/invitations/${item.id}/${decision}`, data ? { data } : {});
    expect(answered.status(), await answered.text()).toBe(200);
  }
  return items.map((item) => item.id);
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

/** The runner's local date `days` from today as `YYYY-MM-DD` (pair with a `RUNNER_TIMEZONE` signup). */
export function localIsoDate(days = 0): string {
  const date = new Date();
  date.setDate(date.getDate() + days);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(date.getFullYear())}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** A saved tennis session through `POST /sessions` (no parse run), for specs that test what reads sessions. */
export async function createSessionViaApi(
  page: Page,
  session: {
    session_date: string;
    duration_min: number;
    session_rpe: number;
    surface?: string | null;
    canonical_id?: string;
    kind?: string;
    name_raw?: string;
  },
  extras: Record<string, unknown> | null = null,
): Promise<string> {
  const name = session.name_raw ?? "rallying";
  const response = await page.request.post("/api/v1/sessions", {
    data: {
      session: {
        sport: "tennis",
        session_date: session.session_date,
        duration_min: session.duration_min,
        session_rpe: session.session_rpe,
        surface: session.surface ?? null,
        activities: [
          {
            name_raw: name,
            canonical_id: session.canonical_id ?? "tennis_groundstroke_rally",
            kind: session.kind ?? "sport_drill",
            duration_min: session.duration_min,
            confidence: 0.8,
            source: "reported",
            assumptions: [],
          },
        ],
        clarification: null,
        overall_confidence: 0.8,
        notes: null,
      },
      original_text: `${String(session.duration_min)} min ${name}`,
      extras,
    },
  });
  expect(response.status(), await response.text()).toBe(201);
  return ((await response.json()) as { id: string }).id;
}

/**
 * Phase 7b (AC7b.13): on a load screen no load number says "Estimated", and every load number
 * (`[data-load-number]`) sits in a scope (`[data-load-info-scope]`) with an info control
 * (`button[data-load-info]`) named "About <name>: how it is worked out, what it rests on and source".
 * `except` removes AI-written prose (the narrative card) from the word check: it is text, not a
 * load number. Returns the number of load numbers checked.
 */
export async function expectQuietLoadNumbers(page: Page, except: string[] = []): Promise<number> {
  const result = await page.evaluate((exceptSelectors) => {
    const main = document.querySelector("main");
    if (!main) return { words: ["no main"], orphans: 0, numbers: 0, badNames: [] as string[] };
    // Every text node, screen-reader-only text included (accessible names count too).
    const excluded = exceptSelectors.flatMap((selector) => [...main.querySelectorAll(selector)]);
    const walker = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
    const words: string[] = [];
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const parent = node.parentElement;
      if (!parent || parent.closest("[hidden]") || excluded.some((element) => element.contains(parent))) continue;
      if (/\bestimated\b/i.test(node.textContent ?? "")) words.push((node.textContent ?? "").trim());
    }
    for (const element of main.querySelectorAll("[aria-label]")) {
      if (excluded.some((excludedElement) => excludedElement.contains(element))) continue;
      const label = element.getAttribute("aria-label") ?? "";
      if (/\bestimated\b/i.test(label)) words.push(label);
    }
    const numbers = [...main.querySelectorAll("[data-load-number]")];
    const orphans = numbers.filter((number) => !number.closest("[data-load-info-scope]")?.querySelector("button[data-load-info]")).length;
    const badNames = [...main.querySelectorAll("button[data-load-info]")]
      .map((button) => button.getAttribute("aria-label") ?? "")
      .filter((name) => !/^About .+: how it is worked out, what it rests on and source$/.test(name));
    return { words, orphans, numbers: numbers.length, badNames };
  }, except);
  expect(result.words, "no load number or label says Estimated").toEqual([]);
  expect(result.orphans, "every load number has an info control").toBe(0);
  expect(result.badNames).toEqual([]);
  return result.numbers;
}

/**
 * Opens the first info control with the keyboard (focus + Enter), checks the panel says the
 * number is an estimate and links to the Science page, then closes it with Escape and checks
 * focus returns.
 */
export async function expectInfoControlWorksByKeyboard(page: Page): Promise<void> {
  const info = page.locator("main button[data-load-info]").first();
  await info.focus();
  await expect(info).toBeFocused();
  await expect(info).toHaveAttribute("aria-expanded", "false");
  await page.keyboard.press("Enter");
  await expect(info).toHaveAttribute("aria-expanded", "true");
  const panelId = await info.getAttribute("aria-controls");
  const panel = page.locator(`[id="${panelId ?? ""}"]`);
  await expect(panel).toBeVisible();
  // 2026-12-03: two short sentences and a link to the Science page; no headings, no confidence word.
  await expect(panel).toContainText("An estimate, not a medical measurement.");
  await expect(panel).not.toContainText(/(low|medium|high) confidence/i);
  await expect(panel.getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", /^\/science#[a-z-]+$/);
  await page.keyboard.press("Escape");
  await expect(info).toHaveAttribute("aria-expanded", "false");
  await expect(info).toBeFocused();
  await expect(panel).toBeHidden();
}

/**
 * Opens the load screens in Detailed from the first paint (the choice is remembered per screen
 * in localStorage). Since 2026-12-01 Simple shows one number, the body and one input; the
 * comparisons, legends, badges and lists these specs check live in Detailed.
 */
export async function preferDetailedView(page: Page): Promise<void> {
  await page.addInitScript(() => {
    for (const screen of ["today", "body", "trends"]) window.localStorage.setItem(`zamor.view.${screen}`, "detailed");
  });
}

/**
 * Logs out through the top bar: "Log out" sits behind the profile button since the handoff
 * restyle (2026-12-01). The profile button is a real button with `aria-expanded`; the menu's
 * "Log out" is a real button too.
 */
export async function logOutFromHeader(page: Page): Promise<void> {
  const profile = page.getByTestId("profile-button");
  await expect(profile).toHaveAttribute("aria-expanded", "false");
  await profile.click();
  await expect(profile).toHaveAttribute("aria-expanded", "true");
  await page.getByRole("button", { name: "Log out" }).click();
}

/** Opens the check-in on Today (one row until tapped, since 2026-12-01). */
export async function openCheckin(page: Page): Promise<void> {
  const disclosure = page.getByTestId("checkin-disclosure");
  if ((await disclosure.getAttribute("open")) === null) await disclosure.locator("summary").click();
}
