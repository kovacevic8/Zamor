// Captures the screenshots of the real app that the public website shows
// (public/img/app/*.jpg, 390x844 at 2x). Run against a running stack whose backend can parse
// (`BASE_URL`, default http://localhost:3000): `npm run make:screenshots`.
// It signs up a throwaway athlete, logs a few weeks of example sessions through the API, then
// photographs each screen. Chromium is started with the Metal backend so the 3D body is drawn by
// the graphics chip (the app falls back to the drawn figures on a software renderer).
// The output is committed; re-run when the app's look changes.
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.BASE_URL ?? "http://localhost:3000";
const OUT = join(dirname(fileURLToPath(import.meta.url)), "..", "public", "img", "app");
mkdirSync(OUT, { recursive: true });

const iso = (offset) => {
  const day = new Date();
  day.setDate(day.getDate() + offset);
  return day.toISOString().slice(0, 10);
};
const activity = (name, id, minutes, extra = {}) => ({
  name_raw: name, canonical_id: id, kind: "sport_drill", duration_min: minutes, confidence: 0.8, source: "reported", assumptions: [], ...extra,
});
/** [days ago, minutes, RPE, activities] */
const SESSIONS = [
  [-24, 75, 6, [activity("rallying", "tennis_groundstroke_rally", 75)]],
  [-22, 60, 7, [activity("serves", "tennis_serve_practice", 30), activity("points", "tennis_point_play", 30)]],
  [-19, 90, 7, [activity("point play", "tennis_point_play", 90)]],
  [-17, 45, 5, [activity("easy run", "easy_run", 45, { kind: "conditioning" })]],
  [-15, 80, 7, [activity("rallying", "tennis_groundstroke_rally", 50), activity("footwork", "tennis_footwork_drill", 30)]],
  [-12, 90, 8, [activity("serves", "tennis_serve_practice", 40), activity("point play", "tennis_point_play", 50)]],
  [-10, 60, 6, [activity("rallying", "tennis_groundstroke_rally", 60)]],
  [-8, 50, 6, [activity("easy run", "easy_run", 50, { kind: "conditioning" })]],
  [-5, 90, 7, [activity("point play", "tennis_point_play", 60), activity("footwork", "tennis_footwork_drill", 30)]],
  [-3, 75, 7, [activity("serves", "tennis_serve_practice", 35), activity("rallying", "tennis_groundstroke_rally", 40)]],
  [-2, 45, 5, [activity("easy run", "easy_run", 45, { kind: "conditioning" })]],
  [-1, 100, 8, [activity("point play", "tennis_point_play", 70), activity("serves", "tennis_serve_practice", 30)]],
  [0, 80, 7, [activity("rallying", "tennis_groundstroke_rally", 45), activity("footwork", "tennis_footwork_drill", 35)]],
];

const browser = await chromium.launch({ args: ["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"] });
const context = await browser.newContext({
  viewport: { width: 390, height: 844 },
  deviceScaleFactor: 2,
  isMobile: true,
  hasTouch: true,
  locale: "en-GB",
  reducedMotion: "no-preference",
  // The production build's CSP blocks the injected tidy-up style otherwise.
  bypassCSP: true,
});
// A stand-in speech recogniser, so the listening screen can be photographed without a microphone.
await context.addInitScript(() => {
  class FakeRecognition {
    start() { window.__fakeRecognition = this; }
    stop() { this.onend?.(); }
    abort() {}
  }
  window.SpeechRecognition = FakeRecognition;
});
const page = await context.newPage();

const legal = await (await page.request.get(`${BASE}/api/v1/legal`)).json();
const signup = await page.request.post(`${BASE}/api/v1/auth/signup`, {
  data: {
    email: `screens.${Date.now()}@example.com`, password: "correct horse battery", display_name: "Maya", date_of_birth: "1996-04-12",
    primary_sport: "tennis", secondary_sports: ["running"], handedness: "right", timezone: "UTC", units: "metric",
    accepted_terms_version: legal.terms_version, accepted_privacy_version: legal.privacy_version,
  },
});
if (signup.status() !== 201) throw new Error(`signup failed: ${signup.status()} ${await signup.text()}`);
for (const [offset, minutes, rpe, activities] of SESSIONS) {
  const response = await page.request.post(`${BASE}/api/v1/sessions`, {
    data: {
      session: { sport: activities[0].canonical_id === "easy_run" ? "running" : "tennis", session_date: iso(offset), duration_min: minutes, session_rpe: rpe, surface: null, activities, clarification: null, overall_confidence: 0.8, notes: null },
      original_text: activities.map((item) => `${item.duration_min} min ${item.name_raw}`).join(", "),
      extras: null,
    },
  });
  if (response.status() !== 201) throw new Error(`session failed: ${response.status()} ${await response.text()}`);
}

