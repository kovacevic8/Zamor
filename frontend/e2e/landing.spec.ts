import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { expectFitsViewport, expectNoAlarmWording } from "./helpers";

/**
 * The public landing page (docs/DESIGN.md section 8): renders without the auth cookie, fits the
 * viewport, leads with team coordination, shows NO load figures (changed requirement, owner
 * direction 2026-10-28: these specs used to require "Estimated ... AU" with confidence and
 * source; they now assert that no load number, "AU", "est." or "Estimated" appears), carries no
 * alarm wording, passes axe, and the early-access form handles success and every error with the
 * API mocked through `page.route`.
 */
const LOAD_FIGURES = /\bAU\b|\best\.|estimat|×\s*RPE|\bconfidence\b|Reported by you/i;
const WAITLIST = "**/api/v1/waitlist";
const SUCCESS = "You're on the list. We'll email you when the beta opens.";

async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const widths = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    client: document.documentElement.clientWidth,
  }));
  expect(widths.scroll, "page must not overflow horizontally").toBeLessThanOrEqual(widths.client);
}

async function expectAxeClean(page: Page): Promise<void> {
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
}

async function checkLanding(page: Page, width: 375 | 1280): Promise<void> {
  await page.goto("/");
  // No auth cookie, no redirect: the page itself renders.
  await expect(page).toHaveURL(/\/$/);
  await expect(page).toHaveTitle("Zamor");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/your whole team, on the same page\./i);
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);

  // No load figures anywhere (changed requirement): no estimate card, no body map, no units.
  await expect(page.getByTestId("hero-load")).toHaveCount(0);
  await expect(page.locator("[data-region-id]")).toHaveCount(0);
  const visibleText = await page.locator("body").innerText();
  expect(visibleText).not.toMatch(LOAD_FIGURES);
  expect(visibleText).not.toMatch(/\d[\d,]*\s*AU\b/);

  // Accounts for everyone, and the AI's principles.
  await expect(page.getByRole("heading", { level: 2, name: "For coaches, physios and parents." })).toBeVisible();
  await expect(page.locator("#accounts")).toContainText("Anyone who supports an athlete can create their own Zamor account.");
  await expect(page.getByTestId("hero-support").getByRole("link")).toHaveAttribute("href", "/signup");
  await expect(page.getByTestId("ai-principles")).toContainText("The AI organises and drafts; people decide.");
  await expect(page.getByTestId("ai-principles")).toContainText("Nothing it drafts is saved without a person approving it.");

  // Team coordination (owner, 2026-10-28): the athlete decides, sharing is per person and
  // revocable, and every not-yet-built feature carries the visible coming label.
  await expect(page.getByText("The athlete decides who sees what, person by person.", { exact: false })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "Everyone who supports the athlete." })).toBeVisible();
  const privacy = page.locator("#privacy");
  await expect(privacy).toContainText("You can stop sharing at any time.");
  await expect(privacy).toContainText("If you're under 18, a parent or guardian approves each coach or physio.");
  const coming = page.locator("[data-coming='true']");
  expect(await coming.count()).toBeGreaterThanOrEqual(8);
  for (const block of await coming.all()) await expect(block).toContainText("Coming in early access");
  // The team section and the accounts section each name the coming roles.
  await expect(page.locator("[data-coming='true']", { hasText: "Nutritionist" })).toHaveCount(2);
  await expect(page.locator("[data-coming='true']", { hasText: "Drafts for staff" })).toHaveCount(1);
  await expect(page.locator("[data-coming='true']", { hasText: "Team spaces, and inviting a whole squad" })).toHaveCount(1);
  const pageText = await page.locator("body").innerText();
  expect(pageText).not.toMatch(/everyone (?:knows|sees) everything|full visibility|\bsee all\b|nothing hidden/i);

  // The trust cards and the form are there, verbatim.
  await expect(page.getByRole("heading", { name: "It's not a doctor" })).toBeVisible();
  await expect(page.getByLabel("Email")).toBeVisible();
  await expect(page.getByLabel("I'm 13 or older")).toHaveAttribute("required", "");
  await expect(page.getByRole("button", { name: "Join" })).toBeVisible();

  if (width === 375) {
    await expectFitsViewport(page);
  } else {
    await expectNoHorizontalOverflow(page);
  }
  await expectNoAlarmWording(page);
  await expectAxeClean(page);
}

