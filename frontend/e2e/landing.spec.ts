import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { expectFitsViewport, expectNoAlarmWording } from "./helpers";

/**
 * The public landing page (docs/DESIGN.md section 8): renders without the auth cookie, fits the
 * viewport, shows the example week's estimate with "Estimated", "AU", level, change,
 * confidence and source, carries no alarm wording, passes axe, and the early-access form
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
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
}

async function checkLanding(page: Page, width: 375 | 1280): Promise<void> {
  await page.goto("/");
  // No auth cookie, no redirect: the page itself renders.
  await expect(page).toHaveURL(/\/$/);
  await expect(page).toHaveTitle("Zamor");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/know what training does to your body\./i);
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);

  // The hero number: Estimated, the unit, the level, the change, confidence and source.
  const hero = page.getByTestId("hero-load");
  await expect(hero).toContainText("Estimated 1,240 AU");
  await expect(hero).toContainText("Very high");
  await expect(hero).toContainText("+40% vs last week");
  await expect(hero).toContainText(/medium confidence/i);
  await expect(hero).toContainText("Reported by you");
  await expect(page.getByText(/Example week/).first()).toBeVisible();
  await expect(page.getByText("Above last week · +20%")).toBeVisible();

  // The real body map with the 16 regions, the shoulder selected.
  const regions = page.locator("[role='button'][data-region-id]");
  await expect(regions).toHaveCount(16);
  await expect(page.locator("[role='button'][data-region-id='shoulder']")).toHaveAttribute("aria-pressed", "true");
  for (const region of await regions.all()) {
    expect(await region.getAttribute("aria-label")).toMatch(/AU estimated/);
  }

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

test("tapping a region moves the hero card to that region", async ({ page }) => {
  await page.goto("/");
  await page.locator("[role='button'][data-region-id='elbow']").click();
  const hero = page.getByTestId("hero-load");
  await expect(hero).toContainText("Elbow");
  await expect(hero).toContainText("Estimated 300 AU");
  await expect(hero).toContainText("−5% vs last week");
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
    await nav.getByRole("link", { name: "Get early access" }).click();
    await expect(page).toHaveURL(/#early-access$/);
    await fillAndJoin(page);
    await expect(page.locator("#waitlist-result")).toHaveText(SUCCESS);
    await expectNoHorizontalOverflow(page);
  });
});