const settle = (ms = 1800) => page.waitForTimeout(ms);
const shoot = async (name) => {
  await page.screenshot({ path: join(OUT, `${name}.jpg`), type: "jpeg", quality: 86 });
  console.log(`${name}.jpg`);
};
/** Hides what a visitor never has on screen: the email reminder and Next's dev badge. */
const tidy = () =>
  page.addStyleTag({ content: `[data-testid="verify-email-banner"], nextjs-portal { display: none !important; }` });
const open = async (path) => {
  await page.goto(`${BASE}${path}`, { waitUntil: "networkidle" });
  await tidy();
  await settle();
};

const view = (mode) =>
  page.evaluate((value) => {
    for (const screen of ["today", "body", "trends"]) window.localStorage.setItem(`zamor.view.${screen}`, value);
  }, mode);

// `ONLY=checkin,sharing npm run make:screenshots` takes just those pictures (the review one makes a parser call).
const ONLY = process.env.ONLY ? process.env.ONLY.split(",") : null;
const want = (...names) => !ONLY || names.some((name) => ONLY.includes(name));

if (want("today", "simple", "detailed")) {
  await open("/today");
  await shoot("today");
  // The two views of Today, for the website's "Simple or detailed" section.
  await view("simple");
  await open("/today");
  await settle(4000);
  await shoot("simple");
  await view("detailed");
  await open("/today");
  await settle(4000);
  await shoot("detailed");
  await page.evaluate(() => {
    for (const screen of ["today", "body", "trends"]) window.localStorage.removeItem(`zamor.view.${screen}`);
  });
}

if (want("body")) {
  await open("/body");
  await page.getByTestId("body-3d").waitFor({ timeout: 20_000 });
  await settle(5000);
  // The restyled Body screen opens on the body card: photograph it from the top.
  await page.evaluate(() => window.scrollTo(0, 0));
  await settle(1200);
  await shoot("body");
}

if (want("trends")) {
  await open("/trends");
  await page.getByRole("table").first().scrollIntoViewIfNeeded();
  await page.evaluate(() => window.scrollBy(0, -236));
  await settle(800);
  await shoot("trends");
}

if (want("voice", "review")) {
  await open("/today");
  await page.getByRole("button", { name: "Start dictation" }).click();
  await page.evaluate(() => {
    const said = "Two hours of tennis on clay, lots of serves, then an easy 20 minute run. Felt like a 7.";
    window.__fakeRecognition.onresult({ resultIndex: 0, results: [Object.assign([{ transcript: said }], { isFinal: false })] });
  });
  // Keep the wave moving as if someone were talking: a few bursts of speech, then the picture.
  for (let burst = 0; burst < 6; burst += 1) {
    await page.evaluate(() => {
      const said = "Two hours of tennis on clay, lots of serves, then an easy 20 minute run. Felt like a 7.";
      window.__fakeRecognition.onresult({ resultIndex: 0, results: [Object.assign([{ transcript: said }], { isFinal: false })] });
    });
    await page.waitForTimeout(220);
  }
  await shoot("voice");
  await page.getByRole("button", { name: /^Review/ }).click();
  await page.getByRole("button", { name: /add to my body load/i }).waitFor({ timeout: 45_000 });
  await tidy();
  await page.evaluate(() => window.scrollTo(0, 0));
  await settle(1200);
  await shoot("review");
}

if (want("ask")) {
  await open("/ask");
  const optIn = page.getByRole("switch");
  if ((await optIn.count()) > 0 && (await optIn.first().getAttribute("aria-checked")) === "false") {
    await optIn.first().click();
    await settle(1500);
  }
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.getByRole("textbox").first().fill("How did this week compare with last week?");
  await settle(1200);
  await shoot("ask");
}

if (want("history")) {
  await open("/history");
  await shoot("history");
}

// For the website's feature cards: the check-in, a tennis session and the sharing screen.
if (want("checkin")) {
  await open("/today");
  await view("simple");
  await open("/today");
  const checkin = page.getByTestId("checkin-disclosure");
  await checkin.locator("summary").click();
  await settle(1200);
  await checkin.evaluate((element) => window.scrollTo(0, element.getBoundingClientRect().top + window.scrollY - 96));
  await settle(800);
  await shoot("checkin");
}

if (want("session")) {
  await open("/history");
  await page.getByRole("link", { name: /tennis/i }).first().click();
  await page.waitForURL(/\/sessions\//);
  await tidy();
  await settle(2500);
  await shoot("session");
}

if (want("sharing")) {
  await open("/you/sharing");
  await shoot("sharing");
}

await browser.close();
