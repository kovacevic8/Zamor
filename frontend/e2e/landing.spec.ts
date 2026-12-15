import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { expectFitsViewport, expectNoAlarmWording } from "./helpers";

/**
 * The public landing page (docs/DESIGN.md section 8): renders without the auth cookie, fits the
 * viewport, labels every example figure ("Example", "Est.", AU), carries no alarm wording,
 * passes axe, and the early-access form
 * handles success and every error with the API mocked through `page.route`.
 */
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
  // The hero blocks fade in: mid-fade their text is briefly below AA, so a check that runs on a
  // warm server right after `goto` raced the enter animation. Wait for the finite ones to end.
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((animation) => animation.effect?.getComputedTiming().iterations !== Infinity)
        .map((animation) => animation.finished.catch(() => undefined)),
    ),
  );
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
}

/** Scrolls the whole page so every block has entered and been revealed, then returns to the top. */
async function revealAll(page: Page): Promise<void> {
  // Slow enough that every block is on screen for a few frames even on a busy machine.
  await page.evaluate(async () => {
    for (let y = 0; y <= document.documentElement.scrollHeight; y += 300) {
      window.scrollTo(0, y);
      await new Promise((resolve) => setTimeout(resolve, 120));
    }
  });
  // Cards further along the two sideways rows on phones enter (and are revealed) when swiped to.
  const waiting = ".z[data-anim] .rv:not([data-in]):not(.four *):not(.cards *), .z[data-anim] .wr:not([data-in])";
  await expect.poll(() => page.locator(waiting).count(), { timeout: 15_000 }).toBe(0);
  // Let the last rise and word-by-word transitions finish before axe reads the colours.
  await page.waitForTimeout(2600);
}

async function checkLanding(page: Page, width: 375 | 1280): Promise<void> {
  await page.goto("/");
  // No auth cookie, no redirect: the page itself renders.
  await expect(page).toHaveURL(/\/$/);
  await expect(page).toHaveTitle("Zamor");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^One record of your training, for you and the people you choose\./);
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);

  // Example figures are labelled: the formula's load says "Est." with AU beside "Example".
  await expect(page.getByText("Est. 630 AU").first()).toBeVisible();
  await expect(page.getByText("Example · tennis practice, 90 min × RPE 7")).toBeVisible();
  await expect(page.getByText("Example data").first()).toBeVisible();
  // The app is shown only through real screenshots, each described in words.
  const screens = page.locator(".ph img");
  expect(await screens.count()).toBeGreaterThanOrEqual(8);
  for (const screen of await screens.all()) {
    expect(await screen.getAttribute("src")).toContain("img%2Fapp%2F");
    expect(((await screen.getAttribute("alt")) ?? "").length).toBeGreaterThan(30);
  }
  // Stand-in pictures say so until real photos replace them.
  await expect(page.getByText(/^Placeholder · photo \d\d$/)).toHaveCount(8);

  // No paragraph of small print: the long method texts are on /science, not here (owner 2026-12-03).
  await expect(page.getByText("No validated method exists", { exact: false })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "How Zamor works" }).first()).toBeVisible();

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
  await revealAll(page);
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

