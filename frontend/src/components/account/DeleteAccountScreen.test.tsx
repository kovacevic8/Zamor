import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { ApiError } from "@/lib/api/client";
import { deleteAccount, logout } from "@/lib/api/endpoints";
import { MINOR_LINE } from "@/lib/account/copy";
import { FIXTURE_ACCOUNT_PASSWORD, isFixtureAccountDeleted, resetFixtureState, setFixtureMinor } from "@/test/fixtureEndpoints";
import { DeleteAccountScreen } from "./DeleteAccountScreen";

async function renderDelete() {
  const utils = render(
    <AthleteProvider>
      <main>
        <DeleteAccountScreen />
      </main>
    </AthleteProvider>,
  );
  await screen.findByLabelText("Your password");
  return utils;
}

async function fillAndContinue(user: ReturnType<typeof userEvent.setup>, password = FIXTURE_ACCOUNT_PASSWORD) {
  await user.type(screen.getByLabelText("Your password"), password);
  await user.type(screen.getByLabelText("Type DELETE to confirm"), "DELETE");
  await user.click(screen.getByRole("button", { name: "Continue" }));
}

describe("DeleteAccountScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/you/data/delete");
    resetFixtureState();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.mocked(deleteAccount).mockReset();
    resetFixtureState();
  });

  it("explains what goes, offers the export first and has no banned wording or axe violations", async () => {
    const { container } = await renderDelete();
    expect(screen.getByRole("heading", { level: 1, name: "Delete your account" })).toBeInTheDocument();
    const goes = within(screen.getByTestId("delete-what-goes")).getAllByRole("listitem");
    expect(goes).toHaveLength(9);
    expect(goes[0]).toHaveTextContent(/^Everything you've logged/);
    expect(goes[1]).toHaveTextContent("Imported from Apple Health, WHOOP or Garmin: workouts, resting heart rate, heart rate variability and sleep.");
    expect(goes[2]).toHaveTextContent(/Ask Zamor setting/);
    expect(screen.getByText(/straight away and can't be undone/)).toBeInTheDocument();
    expect(screen.getByTestId("delete-backups-line")).toHaveTextContent("Backup copies are removed within 14 days.");
    expect(screen.getByRole("link", { name: "Download your data first" })).toHaveAttribute("href", "/you/data#export");
    // What stays is still on the screen before the destructive action; the helper sentences are gone.
    expect(screen.getByText(/^Stays, without your name:/)).toBeInTheDocument();
    expect(screen.queryByText(/Want a copy first\?/)).toBeNull();
    expect(screen.queryByText(/We ask so we know it's really you/)).toBeNull();
    expect(screen.queryByText(MINOR_LINE)).toBeNull();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("keeps Continue disabled until DELETE is typed exactly", async () => {
    const user = userEvent.setup();
    await renderDelete();
    const button = screen.getByRole("button", { name: "Continue" });
    const confirm = screen.getByLabelText("Type DELETE to confirm");
    expect(button).toBeDisabled();
    for (const text of ["delete", "DELET", "DELETE ", " DELETE", "Delete"]) {
      await user.clear(confirm);
      await user.type(confirm, text);
      expect(button).toBeDisabled();
    }
    await user.clear(confirm);
    await user.type(confirm, "DELETE");
    expect(button).toBeEnabled();
  });

  it("asks for the password before the final step", async () => {
    const user = userEvent.setup();
    await renderDelete();
    await user.type(screen.getByLabelText("Type DELETE to confirm"), "DELETE");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    const password = screen.getByLabelText("Your password");
    expect(password).toHaveAccessibleDescription(/Enter your password\./);
    expect(password).toHaveFocus();
    expect(deleteAccount).not.toHaveBeenCalled();
  });

  it("deletes after the final confirm and lands on the landing page with the notice flag", async () => {
    const user = userEvent.setup();
    const { container } = await renderDelete();
    await fillAndContinue(user);
    const final = screen.getByTestId("delete-final");
    expect(within(final).getByRole("heading", { name: "Delete your account now?" })).toHaveFocus();
    expect(final).toHaveTextContent("Backup copies are removed within 14 days.");
    expect(deleteAccount).not.toHaveBeenCalled();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(final).getByRole("button", { name: "Yes, delete my account" }));
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/?account=deleted"));
    expect(deleteAccount).toHaveBeenCalledWith({ password: FIXTURE_ACCOUNT_PASSWORD, confirm: "DELETE" });
    expect(isFixtureAccountDeleted()).toBe(true);
    expect(router.refresh).toHaveBeenCalled();
  });

  it("can go back from the final step without deleting", async () => {
    const user = userEvent.setup();
    await renderDelete();
    await fillAndContinue(user);
    await user.click(screen.getByRole("button", { name: "No, go back" }));
    expect(screen.getByRole("button", { name: "Continue" })).toHaveFocus();
    expect(deleteAccount).not.toHaveBeenCalled();
    expect(isFixtureAccountDeleted()).toBe(false);
  });

  it("shows a wrong password inline and never treats it as logged out", async () => {
    const user = userEvent.setup();
    await renderDelete();
    await fillAndContinue(user, "not the password");
    await user.click(screen.getByRole("button", { name: "Yes, delete my account" }));
    const password = await screen.findByLabelText("Your password");
    await waitFor(() => expect(password).toHaveFocus());
    expect(password).toHaveAccessibleDescription(/Password is incorrect\./);
    expect(password).toHaveAttribute("aria-invalid", "true");
    expect(router.replace).not.toHaveBeenCalled();
    expect(logout).not.toHaveBeenCalled();
    expect(isFixtureAccountDeleted()).toBe(false);
  });

  it("announces the rate limit with the wait and keeps the athlete here", async () => {
    vi.mocked(deleteAccount).mockRejectedValueOnce(new ApiError({ status: 429, code: "rate_limited", message: "x", retryAfter: 900 }));
    const user = userEvent.setup();
    await renderDelete();
    await fillAndContinue(user);
    await user.click(screen.getByRole("button", { name: "Yes, delete my account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many password tries. Nothing was deleted. You can try again in about 15 minutes.");
    expect(screen.getByRole("button", { name: "Continue" })).toHaveFocus();
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("goes to login when the session itself has ended", async () => {
    vi.mocked(deleteAccount).mockRejectedValueOnce(new ApiError({ status: 401, code: "not_authenticated", message: "x" }));
    const user = userEvent.setup();
    await renderDelete();
    await fillAndContinue(user);
    await user.click(screen.getByRole("button", { name: "Yes, delete my account" }));
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fyou%2Fdata%2Fdelete"));
  });

  it("shows a general error for other failures", async () => {
    vi.mocked(deleteAccount).mockRejectedValueOnce(new ApiError({ status: 500, code: "http_error", message: "x" }));
    const user = userEvent.setup();
    await renderDelete();
    await fillAndContinue(user);
    await user.click(screen.getByRole("button", { name: "Yes, delete my account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't delete your account. Nothing was deleted. Please try again.");
  });

  it("gives minors the same flow with the parent or guardian line", async () => {
    setFixtureMinor(true);
    const user = userEvent.setup();
    const { container } = await renderDelete();
    expect(await screen.findByText(MINOR_LINE)).toBeInTheDocument();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    await fillAndContinue(user);
    await user.click(screen.getByRole("button", { name: "Yes, delete my account" }));
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/?account=deleted"));
  });
});
