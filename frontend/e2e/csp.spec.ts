import { expect, test, type Page, type Response } from "@playwright/test";
import { agreeAndCreateAccount, uniqueEmail } from "./helpers";

/**
 * H4 and H5 (docs/PROGRESS.md, "Hardening"): the main flows run under the nonce-based
 * Content-Security-Policy from `src/proxy.ts` with zero violations, and no request the router
 * makes on the way fails (the `/today?_rsc=` prefetch 404 after signup).
 *
 * Violations are collected three ways: the `securitypolicyviolation` DOM event (reported through
 * an exposed function, so it survives navigations), console messages that mention the policy,
 * and uncaught page errors. The suite runs against `next dev` by default; point
 * `E2E_WEB_PORT` at a `next start` server to check the production policy (no 'unsafe-eval',
 * real segment prefetches) with the same assertions.
 */

type Collected = { violations: string[]; failedRequests: string[] };

async function collect(page: Page): Promise<Collected> {
  const collected: Collected = { violations: [], failedRequests: [] };
  await page.exposeFunction("__reportCspViolation", (summary: string) => {
    collected.violations.push(summary);
  });
  await page.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (event) => {
      const report = (window as unknown as { __reportCspViolation: (summary: string) => void }).__reportCspViolation;
      report(`${event.violatedDirective} blocked ${event.blockedURI || "inline"} at ${event.sourceFile}:${String(event.lineNumber)}`);
    });
  });
  page.on("console", (message) => {
    if (/content security policy/i.test(message.text())) collected.violations.push(`console: ${message.text()}`);
  });
  page.on("pageerror", (error) => {
    collected.violations.push(`pageerror: ${error.message}`);
  });
  page.on("response", (response: Response) => {
    const url = new URL(response.url());
    // Same-origin page and router requests only; API errors are part of the flows under test.
    if (url.origin !== new URL(page.url() || "http://x").origin && page.url() !== "about:blank") return;
    if (url.pathname.startsWith("/api/")) return;
    if (response.status() >= 400) collected.failedRequests.push(`${String(response.status())} ${url.pathname}${url.search}`);
  });
  return collected;
}

async function expectPolicy(page: Page, path: string): Promise<string> {
  const response = await page.goto(path);
  expect(response, path).not.toBeNull();
  const policy = response!.headers()["content-security-policy"] ?? "";
  const scriptSrc = policy.split(";").map((d) => d.trim()).find((d) => d.startsWith("script-src")) ?? "";
  expect(scriptSrc, `${path} script-src`).toMatch(/'nonce-[A-Za-z0-9+/=]+'/);
  expect(scriptSrc).toContain("'strict-dynamic'");
  expect(scriptSrc).not.toContain("'unsafe-inline'");
  expect(policy).toContain("object-src 'none'");
  expect(policy).toContain("frame-ancestors 'none'");
  // Every script element carries this response's nonce (Next stamps it while rendering). The dev
  // overlay's <script data-nextjs-dev-overlay> is a host element for its portal, not code.
  const nonce = /'nonce-([^']+)'/.exec(scriptSrc)?.[1] ?? "";
  const scripts = await page.evaluate(() =>
    Array.from(document.querySelectorAll<HTMLScriptElement>("script:not([data-nextjs-dev-overlay])")).map((s) => ({
      src: s.src,
      nonce: s.nonce,
      type: s.type,
      head: s.outerHTML.slice(0, 120),
    })),
  );
  expect(scripts.length).toBeGreaterThan(0);
  const inlineWithoutNonce = scripts.filter((s) => s.nonce === "" && !s.src).map((s) => s.head);
  expect(inlineWithoutNonce, `${path} inline scripts without a nonce`).toEqual([]);
  expect(scripts.some((s) => s.nonce === nonce), `${path} scripts carry the response nonce`).toBe(true);
  return nonce;
}