test("Simple and Detailed switch the screen on the stage, and the six questions are all shown", async ({ page }) => {
  await page.goto("/");
  const simple = page.getByRole("button", { name: /^Simple/ });
  const detailed = page.getByRole("button", { name: /^Detailed/ });
  await expect(simple).toHaveAttribute("aria-expanded", "true");
  await detailed.click();
  await expect(detailed).toHaveAttribute("aria-expanded", "true");
  await expect(simple).toHaveAttribute("aria-expanded", "false");
  await expect(page.locator(".tp.on img")).toHaveAttribute("src", /detailed/);

  // Trimmed 2026-12-03: six short questions, none behind "Load more"; the method one links to /science.
  await expect(page.locator("#questions details")).toHaveCount(6);
  await expect(page.getByRole("button", { name: "Load more" })).toHaveCount(0);
  await expect(page.getByText("Can I take my data with me?")).toHaveCount(0);
  const method = page.locator("#questions details", { hasText: "How are the numbers worked out?" });
  await method.locator("summary").click();
  await expect(method.getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science");
});

test("phone: the menu opens with the links and the pill, and the bottom pill goes to the form", async ({ page }) => {
  await page.goto("/");
  const menuButton = page.getByRole("button", { name: "Menu" });
  await expect(menuButton).toHaveAttribute("aria-expanded", "false");
  await menuButton.click();
  await expect(menuButton).toHaveAttribute("aria-expanded", "true");
  const menu = page.getByRole("navigation", { name: "Menu" });
  await expect(menu.getByRole("link")).toHaveText(["Features", "Privacy", "How Zamor works", "Log in"]);
  await expect(menu.getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science");
  await expect(menu.getByRole("link", { name: "Log in" })).toHaveAttribute("href", "/login");
  await menu.getByRole("link", { name: "Privacy" }).click();
  await expect(page).toHaveURL(/#privacy$/);
  await expect(menu).toHaveCount(0);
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
    await expect(nav.getByRole("link", { name: "Features" })).toHaveAttribute("href", "#features");
    await expect(nav.getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "#privacy");
    await expect(nav.getByRole("link", { name: "Log in" })).toHaveAttribute("href", "/login");
    await expect(nav.getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science");
    // The header turns dark while a black band is under it.
    await page.locator("#how-it-works").scrollIntoViewIfNeeded();
    await page.evaluate(() => window.scrollBy(0, 300));
    await expect(page.locator(".top")).toHaveClass(/\bdk\b/);
    await page.evaluate(() => window.scrollTo(0, 0));
    await expect(page.locator(".top")).not.toHaveClass(/\bdk\b/);
    await page.getByRole("banner").getByRole("link", { name: "Get early access" }).click();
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

test("the site: example labels, est. loads, no out-of-scope sections, Geist, only same-origin requests", async ({ page }) => {
  const external: string[] = [];
  page.on("request", (request) => {
    const url = request.url();
    if (!url.startsWith("data:") && !url.startsWith("blob:") && new URL(url).hostname !== "localhost") external.push(url);
  });
  await page.goto("/");
  await expect(page.locator(".card")).toContainText("Example");
  await expect(page.locator(".card")).toContainText("Est. 630 AU");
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

  test("nothing moves and nothing waits hidden", async ({ page }) => {
    await page.goto("/");
    // The reveal is never armed, so every block and every word is at full strength.
    await expect(page.locator(".z[data-anim]")).toHaveCount(0);
    const state = await page.evaluate(() => {
      const hero = document.querySelector(".z .kb")!;
      const word = document.querySelector(".z .wr .w")!;
      return [getComputedStyle(hero).animationName, getComputedStyle(word).opacity];
    });
    expect(state).toEqual(["none", "1"]);
    await expectFitsViewport(page);
    // Nothing is hidden by the reveal here, so axe checks the contrast of every block.
    await expectAxeClean(page);
  });

  test("at 1440px every block is visible and axe is clean, contrast included", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await expect(page.locator(".z[data-anim]")).toHaveCount(0);
    await expectNoHorizontalOverflow(page);
    await expectAxeClean(page);
  });
});

test("after scrolling the whole page every block is revealed and axe is clean", async ({ page }) => {
  await page.goto("/");
  await revealAll(page);
  await expectAxeClean(page);
});

test("the account-deleted notice sits on a solid surface above the hero text", async ({ page }) => {
  await page.goto("/?account=deleted");
  const notice = page.getByTestId("account-deleted-notice");
  await expect(notice).toBeVisible();
  const background = await notice.evaluate((el) => getComputedStyle(el).backgroundColor);
  // White since the 2026-12-01 monochrome restyle (it was the cream of the old palette).
  expect(background).toBe("rgb(255, 255, 255)");
  await expectFitsViewport(page);
  await revealAll(page);
  await expectAxeClean(page);
});
