import { expect, test } from "@playwright/test";
import { RUNNER_TIMEZONE, checkLoadScreen, createSessionViaApi, expectNoSeriousAxeViolations, localIsoDate, preferDetailedView, signUpViaApi } from "./helpers";

/**
 * Body in Detailed (docs/DESIGN.md 16.20, on the frame of 16.13): every muscle named and shaded
 * as its muscle group; tendons, fascia and ligaments named and never shaded.
 *
 * Headless Chromium draws WebGL with a software renderer (SwiftShader), which the app treats
 * like a device that cannot run the 3D body: the 3D muscles are never loaded here and the drawn
 * figure stands in. That is expected, and it is the point of this spec: it exercises the
 * fallback, where the muscle rows and the detail card must do everything the 3D picture does.
 * The camera flights, the colours on the model and the opening reveal are not covered by any
 * automated test (the unit tests check what the screen asks of the viewer, through a mock).
 */
test("Body, Detailed: the drawn figure stands in for the 3D muscles; regions, muscle rows and the detail card work", async ({ page }) => {
  await preferDetailedView(page);
  await signUpViaApi(page, { timezone: RUNNER_TIMEZONE });
  await createSessionViaApi(page, { session_date: localIsoDate(), duration_min: 60, session_rpe: 6 });

  await page.goto("/body");
  await expect(page.getByRole("heading", { name: "Muscle groups, estimated", exact: true })).toBeVisible();

  // The fallback: the drawn figure, no view tabs, no skin switch, no model credit.
  const body = page.getByTestId("anatomy-body");
  await expect(body).toHaveAttribute("data-figure", "drawn");
  await expect(page.getByTestId("anatomy-3d")).toHaveCount(0);
  await expect(body.locator("[role='button'][data-region-id]")).toHaveCount(21);
  await expect(page.getByRole("switch", { name: "Skin outline" })).toHaveCount(0);
  await expect(page.getByTestId("anatomy-credit")).toHaveCount(0);
  await expect(page.getByText("3D view unavailable. Every muscle is listed below by group.")).toBeVisible();
  // The method and its limits are one link away (2026-12-03), not a paragraph under the body.
  await expect(page.getByTestId("structure-estimate-note")).toHaveCount(0);
  await expect(body.getByRole("link", { name: "How Zamor works" }).first()).toHaveAttribute("href", "/science#muscles-tendons");

  // Whole body: the highest muscle groups of the week, each a button named with its level
  // in words and its share (nearest 5%), never an AU figure.
  const panel = page.getByRole("region", { name: "Muscles", exact: true });
  await expect(panel).toHaveAttribute("data-focus", "body");
  const top = panel.getByRole("list", { name: "Highest this week" }).getByRole("button");
  await expect(top.first()).toBeVisible();
  for (const row of await top.all()) {
    const name = (await row.getAttribute("aria-label")) ?? "";
    // Muscle groups, not single structures: "Quadriceps: high, about 60%".
    expect(name).toMatch(/^[a-zA-Z ]+: (low|moderate|high|very high), (about \d+%|under 5%)$/);
    expect(await row.getAttribute("data-group-id")).not.toBeNull();
    expect(name).not.toMatch(/\bAU\b/);
  }
  // The largest muscle group of a first week is the reference itself.
  await expect(top.first()).toHaveAttribute("aria-label", /: very high, about 100%$/);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // Zoom to a muscle group: the URL follows, the group's level is said once, its muscles are
  // listed by name and the region detail sits under them.
  await page.getByRole("button", { name: "Zoom to Shoulder", exact: true }).click();
  await expect(page).toHaveURL(/\/body\?start=\d{4}-\d{2}-\d{2}&region=shoulder$/);
  await expect(panel).toHaveAttribute("data-focus", "region");
  const rows = panel.getByRole("list", { name: "Muscles: Shoulder" }).getByRole("button");
  await expect(rows).toHaveCount(8);
  for (const row of await rows.all()) {
    await expect(row).toHaveAttribute("aria-label", /: (shaded as shoulder, (low|moderate|high|very high), (about \d+%|under 5%)|no estimate this week|not shaded)$/);
    // Name-only rows: no number per muscle.
    await expect(row).not.toContainText("%");
    const box = await row.boundingBox();
    expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
  }
  await expect(page.getByRole("region", { name: "Shoulder", exact: true }).getByRole("heading", { level: 1, name: "Shoulder" })).toBeVisible();
  await checkLoadScreen(page);

  // One muscle, by keyboard: the detail card with the group whose shade it wears, the group's
  // level and share, how it was estimated, its confidence value and its source.
  await rows.first().focus();
  const picked = ((await rows.first().getAttribute("aria-label")) ?? "").split(":")[0] ?? "";
  await page.keyboard.press("Enter");
  await expect(panel).toHaveAttribute("data-focus", "structure");
  const card = panel.getByTestId("structure-card");
  await expect(card.getByRole("heading", { name: picked, exact: true })).toBeFocused();
  await expect(card.getByTestId("structure-share")).toHaveText(/^(About \d+%|Under 5%)$/);
  await expect(card).toContainText(/Shaded as its muscle group: Shoulder/i);
  await expect(card).not.toContainText(/of the shoulder estimate|Share of its region/i);
  await expect(card).not.toContainText("How it's worked out");
  await expect(card).toContainText("What it rests on");
  await expect(card.getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science#muscles-tendons");
  await expect(card).toContainText("From expert-set weights");
  await expect(card).toContainText(/Confidence value\s*(Low|Medium|High) confidence/i);
  await expect(card).toContainText("Source");
  await expect(card).toContainText("Reported by you");
  await expect(card).not.toContainText(/\bAU\b/);
  await checkLoadScreen(page);
  await expectNoSeriousAxeViolations(page);

  // Out again one step at a time: Escape leaves the muscle, the "Whole body" control the region.
  await page.keyboard.press("Escape");
  await expect(panel).toHaveAttribute("data-focus", "region");
  await panel.getByRole("button", { name: "Whole body", exact: true }).click();
  await expect(page).toHaveURL(/\/body\?start=\d{4}-\d{2}-\d{2}$/);
  await expect(panel).toHaveAttribute("data-focus", "body");

  // The full list: 21 groups, every one of the 114 structures a button once its group is open.
  const all = page.getByRole("region", { name: "All muscles, by group", exact: true });
  const groups = all.locator("details[data-structure-group]");
  await expect(groups).toHaveCount(21);
  for (const group of await groups.all()) await group.locator("summary").click();
  await expect(all.locator("button[data-structure-id]")).toHaveCount(114);
  // A structure with nothing this week says so in words; a tendon, fascia or ligament says it is not shaded.
  await expect(all.locator("button[data-structure-id][data-level='none']").first()).toHaveAttribute("aria-label", /: (no estimate this week|not shaded)$/);
  await checkLoadScreen(page);

  // Simple is unchanged: the region silhouette, no muscles panel.
  await page.getByRole("tab", { name: "Simple" }).click();
  await expect(page.getByTestId("anatomy-body")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Muscles", exact: true })).toHaveCount(0);
});
