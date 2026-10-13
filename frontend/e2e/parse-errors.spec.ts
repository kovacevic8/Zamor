import { expect, test, type Page } from "@playwright/test";
import { checkLoadScreen, signUpViaApi } from "./helpers";

/**
 * Parse failures, with `POST /sessions/parse` mocked at the browser: the athlete's text must
 * stay in the box, the message must be athlete-facing, the screen must pass the safe-copy and
 * overflow checks, and nothing from the parser's raw output may reach the screen.
 */

const ATHLETE_TEXT = "45 min rallying, felt good";
const RAW_TEXT = '{"sport": "tennis", "activities": [], "secret_marker_raw_output": true';

const UNAVAILABLE_MESSAGE =
  "The session parser is temporarily unavailable. Your text was not saved; please try again shortly.";

async function typeAndParse(page: Page): Promise<void> {
  await page.goto("/today");
  await expect(page.getByRole("heading", { level: 2, name: "What did you do today?" })).toBeVisible();
  await page.getByLabel("What did you do today?").fill(ATHLETE_TEXT);
  await page.getByRole("button", { name: "Parse" }).click();
}

test("a 503 parser_unavailable shows the server message and keeps the text", async ({ page }) => {
  await signUpViaApi(page);
  await page.route("**/api/v1/sessions/parse", (route) =>
    route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({
        detail: { code: "parser_unavailable", message: UNAVAILABLE_MESSAGE },
      }),
    }),
  );

  await typeAndParse(page);

  await expect(page.getByRole("alert").filter({ hasText: UNAVAILABLE_MESSAGE })).toBeVisible();
  await expect(page.getByLabel("What did you do today?")).toHaveValue(ATHLETE_TEXT);
  await expect(page.getByRole("button", { name: "Parse" })).toBeEnabled();
  await expect(page.getByRole("heading", { level: 1, name: "Decode session" })).toHaveCount(0);
  await checkLoadScreen(page);
});

test("a failure parse shows one plain line, keeps the text and hides the parser's errors and raw output", async ({
  page,
}) => {
  await signUpViaApi(page);
  await page.route("**/api/v1/sessions/parse", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        parse_run_id: "3c9e5d1f-7a2b-4c8d-9e0f-6b5a4c3d2e19",
        status: "failure",
        draft: null,
        failure: { raw_text: RAW_TEXT, errors: ["activities: List should have at least 1 item"] },
        attempts: 2,
        prompt_version: "1.0.1",
        kb_version: "0.1.0",
      }),
    }),
  );

  await typeAndParse(page);

  await expect(
    page.getByRole("alert").filter({ hasText: "We couldn't read that. Try describing it differently" }),
  ).toBeVisible();
  await expect(page.getByLabel("What did you do today?")).toHaveValue(ATHLETE_TEXT);
  await expect(page.getByRole("button", { name: "Parse" })).toBeEnabled();

  // Neither the parser's validation errors nor the raw model output ever reach the screen.
  await expect(page.getByText("Details", { exact: true })).toHaveCount(0);
  const html = await page.content();
  expect(html).not.toContain("List should have at least 1 item");
  expect(html).not.toContain("secret_marker_raw_output");
  expect(html).not.toContain(RAW_TEXT);
  await checkLoadScreen(page);
});

test("a 429 rate_limited shows the server message, keeps the text and pauses Parse until Retry-After", async ({
  page,
}) => {
  const LIMIT_MESSAGE = "You've reached the limit for reading sessions for now. Try again in about a minute.";
  await signUpViaApi(page);
  let calls = 0;
  await page.route("**/api/v1/sessions/parse", (route) => {
    calls += 1;
    return route.fulfill({
      status: 429,
      contentType: "application/json",
      headers: { "Retry-After": "2" },
      body: JSON.stringify({ detail: { code: "rate_limited", message: LIMIT_MESSAGE } }),
    });
  });

  await typeAndParse(page);

  await expect(page.getByRole("status").filter({ hasText: LIMIT_MESSAGE })).toBeVisible();
  await expect(page.getByLabel("What did you do today?")).toHaveValue(ATHLETE_TEXT);
  await expect(page.getByRole("button", { name: "Parse" })).toBeDisabled();
  await expect(page.getByText("Parse turns back on by itself")).toBeVisible();
  await checkLoadScreen(page);

  await expect(page.getByRole("button", { name: "Parse" })).toBeEnabled({ timeout: 5_000 });
  await expect(page.getByText(LIMIT_MESSAGE)).toHaveCount(0);
  expect(calls).toBe(1);
});

test("a 422 validation list shows plain wording, never the Pydantic message", async ({ page }) => {
  await signUpViaApi(page);
  await page.route("**/api/v1/sessions/parse", (route) =>
    route.fulfill({
      status: 422,
      contentType: "application/json",
      body: JSON.stringify({
        detail: [{ loc: ["body", "text"], msg: "String should have at most 4000 characters", type: "string_too_long" }],
      }),
    }),
  );

  await typeAndParse(page);

  await expect(page.getByRole("alert").filter({ hasText: "The description can be at most 4000 characters." })).toBeVisible();
  await expect(page.getByText("String should have", { exact: false })).toHaveCount(0);
  await expect(page.getByLabel("What did you do today?")).toHaveValue(ATHLETE_TEXT);
  await checkLoadScreen(page);
});
