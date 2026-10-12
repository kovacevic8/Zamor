import { expect, test, type Page } from "@playwright/test";
import { expectFitsViewport, expectNoAlarmWording, expectNoSeriousAxeViolations, signUpViaApi } from "./helpers";

/**
 * Integrations (AC I-5) end to end against the stub backend with the in-process fake WHOOP
 * (`INTEGRATIONS_FAKE=1`, `PUBLIC_BASE_URL` = this frontend's origin; playwright.config.ts). The
 * fake consent page creates a WHOOP user with three workouts and a week of sleeps and recoveries
 * ending today. Garmin is only checked for its card (its availability depends on the server).
 */

async function startWhoopConsent(page: Page): Promise<void> {
  await page.goto("/you/connections");
  const whoop = page.getByTestId("provider-whoop");
  await expect(whoop.getByTestId("provider-status")).toHaveText("Not connected");
  await whoop.getByRole("button", { name: "Connect WHOOP" }).click();
  const consent = page.getByTestId("consent-step");
  await expect(consent.getByRole("heading", { name: "Before you connect WHOOP" })).toBeVisible();
  await expect(consent).toContainText("It doesn't read WHOOP Recovery or Strain scores.");
  await expect(consent).toContainText("Workouts don't count toward your load until you confirm them.");
  await expect(consent).toContainText("If you're under 18, check with a parent or guardian first.");
  await consent.getByRole("button", { name: "Continue to WHOOP" }).click();
  await expect(page).toHaveURL(/\/api\/v1\/fake-providers\/whoop\/authorize\?/);
}

test("connect WHOOP, review its workouts and recovery values, sync now, then disconnect and delete its data", async ({ page }) => {
  await signUpViaApi(page, { display_name: "Whoop Wren", timezone: "UTC" });
  await page.goto("/you/connections");
  await expect(page.getByRole("heading", { level: 2, name: "Connected apps" })).toBeVisible();
  // Garmin is listed with what it reads; whether it is available depends on the server (J3).
  await expect(page.getByTestId("provider-garmin")).toContainText("It doesn't read Body Battery, stress or readiness scores.");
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

  // Disconnect and delete the data that wasn't added to a session.
  await page.getByTestId("provider-whoop").getByRole("button", { name: "Disconnect WHOOP" }).click();
  const step = page.getByTestId("disconnect-step");
  await expect(step.getByRole("radio", { name: "Keep the data already added" })).toBeChecked();
  await expectNoSeriousAxeViolations(page);
  await step.getByRole("radio", { name: /Also delete data from WHOOP/ }).check();
  await step.getByRole("button", { name: "Disconnect WHOOP" }).click();
  await expect(page.getByText("WHOOP is disconnected. Its data that wasn't part of a session was deleted.")).toBeVisible();
  await expect(page.getByTestId("provider-whoop").getByTestId("provider-status")).toHaveText("Not connected");

  await page.goto("/you/connections/workouts");
  await expect(page.getByText("Nothing to review")).toBeVisible();
  await page.goto("/recovery");
  await expect(page.getByText("Nothing imported yet")).toBeVisible();
});

test("denying access at WHOOP comes back with a plain message and nothing connected", async ({ page }) => {
  await signUpViaApi(page, { display_name: "Deny Dara", timezone: "UTC" });
  await startWhoopConsent(page);
  await page.locator("#deny").click();
  await expect(page.getByTestId("connection-notice").getByRole("alert")).toContainText("WHOOP wasn't connected because access wasn't allowed. You can try again any time.");
  await expect(page).toHaveURL(/\/you\/connections$/);
  await expect(page.getByTestId("provider-whoop").getByTestId("provider-status")).toHaveText("Not connected");
  await expectNoAlarmWording(page);
  await expectNoSeriousAxeViolations(page);
});
