import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));
vi.mock("@/lib/integrations/navigate", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/integrations/navigate")>();
  return { ...actual, goToProvider: vi.fn() };
});

import { deleteRecovery, disconnectConnection, getRecovery, listConnections, startConnection, syncConnection } from "@/lib/api/endpoints";
import {
  connectedMessage,
  CONSENT_MINOR_LINE,
  CONSENT_NOT_COUNTED,
  KEEP_DATA_OPTION,
  PROVIDER_READS,
} from "@/lib/integrations/copy";
import { goToProvider } from "@/lib/integrations/navigate";
import { GATE_TEXT } from "@/lib/auth/copy";
import {
  FIXTURE_AUTHORIZE_URL,
  activeConnection,
  fixtureConnection,
  queueConnectionError,
  resetFixtureState,
  setFixtureBackfillDays,
  setFixtureConnection,
  setFixtureRecoveryMetrics,
  setFixtureSyncIncomplete,
} from "@/test/fixtureEndpoints";
import { rmssdMetric, seededRecoveryMetrics } from "@/test/phase6Fixtures";
import { ConnectDataScreen } from "./ConnectDataScreen";

function renderScreen() {
  return render(
    <main>
      <ConnectDataScreen />
    </main>,
  );
}

async function card(provider: "whoop" | "garmin"): Promise<HTMLElement> {
  return screen.findByTestId(`provider-${provider}`);
}

