import { expect, test } from "@playwright/test";
import {
  RUNNER_TIMEZONE,
  checkScreen,
  createSessionViaApi,
  expectNoSeriousAxeViolations,
  localIsoDate,
  signUpViaApi,
} from "./helpers";

/**
 * Phase 4 /you end to end on 375x812, held to the no-load wording rule like the rest of /you:
 * the dominant hand (PATCH /auth/profile) and equipment (display only). A racket started two
 * days ago counts the 120 min of tennis logged today, a restrung date yesterday restarts the
 * line from that date, and Retire shows "Not in use".
 */
test("dominant hand and equipment usage on /you", async ({ page }) => {
  await signUpViaApi(page, { timezone: RUNNER_TIMEZONE, handedness: null });
  await createSessionViaApi(page, { session_date: localIsoDate(0), duration_min: 120, session_rpe: 6 });

  await page.goto("/you");
  const hand = page.getByRole("radiogroup", { name: "Dominant hand" });
  await expect(hand.getByRole("radio", { name: "Not said" })).toHaveAttribute("aria-checked", "true");
  await hand.getByRole("radio", { name: "Right" }).click();
  await expect(hand.getByRole("radio", { name: "Right" })).toHaveAttribute("aria-checked", "true");
  await expect
    .poll(async () => ((await (await page.request.get("/api/v1/auth/me")).json()) as { athlete: { handedness: string | null } }).athlete.handedness)
    .toBe("right");
  await page.reload();
  await expect(page.getByRole("radiogroup", { name: "Dominant hand" }).getByRole("radio", { name: "Right" })).toHaveAttribute("aria-checked", "true");

  const equipment = page.getByRole("region", { name: "Equipment" });
  await expect(equipment.getByText("No equipment yet.")).toBeVisible();
  await equipment.getByRole("button", { name: "Add equipment" }).click();
  await expect(equipment.locator("#new-equipment-kind")).toHaveValue("racket");
  await equipment.locator("#new-equipment-name").fill("Pro Staff");
  await equipment.locator("#new-equipment-model").fill("Pro Staff 97");
  await equipment.locator("#new-equipment-started").fill(localIsoDate(-2));
  await equipment.getByRole("button", { name: "Save equipment" }).click();

  const row = equipment.getByTestId("equipment-row").filter({ hasText: "Pro Staff" });
  await expect(row.getByTestId("equipment-usage")).toHaveText("Started using it 2 hours of tennis ago");
  await expect(row).toContainText("Pro Staff 97");
  await expect(equipment.getByRole("list", { name: "Rackets" })).toBeVisible();
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);

  // A restrung date before today's session: the line names the restring.
  await row.getByRole("button", { name: "Add a date for Pro Staff" }).click();
  await row.getByLabel("What happened").selectOption("restrung");
  await row.getByLabel("Date", { exact: true }).fill(localIsoDate(-1));
  await row.getByRole("button", { name: "Save date" }).click();
  await expect(row.getByTestId("equipment-usage")).toHaveText(/^Restrung .+ ago$/);
  await expect(row.getByTestId("equipment-usage")).toHaveText("Restrung 2 hours of tennis ago");
  await checkScreen(page);

  // Retire: kept in the list as not in use, with only Delete left.
  await row.getByRole("button", { name: "Retire Pro Staff" }).click();
  await expect(row.getByText("Retire Pro Staff? It stays in your list as not in use.")).toBeVisible();
  await row.getByRole("button", { name: "Yes, retire" }).click();
  await expect(row.getByTestId("equipment-usage")).toHaveText("Not in use");
  await expect(row.getByRole("button", { name: "Retire Pro Staff" })).toHaveCount(0);
  await expect(row.getByRole("button", { name: "Delete Pro Staff" })).toBeVisible();
  await checkScreen(page);
  await expectNoSeriousAxeViolations(page);
});
