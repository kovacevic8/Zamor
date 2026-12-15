import { expect, test, type Page } from "@playwright/test";
import { expectFitsViewport, expectNoAlarmWording, expectNoSeriousAxeViolations, signUpViaApi } from "./helpers";

/**
 * Integrations (AC I-5) end to end against the stub backend with the in-process fake WHOOP
 * (`INTEGRATIONS_FAKE=1`, `PUBLIC_BASE_URL` = this frontend's origin; playwright.config.ts). The
 * fake consent page creates a WHOOP user with three workouts and a week of sleeps and recoveries
 * ending today. The fake Garmin consent page creates a Garmin user with three activities and a
 * week of dailies, sleeps and HRV ending today, delivered in-process as notifications.
 */

async function startWhoopConsent(page: Page): Promise<void> {
  await page.goto("/you/connections");
  const whoop = page.getByTestId("provider-whoop");
  await expect(whoop.getByTestId("provider-status")).toHaveText("Not connected");
  await whoop.getByRole("button", { name: "Connect WHOOP" }).click();
  const consent = page.getByTestId("consent-step");
  await expect(consent.getByRole("heading", { name: "Before you connect WHOOP" })).toBeVisible();
  await expect(consent).toContainText("WHOOP's Recovery and Strain scores are not kept or shown.");
  await expect(consent).toContainText("Workouts don't count toward your load until you confirm them.");
  await expect(consent).toContainText("If you're under 18, check with a parent or guardian first.");
  await consent.getByRole("button", { name: "Continue to WHOOP" }).click();
  await expect(page).toHaveURL(/\/api\/v1\/fake-providers\/whoop\/authorize\?/);
}

test("connect WHOOP, review its workouts and recovery values, sync now, then disconnect and delete its data", async ({ page }) => {
  await signUpViaApi(page, { verified: true, display_name: "Whoop Wren", timezone: "UTC" });
  await page.goto("/you/connections");
  await expect(page.getByRole("heading", { level: 2, name: "Connected apps" })).toBeVisible();
  // Garmin is listed; what it reads is said at the point of connecting (trim of 2026-12-03). Whether it is available depends on the server (J3).
  await expect(page.getByTestId("provider-garmin").getByRole("heading", { name: "Garmin" })).toBeVisible();
  await expect(page.getByTestId("provider-garmin")).not.toContainText("Body Battery");
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);

  await startWhoopConsent(page);
  await page.locator("#allow").click();

  // Back on the app with the success message; the query is gone from the address bar.
  await expect(page.getByText("WHOOP is connected. Your last 30 days are being added.")).toBeVisible();
  await expect(page).toHaveURL(/\/you\/connections$/);
  const whoop = page.getByTestId("provider-whoop");
  await expect(whoop.getByTestId("provider-status")).toHaveText("Connected");
  await expect(whoop.getByTestId("provider-dates")).toContainText("Connected on");
  await expect(whoop.getByTestId("provider-dates")).toContainText("Last updated");
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);

  // The backfilled workouts wait in review, named by source; nothing counts yet.
  await page.goto("/you/connections/workouts");
  const toReview = page.getByRole("list", { name: "To review" });
  await expect(toReview.getByTestId("workout-card")).toHaveCount(3);
  await expect(toReview.getByTestId("workout-source")).toHaveText(["From WHOOP", "From WHOOP", "From WHOOP"]);
  await expect(page.getByTestId("not-counted-line")).toHaveText("Imported workouts don't count until you confirm them.");
  await expectNoSeriousAxeViolations(page);

  // Recovery values with their source; WHOOP's HRV is RMSSD.
  await page.goto("/recovery");
  const rmssd = page.getByRole("region", { name: "Heart rate variability (RMSSD)" });
  await expect(rmssd).toContainText("From WHOOP");
  await expect(rmssd.getByTestId("measured-label")).toHaveText("Measured");
  await expect(page.getByRole("region", { name: "Resting heart rate" })).toContainText("From WHOOP");
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);

  // Sync now: nothing new, but the update is confirmed.
  await page.goto("/you/connections");
  await page.getByTestId("provider-whoop").getByRole("button", { name: "Sync now WHOOP" }).click();
  await expect(page.getByTestId("provider-whoop").getByTestId("provider-result")).toContainText("WHOOP is up to date: no new workouts");

  // Delete only WHOOP's heart rate and sleep values (behind a confirm); the workouts stay.
  await page.getByTestId("provider-whoop").getByRole("button", { name: "Delete WHOOP heart rate and sleep values" }).click();
  const deleteStep = page.getByTestId("delete-values-step");
  await expect(deleteStep.getByRole("heading", { name: "Delete WHOOP heart rate and sleep values?" })).toBeFocused();
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);
  await deleteStep.getByRole("button", { name: "Yes, delete them" }).click();
  await expect(page.getByTestId("provider-whoop").getByTestId("provider-result")).toHaveText("Deleted your WHOOP heart rate and sleep values.");
  await expect(page.getByTestId("provider-whoop").getByRole("button", { name: /Delete WHOOP/ })).toHaveCount(0);
  await expect(page.getByTestId("provider-whoop").getByTestId("provider-status")).toHaveText("Connected");
  await page.goto("/recovery");
  await expect(page.getByText("Nothing imported yet")).toBeVisible();
  await page.goto("/you/connections/workouts");
  await expect(page.getByRole("list", { name: "To review" }).getByTestId("workout-card")).toHaveCount(3);
  await page.goto("/you/connections");

  // Disconnect and delete the data that wasn't added to a session.
  await page.getByTestId("provider-whoop").getByRole("button", { name: "Disconnect WHOOP" }).click();
  const step = page.getByTestId("disconnect-step");
  await expect(step.getByRole("radio", { name: "Keep the data already added" })).toBeChecked();
  await expectNoSeriousAxeViolations(page);
  await step.getByRole("radio", { name: /Also delete WHOOP heart rate and sleep values/ }).check();
  await step.getByRole("button", { name: "Disconnect WHOOP" }).click();
  await expect(page.getByText("WHOOP is disconnected. Its heart rate and sleep values and unreviewed workouts were deleted.")).toBeVisible();
  await expect(page.getByTestId("provider-whoop").getByTestId("provider-status")).toHaveText("Not connected");

  await page.goto("/you/connections/workouts");
  await expect(page.getByText("Nothing to review")).toBeVisible();
  await page.goto("/recovery");
  await expect(page.getByText("Nothing imported yet")).toBeVisible();
});