async function fillAndJoin(page: Page, email = "ana@example.com"): Promise<void> {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("I'm 13 or older").check();
  await page.getByRole("button", { name: "Join" }).click();
}

function fulfilJson(status: number, body: unknown, headers: Record<string, string> = {}) {
  return { status, contentType: "application/json", headers, body: JSON.stringify(body) };
}

test("renders the landing page at 375px without the auth cookie, fits, no alarm wording, axe clean", async ({ page }) => {
  await checkLanding(page, 375);
});

test("the hero's supporter line opens signup, and the page has no load visuals to tap", async ({ page }) => {
  // Changed requirement (owner, 2026-10-28): this test used to tap the body map; the public page
  // no longer shows load figures, so it checks the new path for coaches, physios and parents.
  await page.goto("/");
  await expect(page.locator("[data-region-id]")).toHaveCount(0);
  await page.getByTestId("hero-support").getByRole("link", { name: "Create an account to support your athletes." }).click();
  await expect(page).toHaveURL(/\/signup$/);
  await expectFitsViewport(page);
});

test("early-access form: success posts the documented body and shows the confirmation", async ({ page }) => {
  let body: unknown = null;
  await page.route(WAITLIST, async (route) => {
    body = route.request().postDataJSON();
    await route.fulfill(fulfilJson(202, { status: "accepted" }));
  });
  await page.goto("/");
  await fillAndJoin(page, "Ana.K@Example.com");

  await expect(page.locator("#waitlist-result")).toHaveText(SUCCESS);
  expect(body).toEqual({ email: "ana.k@example.com", age_confirmed: true, source: "landing" });
  await expect(page.getByRole("button", { name: "Join" })).toHaveCount(0);
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
});