test("main flows run under the nonce CSP with no violations and no failed router requests", async ({ page }) => {
  test.setTimeout(120_000);
  const collected = await collect(page);

  // Landing (signed out), then signup through the form.
  const first = await expectPolicy(page, "/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  // Interact with a client control so the landing's client code and styles run. (The handoff
  // landing has no body map any more; the Simple / Detailed stage is its interactive block.)
  const detailed = page.getByRole("button", { name: /^Detailed/ });
  await detailed.click();
  await expect(detailed).toHaveAttribute("aria-expanded", "true");

  const second = await expectPolicy(page, "/signup");
  expect(second, "a fresh nonce per request").not.toBe(first);
  await page.getByLabel("Name").fill("Csp");
  await page.getByLabel("Email").fill(uniqueEmail("csp"));
  await page.getByLabel("Password").fill("correct horse battery");
  await page.getByLabel("Date of birth").fill("1995-05-05");
  await agreeAndCreateAccount(page);
  await expect(page).toHaveURL(/\/today$/);
  await expect(page.getByRole("heading", { level: 1, name: "Your body this week" })).toBeVisible();

  // Log and parse, then save.
  await page.getByLabel("What did you do today?").fill("45 min rallying, felt good");
  await page.getByRole("button", { name: "Parse" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Decode session" })).toBeVisible();
  await page.getByRole("listitem").filter({ hasText: "Activity 1" }).getByLabel("RPE (0-10)").fill("6");
  await page.getByRole("button", { name: "Add to my body load" }).click();
  await expect(page).toHaveURL(/\/sessions\/[0-9a-f-]{36}$/);
  await expect(page.getByText("Session load", { exact: true })).toBeVisible();

  // Client-side navigation through the primary tabs.
  const nav = page.getByRole("navigation", { name: "Primary" });
  await nav.getByRole("link", { name: "History" }).click();
  await expect(page).toHaveURL(/\/history$/);

  // Full loads of the main screens, each checked for the policy.
  await expectPolicy(page, "/today");
  await expectPolicy(page, "/trends");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expectPolicy(page, "/body");
  await expect(page.locator("[role='button'][data-region-id]").first()).toBeVisible();
  await page.locator("[role='button'][data-region-id]").first().click();
  await expectPolicy(page, "/you");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

  await expectPolicy(page, "/you/sharing");
  await expect(page.getByRole("heading", { level: 1, name: "Sharing" })).toBeVisible();
  await page.getByRole("button", { name: "Share with someone" }).click();
  await expect(page.getByTestId("grant-form")).toBeVisible();

  await expectPolicy(page, "/ask");
  await page.getByTestId("ask-opt-in").getByRole("switch", { name: "Ask Zamor" }).click();
  await page.getByLabel("Your question").fill("How did my training look this week?");
  await page.getByRole("button", { name: "Ask" }).click();
  await expect(page.getByTestId("answer")).toHaveAttribute("data-status", "answered");

  // Let late prefetches and reports land.
  await page.waitForTimeout(1_000);
  expect(collected.violations, "CSP violations").toEqual([]);
  expect(collected.failedRequests, "failed page or router requests").toEqual([]);
});

test("the public legal pages render under the CSP with no violations", async ({ page }) => {
  const collected = await collect(page);
  // The legal endpoint lands with L1; mock it so the rendering (not the backend) is under test.
  await page.route("**/api/v1/legal/*", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        version: "a1b2c3d4e5f6",
        is_template: true,
        content_markdown: "# Privacy notice\n\n**Bold**, *italic*, `code` and [terms](/terms).\n\n<style>body{display:none}</style>",
      }),
    }),
  );
  for (const path of ["/privacy", "/terms"]) {
    await expectPolicy(page, path);
    await expect(page.getByRole("note")).toBeVisible();
    // Raw <style> in the document stays text: no inline style element is created.
    expect(await page.locator("main style").count()).toBe(0);
  }
  expect(collected.violations).toEqual([]);
  expect(collected.failedRequests).toEqual([]);
});
