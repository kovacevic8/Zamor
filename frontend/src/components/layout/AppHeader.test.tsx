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
      handedness: "right",
      timezone: "UTC",
      units: "metric",
    },
  }),
}));

import { SharingSummaryProvider } from "@/components/sharing/SharingSummaryProvider";
import { getSharingSummary } from "@/lib/api/endpoints";
import { runAxe } from "@/test/axe";
import { ACCOUNT_MENU_LABEL, LOG_OUT_LABEL } from "./AccountMenu";
import { AppHeader } from "./AppHeader";
import { AthleteProvider } from "./AthleteProvider";

describe("AppHeader", () => {
  it("has an account menu: initial avatar, then the name, You, Your data and Log out, from mouse or keyboard", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <AthleteProvider>
        <AppHeader />
      </AthleteProvider>,
    );
    const button = await screen.findByRole("button", { name: ACCOUNT_MENU_LABEL });
    expect(button).toHaveTextContent("A");
    expect(button).toHaveAttribute("aria-haspopup", "menu");
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(button.className).toContain("min-h-11");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();

    // Click: opens with focus on the first item; the name sits above the items.
    await user.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    const menu = screen.getByRole("menu");
    expect(screen.getByTestId("athlete-name")).toHaveTextContent("Ana");
    expect(screen.getByTestId("athlete-name")).toBeVisible();
    const items = within(menu).getAllByRole("menuitem");
    expect(items.map((item) => item.textContent)).toEqual(["You", "Your data", LOG_OUT_LABEL]);
    expect(items[0]).toHaveAttribute("href", "/you");
    expect(items[1]).toHaveAttribute("href", "/you/data");
    for (const item of items) expect(item.className).toContain("min-h-11");
    expect(items[0]).toHaveFocus();
    expect(await runAxe(container)).toHaveNoViolations();

    // Arrow keys move and wrap; Escape closes and returns focus to the button.
    await user.keyboard("{ArrowDown}");
    expect(items[1]).toHaveFocus();
    await user.keyboard("{ArrowUp}{ArrowUp}");
    expect(items[2]).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(button).toHaveFocus();

    // Keyboard open: ArrowUp lands on the last item (Log out), which logs out.
    await user.keyboard("{ArrowUp}");
    expect(within(screen.getByRole("menu")).getByRole("menuitem", { name: LOG_OUT_LABEL })).toHaveFocus();
    await user.keyboard("{Enter}");
    await vi.waitFor(() => expect(navigationMock.useRouter().replace).toHaveBeenCalledWith("/login"));
  });

  it("closes the account menu on a click outside", async () => {
    const user = userEvent.setup();
    render(
      <AthleteProvider>
        <AppHeader />
        <p>Outside</p>
      </AthleteProvider>,
    );
    await user.click(await screen.findByRole("button", { name: ACCOUNT_MENU_LABEL }));
    expect(screen.getByRole("menu")).toBeInTheDocument();
    await user.click(screen.getByText("Outside"));
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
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