test("early-access form: nothing is sent until the email is valid and the box is ticked", async ({ page }) => {
  let requests = 0;
  await page.route(WAITLIST, async (route) => {
    requests += 1;
    await route.fulfill(fulfilJson(202, { status: "accepted" }));
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Join" }).click();
  await expect(page.getByText("Enter a valid email address.")).toBeVisible();
  await expect(page.getByText("You need to be 13 or older to join the waitlist.")).toBeVisible();
  await expect(page.getByLabel("Email")).toBeFocused();

  await page.getByLabel("Email").fill("ana@example.com");
  await page.getByRole("button", { name: "Join" }).click();
  await expect(page.getByText("You need to be 13 or older to join the waitlist.")).toBeVisible();
  await expect(page.getByLabel("I'm 13 or older")).toBeFocused();
  expect(requests).toBe(0);
  await expectFitsViewport(page);
});

test("early-access form: 422 age_confirmation_required shows the age message under the checkbox", async ({ page }) => {
  await page.route(WAITLIST, (route) =>
    route.fulfill(fulfilJson(422, { detail: { code: "age_confirmation_required", message: "server wording" } })),
  );
  await page.goto("/");
  await fillAndJoin(page);
  await expect(page.getByText("You need to be 13 or older to join the waitlist.")).toBeVisible();
  await expect(page.getByLabel("I'm 13 or older")).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByText("server wording")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Join" })).toBeEnabled();
});

test("early-access form: 422 validation on the email shows the email message under the field", async ({ page }) => {
  await page.route(WAITLIST, (route) =>
    route.fulfill(
      fulfilJson(422, {
        detail: [{ loc: ["body", "email"], msg: "value is not a valid email address", type: "value_error" }],
      }),
    ),
  );
  await page.goto("/");
  await fillAndJoin(page, "ana@example");
  await expect(page.getByText("Enter a valid email address.")).toBeVisible();
  await expect(page.getByLabel("Email")).toHaveAttribute("aria-invalid", "true");
});

test("early-access form: 429 shows the rate-limit message in the live region", async ({ page }) => {
  await page.route(WAITLIST, (route) =>
    route.fulfill(fulfilJson(429, { detail: { code: "rate_limited", message: "server wording" } }, { "Retry-After": "120" })),
  );
  await page.goto("/");
  await fillAndJoin(page);
  const result = page.locator("#waitlist-result");
  await expect(result).toHaveText("Too many tries. Please try again later.");
  await expect(result).toHaveAttribute("aria-live", "polite");
  await expect(page.getByRole("button", { name: "Join" })).toBeEnabled();
});

test("early-access form: any other failure shows the generic retry message and the form stays usable", async ({ page }) => {
  let calls = 0;
  await page.route(WAITLIST, (route) => {
    calls += 1;
    return calls === 1
      ? route.fulfill(fulfilJson(500, { detail: "Internal Server Error" }))
      : route.fulfill(fulfilJson(202, { status: "accepted" }));
  });
  await page.goto("/");
  await fillAndJoin(page);
  const result = page.locator("#waitlist-result");
  await expect(result).toHaveText("Couldn't join right now. Please try again.");

  await page.getByRole("button", { name: "Join" }).click();
  await expect(result).toHaveText(SUCCESS);
});

test.describe("at 1280px", () => {
  test.use({ viewport: { width: 1280, height: 900 }, isMobile: false, hasTouch: false, deviceScaleFactor: 1 });

  test("renders without the auth cookie, no horizontal overflow, no alarm wording, axe clean", async ({ page }) => {
    await checkLanding(page, 1280);
  });

  test("early-access form succeeds and the nav links point at the sections", async ({ page }) => {
    await page.route(WAITLIST, (route) => route.fulfill(fulfilJson(202, { status: "accepted" })));
    await page.goto("/");
    const nav = page.getByRole("navigation", { name: "Landing" });
    await expect(nav.getByRole("link", { name: "AI" })).toHaveAttribute("href", "#ai");
    await expect(nav.getByRole("link", { name: /load/i })).toHaveCount(0);
    await expect(nav.getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "#privacy");
    await nav.getByRole("link", { name: "Get early access" }).click();
    await expect(page).toHaveURL(/#early-access$/);
    await fillAndJoin(page);
    await expect(page.locator("#waitlist-result")).toHaveText(SUCCESS);
    await expectNoHorizontalOverflow(page);
  });
});

test("early-access form: /?src=instagram sends source instagram", async ({ page }) => {
  let body: unknown = null;
  await page.route(WAITLIST, async (route) => {
    body = route.request().postDataJSON();
    await route.fulfill(fulfilJson(202, { status: "accepted" }));
  });
  await page.goto("/?src=instagram");
  await fillAndJoin(page, "ana@example.com");
  await expect(page.locator("#waitlist-result")).toHaveText(SUCCESS);
  expect(body).toEqual({ email: "ana@example.com", age_confirmed: true, source: "instagram" });
});

test("the restyled site: example labels, no load figures, no VITAL sections, Geist, only same-origin requests", async ({ page }) => {
  const external: string[] = [];
  page.on("request", (request) => {
    const url = request.url();
    if (!url.startsWith("data:") && !url.startsWith("blob:") && new URL(url).hostname !== "localhost") external.push(url);
  });
  await page.goto("/");
  const demo = page.getByTestId("hero-demo");
  await expect(demo).toContainText("Example");
  await expect(demo).toContainText("Reviewed and saved by the athlete");
  await expect(demo).not.toContainText(LOAD_FIGURES);
  const items = await page.getByRole("list", { name: "Example entries" }).getByRole("listitem").all();
  expect(items.length).toBeGreaterThan(0);
  for (const item of items) {
    await expect(item).toHaveText(/^(?:Athlete|Coach|S&C coach|Parent|Physio) · /i);
    expect(await item.innerText()).not.toMatch(/\d/);
  }
  const text = await page.locator("body").innerText();
  expect(text).not.toMatch(/\bvital\b|\bmeals?\b|\bfood\b|\bscans?\b|breath|communit|streak/i);
  // Geist is self-hosted (next/font/local); nothing is fetched from another origin.
  const font = await page.evaluate(() => getComputedStyle(document.querySelector("[data-theme='site']")!).fontFamily);
  expect(font).toMatch(/Geist/i);
  expect(external).toEqual([]);
  await expectFitsViewport(page);
});

test.describe("with prefers-reduced-motion", () => {
  test.use({ reducedMotion: "reduce" });

  test("nothing moves: the ticker is static with no pause control, the hero card is in its final state", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("list", { name: "Example entries" })).toBeVisible();
    await expect(page.getByTestId("ticker-toggle")).toHaveCount(0);
    const state = await page.evaluate(() => {
      const track = document.querySelector(".site-ticker-track")!;
      const demo = document.querySelector("[data-testid='hero-demo']")!;
      return [getComputedStyle(track).animationName, getComputedStyle(demo).animationName, getComputedStyle(demo).opacity];
    });
    expect(state).toEqual(["none", "none", "1"]);
    expect(await page.locator(".site-reveal-pending").count()).toBe(0);
    await expectFitsViewport(page);
    // Nothing is hidden by the reveal here, so axe checks the contrast of every block.
    await expectAxeClean(page);
  });

  test("at 1440px every block is visible and axe is clean, contrast included", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    expect(await page.locator(".site-reveal-pending").count()).toBe(0);
    await expectNoHorizontalOverflow(page);
    await expectAxeClean(page);
  });
});