describe("Connected apps", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/you/connections");
    resetFixtureState();
    vi.mocked(goToProvider).mockClear();
    window.history.replaceState(null, "", "/you/connections");
  });
  afterEach(() => {
    window.history.replaceState(null, "", "/");
  });

  it("lists WHOOP (not connected) and Garmin (not available yet) above the Apple Health import, with what each reads", async () => {
    const { container } = renderScreen();
    const whoop = await card("whoop");
    const garmin = await card("garmin");
    expect(screen.getByRole("heading", { level: 2, name: "Connected apps" })).toBeInTheDocument();
    // Order: connected apps first, then the Apple Health section.
    const headings = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(headings.indexOf("Connected apps")).toBeLessThan(headings.indexOf("Apple Health"));

    expect(within(whoop).getByRole("heading", { name: "WHOOP" })).toBeInTheDocument();
    expect(within(whoop).getByTestId("provider-status")).toHaveTextContent("Not connected");
    // What Zamor keeps is read at the point of connecting (the consent step), not on every card.
    expect(within(whoop).queryByText(PROVIDER_READS.whoop)).toBeNull();
    expect(within(whoop).getByRole("button", { name: "Connect WHOOP" })).toBeInTheDocument();
    expect(within(whoop).queryByRole("button", { name: /Sync now/ })).toBeNull();

    expect(within(garmin).getByTestId("provider-status")).toHaveTextContent("Not available yet");
    expect(within(garmin).queryByText(PROVIDER_READS.garmin)).toBeNull();
    expect(within(garmin).queryByRole("button")).toBeNull();

    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("asks for consent before leaving for WHOOP, then navigates to the consent page", async () => {
    const user = userEvent.setup();
    const { container } = renderScreen();
    await user.click(within(await card("whoop")).getByRole("button", { name: "Connect WHOOP" }));
    const consent = screen.getByTestId("consent-step");
    expect(within(consent).getByRole("heading", { name: "Before you connect WHOOP" })).toHaveFocus();
    expect(within(consent).getByText(PROVIDER_READS.whoop)).toBeInTheDocument();
    expect(within(consent).getByText(CONSENT_NOT_COUNTED)).toBeInTheDocument();
    expect(within(consent).getByText(CONSENT_MINOR_LINE)).toBeInTheDocument();
    expect(startConnection).not.toHaveBeenCalled();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(consent).getByRole("button", { name: "Continue to WHOOP" }));
    await waitFor(() => expect(goToProvider).toHaveBeenCalledWith(FIXTURE_AUTHORIZE_URL));
    expect(startConnection).toHaveBeenCalledWith("whoop");
    expect(screen.getByText("Opening WHOOP…")).toBeInTheDocument();
  });

  it("cancels the consent step without starting anything", async () => {
    const user = userEvent.setup();
    renderScreen();
    await user.click(within(await card("whoop")).getByRole("button", { name: "Connect WHOOP" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByTestId("consent-step")).toBeNull();
    expect(startConnection).not.toHaveBeenCalled();
  });

  it("answers a 403 email_not_verified on start with the confirm-email notice and a resend button", async () => {
    const user = userEvent.setup();
    queueConnectionError("start", 403, "email_not_verified", undefined);
    const { container } = renderScreen();
    await user.click(within(await card("whoop")).getByRole("button", { name: "Connect WHOOP" }));
    await user.click(screen.getByRole("button", { name: "Continue to WHOOP" }));
    const gate = await screen.findByTestId("email-gate");
    expect(gate).toHaveTextContent(GATE_TEXT);
    expect(within(gate).getByRole("button", { name: "Resend email" })).toBeInTheDocument();
    expect(goToProvider).not.toHaveBeenCalled();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it.each([
    [429, "rate_limited", 1800, "You've started connecting several times in the last hour. You can try again in about 30 minutes."],
    [409, "provider_disabled", undefined, "WHOOP isn't available yet."],
    [500, "http_error", undefined, "Couldn't start connecting WHOOP. Please try again."],
  ] as const)("shows a start failure (%s %s) in plain words and stays on the page", async (status, code, retryAfter, message) => {
    const user = userEvent.setup();
    queueConnectionError("start", status, code, retryAfter);
    renderScreen();
    await user.click(within(await card("whoop")).getByRole("button", { name: "Connect WHOOP" }));
    await user.click(screen.getByRole("button", { name: "Continue to WHOOP" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(goToProvider).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Continue to WHOOP" })).toBeEnabled();
  });

  it("shows a connected WHOOP with its dates, and syncs now", async () => {
    const user = userEvent.setup();
    setFixtureConnection("whoop", activeConnection("whoop"));
    const { container } = renderScreen();
    const whoop = await card("whoop");
    expect(within(whoop).getByTestId("provider-status")).toHaveTextContent("Connected");
    expect(within(whoop).getByTestId("provider-dates")).toHaveTextContent("Connected on 1 Oct 2026");
    expect(within(whoop).getByTestId("provider-dates")).toHaveTextContent(/Last updated 11 Oct 2026, \d\d:\d\d/);
    expect(within(whoop).queryByRole("button", { name: /^Connect/ })).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(whoop).getByRole("button", { name: "Sync now WHOOP" }));
    await waitFor(() => expect(within(whoop).getByTestId("provider-result")).toHaveTextContent("WHOOP is up to date: 2 new workouts to review, 3 new heart rate and sleep values."));
    expect(syncConnection).toHaveBeenCalledWith("whoop");
    expect(within(whoop).getByRole("link", { name: /Review 2 workouts/ })).toHaveAttribute("href", "/you/connections/workouts");
    // The list is read again so "Last updated" moves on.
    await waitFor(() => expect(listConnections).toHaveBeenCalledTimes(2));
  });

  it("says only part was fetched when the sync ran out of time", async () => {
    const user = userEvent.setup();
    setFixtureConnection("whoop", activeConnection("whoop"));
    setFixtureSyncIncomplete();
    renderScreen();
    const whoop = await card("whoop");
    await user.click(within(whoop).getByRole("button", { name: "Sync now WHOOP" }));
    await waitFor(() =>
      expect(within(whoop).getByTestId("provider-result")).toHaveTextContent(
        "Fetched part of your WHOOP data: 2 new workouts to review, 3 new heart rate and sleep values. The rest comes in with the next update.",
      ),
    );
    expect(within(whoop).getByTestId("provider-result")).not.toHaveTextContent("up to date");
  });

  it("shows a connected WHOOP that couldn't be reached last time", async () => {
    setFixtureConnection("whoop", activeConnection("whoop", { last_error_code: "provider_unavailable" }));
    renderScreen();
    const whoop = await card("whoop");
    expect(within(whoop).getByTestId("provider-problem")).toHaveTextContent("WHOOP couldn't be reached last time. Zamor will try again, or tap Sync now.");
    expect(within(whoop).getByRole("button", { name: "Sync now WHOOP" })).toBeInTheDocument();
  });

  it("shows a connected WHOOP that hasn't been updated yet", async () => {
    setFixtureConnection("whoop", activeConnection("whoop", { last_sync_at: null }));
    renderScreen();
    expect(within(await card("whoop")).getByTestId("provider-dates")).toHaveTextContent("Not updated yet");
  });

  it.each([
    [503, "provider_unavailable", undefined, "WHOOP isn't answering right now. Please try again later."],
    [429, "rate_limited", 1200, "You've synced several times in the last hour. You can try again in about 20 minutes."],
    [409, "reconnect_required", undefined, "WHOOP needs you to connect again before new data can come in."],
  ] as const)("shows a sync failure (%s %s) in plain words", async (status, code, retryAfter, message) => {
    const user = userEvent.setup();
    setFixtureConnection("whoop", activeConnection("whoop"));
    queueConnectionError("sync", status, code, retryAfter);
    renderScreen();
    await user.click(within(await card("whoop")).getByRole("button", { name: "Sync now WHOOP" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
  });

  it.each([
    ["error", "reauthorize", "Reconnect needed", "WHOOP needs you to connect again before new data can come in."],
    ["revoked", null, "Access ended", "WHOOP ended Zamor's access. Connect again to keep your data coming in."],
  ] as const)("shows status %s with a way to connect again or disconnect", async (status, code, label, problem) => {
    const user = userEvent.setup();
    setFixtureConnection("whoop", activeConnection("whoop", { status, last_error_code: code }));
    const { container } = renderScreen();
    const whoop = await card("whoop");
    expect(within(whoop).getByTestId("provider-status")).toHaveTextContent(label);
    expect(within(whoop).getByTestId("provider-problem")).toHaveTextContent(problem);
    expect(within(whoop).queryByRole("button", { name: /Sync now/ })).toBeNull();
    expect(within(whoop).getByRole("button", { name: "Disconnect WHOOP" })).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(whoop).getByRole("button", { name: "Connect again WHOOP" }));
    expect(screen.getByTestId("consent-step")).toBeInTheDocument();
  });

  it("says Garmin will send the data shortly after Sync now, instead of zero counts", async () => {
    const user = userEvent.setup();
    setFixtureConnection("garmin", activeConnection("garmin"));
    const { container } = renderScreen();
    const garmin = await card("garmin");
    await user.click(within(garmin).getByRole("button", { name: "Sync now Garmin" }));
    await waitFor(() => expect(within(garmin).getByTestId("provider-result")).toHaveTextContent("Garmin will send your data shortly. Check back in a few minutes."));
    expect(syncConnection).toHaveBeenCalledWith("garmin");
    expect(within(garmin).getByTestId("provider-result")).not.toHaveTextContent(/no new|0 /);
    expect(within(garmin).queryByRole("link", { name: /Review/ })).toBeNull();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it.each([
    ["revoked", null, "Access ended", "Garmin access ended. Connect again to keep getting data."],
    ["error", "permissions_missing", "Reconnect needed", "Zamor needs permission to read activities and health data. Allow both in Garmin Connect, or connect again."],
    ["error", "reauthorize", "Reconnect needed", "Garmin needs you to connect again before new data can come in."],
    ["error", "token_unreadable", "Reconnect needed", "Garmin needs you to connect again before new data can come in."],
  ] as const)("shows Garmin status %s (%s) in Garmin's own words", async (status, code, label, problem) => {
    const user = userEvent.setup();
    setFixtureConnection("garmin", activeConnection("garmin", { status, last_error_code: code }));
    const { container } = renderScreen();
    const garmin = await card("garmin");
    expect(within(garmin).getByTestId("provider-status")).toHaveTextContent(label);
    expect(within(garmin).getByTestId("provider-problem")).toHaveTextContent(problem);
    expect(within(garmin).queryByRole("button", { name: /Sync now/ })).toBeNull();
    expect(within(garmin).getByRole("button", { name: "Disconnect Garmin" })).toBeInTheDocument();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(garmin).getByRole("button", { name: "Connect again Garmin" }));
    expect(screen.getByTestId("consent-step")).toHaveTextContent("Before you connect Garmin");
  });

  it("disconnects and keeps the data by default", async () => {
    const user = userEvent.setup();
    setFixtureConnection("whoop", activeConnection("whoop"));
    const { container } = renderScreen();
    const whoop = await card("whoop");
    await user.click(within(whoop).getByRole("button", { name: "Disconnect WHOOP" }));
    const step = screen.getByTestId("disconnect-step");
    expect(within(step).getByRole("heading", { name: "Disconnect WHOOP?" })).toHaveFocus();
    expect(within(step).getByRole("radio", { name: KEEP_DATA_OPTION })).toBeChecked();
    expect(within(step).getByRole("radio", { name: /Also delete WHOOP heart rate and sleep values, and workouts you haven't linked or added/ })).not.toBeChecked();
    expect(within(step).getByRole("group", { name: "What about the data already added?" })).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(step).getByRole("button", { name: "Disconnect WHOOP" }));
    await waitFor(() => expect(disconnectConnection).toHaveBeenCalledWith("whoop", false));
    expect(await within(whoop).findByText("WHOOP is disconnected. The data already added stays.")).toBeInTheDocument();
    await waitFor(() => expect(within(whoop).getByTestId("provider-status")).toHaveTextContent("Not connected"));
    expect(fixtureConnection("whoop").status).toBe("not_connected");
  });

  it("disconnects and deletes the data not added to a session when chosen", async () => {
    const user = userEvent.setup();
    setFixtureConnection("whoop", activeConnection("whoop"));
    renderScreen();
    await user.click(within(await card("whoop")).getByRole("button", { name: "Disconnect WHOOP" }));
    await user.click(screen.getByRole("radio", { name: /Also delete WHOOP heart rate and sleep values/ }));
    await user.click(within(screen.getByTestId("disconnect-step")).getByRole("button", { name: "Disconnect WHOOP" }));
    await waitFor(() => expect(disconnectConnection).toHaveBeenCalledWith("whoop", true));
    expect(await screen.findByText("WHOOP is disconnected. Its heart rate and sleep values and unreviewed workouts were deleted.")).toBeInTheDocument();
  });

  it("cancels or fails a disconnect without losing the connection", async () => {
    const user = userEvent.setup();
    setFixtureConnection("whoop", activeConnection("whoop"));
    renderScreen();
    const whoop = await card("whoop");
    await user.click(within(whoop).getByRole("button", { name: "Disconnect WHOOP" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(disconnectConnection).not.toHaveBeenCalled();

    queueConnectionError("disconnect", 500, "http_error");
    await user.click(within(whoop).getByRole("button", { name: "Disconnect WHOOP" }));
    await user.click(within(screen.getByTestId("disconnect-step")).getByRole("button", { name: "Disconnect WHOOP" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't disconnect WHOOP. Please try again.");
    expect(fixtureConnection("whoop").status).toBe("active");
  });

  it("shows the success message after connecting and cleans the query from the URL", async () => {
    window.history.replaceState(null, "", "/you/connections?connected=whoop");
    setFixtureConnection("whoop", activeConnection("whoop"));
    const { container } = renderScreen();
    const notice = await screen.findByText(connectedMessage("whoop"));
    expect(notice.closest("[role=status]")).not.toBeNull();
    expect(screen.getByTestId("connection-notice")).toHaveFocus();
    expect(window.location.search).toBe("");
    expect(window.location.pathname).toBe("/you/connections");
    expect(await runAxe(container)).toHaveNoViolations();
    await userEvent.setup().click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByText(connectedMessage("whoop"))).toBeNull();
  });

  it("names the API's backfill window in the success message and the consent step", async () => {
    const user = userEvent.setup();
    setFixtureBackfillDays(14);
    window.history.replaceState(null, "", "/you/connections?connected=garmin");
    setFixtureConnection("garmin", activeConnection("garmin"));
    renderScreen();
    expect(await screen.findByText("Garmin is connected. Garmin will send your last 14 days shortly.")).toBeInTheDocument();
    expect(screen.queryByText(/last 30 days/)).toBeNull();
    await user.click(within(await card("whoop")).getByRole("button", { name: "Connect WHOOP" }));
    expect(within(screen.getByTestId("consent-step")).getByText("Zamor adds your last 14 days, then keeps up to date. You can disconnect any time.")).toBeInTheDocument();
  });

  it("clears the Opening spinner when the page comes back from the back/forward cache", async () => {
    const user = userEvent.setup();
    renderScreen();
    await user.click(within(await card("whoop")).getByRole("button", { name: "Connect WHOOP" }));
    await user.click(screen.getByRole("button", { name: "Continue to WHOOP" }));
    await waitFor(() => expect(goToProvider).toHaveBeenCalledWith(FIXTURE_AUTHORIZE_URL));
    expect(screen.getByText("Opening WHOOP…")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();

    // A normal pageshow (first load) changes nothing; a restored one clears the busy state.
    window.dispatchEvent(new Event("pageshow"));
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
    const restored = new Event("pageshow");
    Object.defineProperty(restored, "persisted", { value: true });
    window.dispatchEvent(restored);
    await waitFor(() => expect(screen.getByRole("button", { name: "Cancel" })).toBeEnabled());
    expect(screen.getByRole("button", { name: "Continue to WHOOP" })).toBeEnabled();
    expect(screen.queryByText("Opening WHOOP…")).toBeNull();
  });

  it("deletes one provider's heart rate and sleep values, even when it isn't connected or available", async () => {
    const user = userEvent.setup();
    // RMSSD from WHOOP, also stored from Garmin; WHOOP is not connected and Garmin not available.
    setFixtureRecoveryMetrics([...seededRecoveryMetrics(), rmssdMetric()]);
    const { container } = renderScreen();
    const whoop = await card("whoop");
    const garmin = await card("garmin");
    const deleteWhoop = await within(whoop).findByRole("button", { name: "Delete WHOOP heart rate and sleep values" });
    expect(within(garmin).getByRole("button", { name: "Delete Garmin heart rate and sleep values" })).toBeInTheDocument();
    expect(within(garmin).queryByRole("button", { name: /Connect/ })).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();

    // Cancel first: nothing is deleted.
    await user.click(deleteWhoop);
    await user.click(within(screen.getByTestId("delete-values-step")).getByRole("button", { name: "Cancel" }));
    expect(deleteRecovery).not.toHaveBeenCalled();

    await user.click(within(whoop).getByRole("button", { name: "Delete WHOOP heart rate and sleep values" }));
    const step = screen.getByTestId("delete-values-step");
    expect(within(step).getByRole("heading", { name: "Delete WHOOP heart rate and sleep values?" })).toHaveFocus();
    expect(step).toHaveTextContent("Workouts and sessions stay. This can't be undone.");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(step).getByRole("button", { name: "Yes, delete them" }));
    await waitFor(() => expect(deleteRecovery).toHaveBeenCalledWith("whoop"));
    expect(await within(whoop).findByText("Deleted your WHOOP heart rate and sleep values.")).toBeInTheDocument();
    expect(within(whoop).getByTestId("provider-result")).toHaveFocus();
    await waitFor(() => expect(within(whoop).queryByRole("button", { name: /Delete WHOOP/ })).toBeNull());
    // Apple Health's own values are untouched; WHOOP still shows its Connect button.
    expect(within(whoop).getByRole("button", { name: "Connect WHOOP" })).toBeInTheDocument();
  });

  it("shows no delete action for a provider without stored values", async () => {
    renderScreen();
    const whoop = await card("whoop");
    await waitFor(() => expect(getRecovery).toHaveBeenCalled());
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(within(whoop).queryByRole("button", { name: /Delete WHOOP/ })).toBeNull();
    expect(within(await card("garmin")).queryByRole("button")).toBeNull();
  });

  it("shows a plain error when deleting a provider's values fails", async () => {
    const user = userEvent.setup();
    setFixtureRecoveryMetrics([rmssdMetric()]);
    vi.mocked(deleteRecovery).mockRejectedValueOnce(new Error("boom"));
    renderScreen();
    const whoop = await card("whoop");
    await user.click(await within(whoop).findByRole("button", { name: "Delete WHOOP heart rate and sleep values" }));
    await user.click(screen.getByRole("button", { name: "Yes, delete them" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't delete the WHOOP values. Please try again.");
    expect(within(whoop).getByRole("button", { name: "Yes, delete them" })).toBeEnabled();
  });

  it.each([
    ["access_denied", "WHOOP wasn't connected because access wasn't allowed. You can try again any time."],
    ["account_in_use", "This WHOOP account is already connected to another Zamor account. Disconnect it there first."],
    ["provider_unavailable", "WHOOP isn't answering right now. Nothing was connected. Please try again later."],
  ])("shows the callback error %s in plain words and cleans the query", async (code, message) => {
    window.history.replaceState(null, "", `/you/connections?error=${code}&provider=whoop`);
    renderScreen();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(message);
    expect(window.location.search).toBe("");
  });

  it("offers a retry when the list can't be fetched", async () => {
    const user = userEvent.setup();
    queueConnectionError("list", 500, "http_error");
    renderScreen();
    expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong. Please try again.");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await card("whoop")).toBeInTheDocument();
  });

  it("keeps every tap target at least 44px tall (min-h-11 buttons)", async () => {
    setFixtureConnection("whoop", activeConnection("whoop"));
    renderScreen();
    const whoop = await card("whoop");
    for (const button of within(whoop).getAllByRole("button")) expect(button.className).toMatch(/min-h-11/);
  });
});
