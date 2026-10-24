import { render, screen, within } from "@testing-library/react";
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

import { SharingSummaryProvider } from "@/components/sharing/SharingSummaryProvider";
import { getSharingSummary } from "@/lib/api/endpoints";
import { AppHeader } from "./AppHeader";
import { AthleteProvider } from "./AthleteProvider";

describe("AppHeader", () => {
  it("links the athlete's name to the profile and keeps Log out", async () => {
    render(
      <AthleteProvider>
        <AppHeader />
      </AthleteProvider>,
    );
    const name = await screen.findByTestId("athlete-name");
    expect(name).toHaveTextContent("Ana");
    expect(name).toHaveAttribute("href", "/you");
    expect(name.className).toContain("min-h-11");
    expect(screen.getByRole("button", { name: "Log out" })).toBeInTheDocument();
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