test("after scrolling the whole page every block is revealed and axe is clean", async ({ page }) => {
  await page.goto("/");
  await page.evaluate(async () => {
    for (let y = 0; y <= document.documentElement.scrollHeight; y += 400) {
      window.scrollTo(0, y);
      await new Promise((resolve) => setTimeout(resolve, 50));
    }
  });
  await expect.poll(() => page.locator(".site-reveal-pending").count()).toBe(0);
  // Let the last rise animations finish before axe reads the colours.
  await page.waitForTimeout(1200);
  await expectAxeClean(page);
});

test("the account-deleted notice sits on a solid surface over the hero photo", async ({ page }) => {
  await page.goto("/?account=deleted");
  const notice = page.getByTestId("account-deleted-notice");
  await expect(notice).toBeVisible();
  const background = await notice.evaluate((el) => getComputedStyle(el).backgroundColor);
  expect(background).toBe("rgb(244, 241, 236)");
  await expectFitsViewport(page);
  // The hero's entrance (rise + fade, up to ~2.4 s) must finish before axe reads the colours:
  // against a fast production server axe otherwise samples the CTA mid-fade (1.42:1).
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((animation) => animation.effect?.getComputedTiming().iterations !== Infinity)
        .map((animation) => animation.finished),
    ),
  );
  await expectAxeClean(page);
});

test.describe("at 1440px", () => {
  test.use({ viewport: { width: 1440, height: 900 }, isMobile: false, hasTouch: false, deviceScaleFactor: 1 });

  test("the product carousel moves with its buttons and the keyboard, and the page does not overflow", async ({ page }) => {
    await page.goto("/");
    const rail = page.getByTestId("product-rail");
    const previous = page.getByRole("button", { name: "Show previous features" });
    const next = page.getByRole("button", { name: "Show next features" });
    await next.scrollIntoViewIfNeeded();
    await expect(previous).toHaveAttribute("aria-disabled", "true");
    await next.click();
    await expect.poll(() => rail.evaluate((el) => el.scrollLeft)).toBeGreaterThan(100);
    await expect(previous).not.toHaveAttribute("aria-disabled");
    await previous.focus();
    await page.keyboard.press("Enter");
    await expect.poll(() => rail.evaluate((el) => el.scrollLeft)).toBeLessThan(5);
    // At the start the button is aria-disabled, never `disabled`: keyboard focus stays on it.
    await expect(previous).toHaveAttribute("aria-disabled", "true");
    await expect(previous).toBeFocused();
    await expectNoHorizontalOverflow(page);
    await expectAxeClean(page);
  });
});
