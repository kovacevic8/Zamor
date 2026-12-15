import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { navigationMock } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  me: async () => ({
    user: { id: "u1", email: "ana@example.com", created_at: "2026-01-01T00:00:00Z" },
    athlete: {
      id: "a1",
      display_name: "Ana",
      date_of_birth: "1995-05-05",
      is_minor: false,
      primary_sport: "tennis",
      secondary_sports: [],
      handedness: "right",
      timezone: "UTC",
      units: "metric",
      capabilities: { matches: true, tournaments: true, equipment: true, surface: true, serve_counts: true, asymmetry: true },
    },
  }),
}));

import { LogDock } from "@/components/log/LogDock";
import { LogDockProvider } from "@/components/log/LogDockProvider";
import { SharingSummaryProvider } from "@/components/sharing/SharingSummaryProvider";
import { getSharingSummary, logout } from "@/lib/api/endpoints";
import { AppHeader } from "./AppHeader";
import { AthleteProvider } from "./AthleteProvider";

describe("AppHeader", () => {
  it("keeps the name, the profile link and Log out behind the profile button, reachable by keyboard", async () => {
    const user = userEvent.setup();
    render(
      <AthleteProvider>
        <AppHeader />
      </AthleteProvider>,
    );
    expect(await screen.findByTestId("athlete-name")).toHaveTextContent("Ana");
    // A real button that says what it opens; closed, the menu's controls are not exposed.
    const profile = screen.getByRole("button", { name: "Profile menu" });
    expect(profile).toHaveAccessibleDescription("Ana");
    expect(profile).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("button", { name: "Log out" })).not.toBeInTheDocument();

    // Keyboard: focus the button, Enter opens; the profile link and Log out follow in the tab order.
    profile.focus();
    await user.keyboard("{Enter}");
    expect(profile).toHaveAttribute("aria-expanded", "true");
    const link = screen.getByTestId("profile-link");
    expect(link).toHaveTextContent("Ana");
    expect(link).toHaveAttribute("href", "/you");
    expect(link.className).toContain("min-h-11");
    const logOut = screen.getByRole("button", { name: "Log out" });
    expect(logOut.className).toContain("min-h-11");
    await user.tab();
    expect(link).toHaveFocus();
    // "How Zamor works" (the Science page) sits between the profile link and Log out.
    await user.tab();
    const science = screen.getByTestId("profile-science-link");
    expect(science).toHaveFocus();
    expect(science).toHaveTextContent("How Zamor works");
    expect(science).toHaveAttribute("href", "/science");
    await user.tab();
    expect(logOut).toHaveFocus();

    // Escape closes it and returns focus to the button.
    await user.keyboard("{Escape}");
    expect(profile).toHaveAttribute("aria-expanded", "false");
    expect(profile).toHaveFocus();
    expect(screen.queryByRole("button", { name: "Log out" })).not.toBeInTheDocument();
  });

  it("logs out from the profile menu and links to Ask Zamor", async () => {
    const user = userEvent.setup();
    render(
      <AthleteProvider>
        <AppHeader />
      </AthleteProvider>,
    );
    await screen.findByTestId("athlete-name");
    expect(screen.getByRole("link", { name: "Ask Zamor" })).toHaveAttribute("href", "/ask");
    // From lg the top bar carries the way to log (same target as the tab bar's +); hidden on phones.
    // 2026-12-04: a button that opens the log dock (it was a link to /today#log).
    const log = screen.getByRole("button", { name: "Log a session" });
    expect(log.tagName).toBe("BUTTON");
    expect(log).toHaveAttribute("aria-haspopup", "dialog");
    expect(screen.queryByRole("link", { name: "Log a session" })).toBeNull();
    expect(log).toHaveClass("hidden", "lg:inline-flex");
    await user.click(screen.getByTestId("profile-button"));
    await user.click(screen.getByRole("button", { name: "Log out" }));
    expect(logout).toHaveBeenCalledTimes(1);
  });

  it("opens the log dock from the top bar's 'Log a session' button, greeting the athlete by name", async () => {
    const user = userEvent.setup();
    render(
      <AthleteProvider>
        <LogDockProvider>
          <AppHeader />
          <LogDock />
        </LogDockProvider>
      </AthleteProvider>,
    );
    await screen.findByTestId("athlete-name");
    const log = screen.getByTestId("header-log");
    expect(log).toHaveAttribute("aria-expanded", "false");
    await user.click(log);
    const dialog = screen.getByRole("dialog", { name: "Log a session" });
    expect(dialog).toBeVisible();
    expect(log).toHaveAttribute("aria-expanded", "true");
    expect(log).toHaveAttribute("aria-controls", dialog.id);
    expect(screen.getByRole("textbox", { name: "What did you do today?" })).toHaveFocus();
    expect(within(dialog).getByRole("heading", { level: 2, name: "What did you do today, Ana?" })).toBeInTheDocument();
  });

  it("says who the athlete shares with when anything is shared, and nothing otherwise", async () => {
    vi.mocked(getSharingSummary).mockResolvedValueOnce({ shared_with_count: 2, pending_guardian_count: 0, needs_review_count: 0, pending_acceptance_count: 0 });
    const { unmount } = render(
      <AthleteProvider>
        <SharingSummaryProvider>
          <AppHeader />
        </SharingSummaryProvider>
      </AthleteProvider>,
    );
    const indicator = await screen.findByTestId("shared-with-indicator");
    expect(indicator).toHaveTextContent("Shared with 2 people");
    expect(indicator).toHaveAttribute("href", "/you/sharing");
    expect(indicator.className).toContain("min-h-11");
    unmount();

    vi.mocked(getSharingSummary).mockResolvedValueOnce({ shared_with_count: 0, pending_guardian_count: 1, needs_review_count: 0, pending_acceptance_count: 0 });
    render(
      <AthleteProvider>
        <SharingSummaryProvider>
          <AppHeader />
        </SharingSummaryProvider>
      </AthleteProvider>,
    );
    await screen.findByTestId("athlete-name");
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(screen.queryByTestId("shared-with-indicator")).toBeNull();
  });

  it("counts only accepted sharing and shows invitations waiting to be accepted apart", async () => {
    vi.mocked(getSharingSummary).mockResolvedValueOnce({ shared_with_count: 1, pending_guardian_count: 0, needs_review_count: 0, pending_acceptance_count: 2 });
    const { unmount } = render(
      <AthleteProvider>
        <SharingSummaryProvider>
          <AppHeader />
        </SharingSummaryProvider>
      </AthleteProvider>,
    );
    const indicator = await screen.findByTestId("shared-with-indicator");
    expect(within(indicator).getByTestId("shared-with-count")).toHaveTextContent("Shared with 1 person");
    expect(within(indicator).getByTestId("shared-with-waiting")).toHaveTextContent("2 waiting to accept");
    unmount();

    // Only invitations, nothing accepted yet: no "Shared with" count at all.
    vi.mocked(getSharingSummary).mockResolvedValueOnce({ shared_with_count: 0, pending_guardian_count: 0, needs_review_count: 0, pending_acceptance_count: 1 });
    render(
      <AthleteProvider>
        <SharingSummaryProvider>
          <AppHeader />
        </SharingSummaryProvider>
      </AthleteProvider>,
    );
    const only = await screen.findByTestId("shared-with-indicator");
    expect(only).toHaveTextContent("1 waiting to accept");
    expect(only).not.toHaveTextContent("Shared with");
  });
});
