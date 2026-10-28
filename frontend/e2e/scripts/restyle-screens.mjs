/**
 * Screenshots of the public website (not committed): `/`, `/login`, `/signup` and the
 * account-deleted notice (`/?account=deleted`) at 375px and
 * 1440px wide, full page, into `test-results/restyle-website/`. Run against a running server:
 * `BASE_URL=http://localhost:3000 node e2e/scripts/restyle-screens.mjs`. Add `REDUCED=1` for
 * the prefers-reduced-motion variant.
 */
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import path from "node:path";

const BASE_URL = process.env.BASE_URL ?? "http://localhost:3000";
const OUT = path.resolve("test-results/restyle-website");
const REDUCED = process.env.REDUCED === "1";
mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch();
for (const width of [375, 1440]) {
  const context = await browser.newContext({
    viewport: { width, height: width === 375 ? 812 : 900 },
    deviceScaleFactor: width === 375 ? 2 : 1,
    reducedMotion: REDUCED ? "reduce" : "no-preference",
  });
  const page = await context.newPage();
  for (const route of ["/", "/login", "/signup", "/?account=deleted"]) {
    await page.goto(`${BASE_URL}${route}`, { waitUntil: "networkidle" });
    // Let the enter animations finish and scroll once so lazy images load.
    await page.evaluate(async () => {
      for (let y = 0; y < document.body.scrollHeight; y += 600) {
        window.scrollTo(0, y);
        await new Promise((resolve) => setTimeout(resolve, 60));
      }
      window.scrollTo(0, 0);
    });
    await page.waitForTimeout(2500);
    const base = route === "/" ? "landing" : route.startsWith("/?") ? "landing-notice" : route.slice(1);
    const name = `${base}-${String(width)}${REDUCED ? "-reduced" : ""}.png`;
    await page.screenshot({ path: path.join(OUT, name), fullPage: true });
    console.log(path.join(OUT, name));
  }
  await context.close();
}
await browser.close();