async function connectViaFake(page: Page, provider: "whoop" | "garmin", name: string): Promise<void> {
  await page.goto("/you/connections");
  const card = page.getByTestId(`provider-${provider}`);
  await expect(card.getByTestId("provider-status")).toHaveText("Not connected");
  await card.getByRole("button", { name: `Connect ${name}` }).click();
  await page.getByTestId("consent-step").getByRole("button", { name: `Continue to ${name}` }).click();
  await expect(page).toHaveURL(new RegExp(`/api/v1/fake-providers/${provider}/authorize\\?`));
  await page.locator("#allow").click();
  await expect(page).toHaveURL(/\/you\/connections$/);
  await expect(card.getByTestId("provider-status")).toHaveText("Connected");
}

test("connect Garmin, review its workouts and RMSSD, sync now, then disconnect and delete its data", async ({ page }) => {
  await signUpViaApi(page, { verified: true, display_name: "Garmin Gale", timezone: "UTC" });
  await page.goto("/you/connections");
  const garmin = page.getByTestId("provider-garmin");
  await expect(garmin.getByTestId("provider-status")).toHaveText("Not connected");
  await garmin.getByRole("button", { name: "Connect Garmin" }).click();
  const consent = page.getByTestId("consent-step");
  await expect(consent.getByRole("heading", { name: "Before you connect Garmin" })).toBeVisible();
  await expect(consent).toContainText("Garmin's Body Battery, stress and readiness are not kept or shown.");
  await expect(consent).toContainText("Workouts don't count toward your load until you confirm them.");
  await expect(consent).toContainText("If you're under 18, check with a parent or guardian first.");
  await expectNoSeriousAxeViolations(page);
  await consent.getByRole("button", { name: "Continue to Garmin" }).click();
  await expect(page).toHaveURL(/\/api\/v1\/fake-providers\/garmin\/authorize\?/);
  await page.locator("#allow").click();

  await expect(page.getByText("Garmin is connected. Garmin will send your last 30 days shortly.")).toBeVisible();
  await expect(page).toHaveURL(/\/you\/connections$/);
  await expect(garmin.getByTestId("provider-status")).toHaveText("Connected");
  await expect(garmin.getByTestId("provider-dates")).toContainText("Connected on");
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);

  // The activities wait in review, named by source; nothing counts yet.
  await page.goto("/you/connections/workouts");
  const toReview = page.getByRole("list", { name: "To review" });
  await expect(toReview.getByTestId("workout-card")).toHaveCount(3);
  await expect(toReview.getByTestId("workout-source")).toHaveText(["From Garmin", "From Garmin", "From Garmin"]);
  await expect(page.getByTestId("not-counted-line")).toHaveText("Imported workouts don't count until you confirm them.");
  await expectNoSeriousAxeViolations(page);

  // Garmin is the only source: its HRV is RMSSD, and resting heart rate and sleep come from it too.
  await page.goto("/recovery");
  const rmssd = page.getByRole("region", { name: "Heart rate variability (RMSSD)" });
  await expect(rmssd).toContainText("From Garmin");
  await expect(rmssd).not.toContainText("also from");
  await expect(rmssd.getByTestId("measured-label")).toHaveText("Measured");
  await expect(page.getByRole("region", { name: "Resting heart rate" })).toContainText("From Garmin");
  await expect(page.getByRole("region", { name: "Sleep time" })).toContainText("From Garmin");
  await expectFitsViewport(page);
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);

  // Sync now asks Garmin to send the data again: no counts, a plain "shortly" line.
  await page.goto("/you/connections");
  await garmin.getByRole("button", { name: "Sync now Garmin" }).click();
  await expect(garmin.getByTestId("provider-result")).toHaveText("Garmin will send your data shortly. Check back in a few minutes.");
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);

  // WHOOP too: both have RMSSD on the same 7 days, so the engine's tie order picks WHOOP and
  // Garmin is listed as "also from" (one source per metric, docs/LOAD_MODEL.md section 11.2).
  await connectViaFake(page, "whoop", "WHOOP");
  await page.goto("/recovery");
  await expect(rmssd).toContainText("From WHOOP · also from Garmin");
  await expectNoSeriousAxeViolations(page);

  // Disconnect Garmin and delete the data that wasn't added to a session.
  await page.goto("/you/connections");
  await garmin.getByRole("button", { name: "Disconnect Garmin" }).click();
  const step = page.getByTestId("disconnect-step");
  await expect(step.getByRole("radio", { name: "Keep the data already added" })).toBeChecked();
  await step.getByRole("radio", { name: /Also delete Garmin heart rate and sleep values/ }).check();
  await step.getByRole("button", { name: "Disconnect Garmin" }).click();
  await expect(page.getByText("Garmin is disconnected. Its heart rate and sleep values and unreviewed workouts were deleted.")).toBeVisible();
  await expect(garmin.getByTestId("provider-status")).toHaveText("Not connected");
  // Garmin's values are gone, so no delete action is left for it; WHOOP's values stay.
  await expect(garmin.getByRole("button", { name: /Delete Garmin/ })).toHaveCount(0);
  await expect(page.getByTestId("provider-whoop").getByRole("button", { name: "Delete WHOOP heart rate and sleep values" })).toBeVisible();

  await page.goto("/you/connections/workouts");
  await expect(page.getByRole("list", { name: "To review" }).getByTestId("workout-source")).toHaveText(["From WHOOP", "From WHOOP", "From WHOOP"]);
  await page.goto("/recovery");
  await expect(rmssd).toContainText("From WHOOP");
  await expect(rmssd).not.toContainText("Garmin");
});

test("denying access at WHOOP comes back with a plain message and nothing connected", async ({ page }) => {
  await signUpViaApi(page, { verified: true, display_name: "Deny Dara", timezone: "UTC" });
  await startWhoopConsent(page);
  await page.locator("#deny").click();
  await expect(page.getByTestId("connection-notice").getByRole("alert")).toContainText("WHOOP wasn't connected because access wasn't allowed. You can try again any time.");
  await expect(page).toHaveURL(/\/you\/connections$/);
  await expect(page.getByTestId("provider-whoop").getByTestId("provider-status")).toHaveText("Not connected");
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);
});
