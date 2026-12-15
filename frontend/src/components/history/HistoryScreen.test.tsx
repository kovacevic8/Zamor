import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { SessionSummary } from "@/lib/api/types";

const listSessions = vi.fn();
const replace = vi.fn();
// Stable like Next's real router: a new object per render would re-run the fetch effect.
const router = { replace, push: vi.fn(), refresh: vi.fn() };

vi.mock("@/lib/api/endpoints", () => ({
  DEFAULT_PAGE_SIZE: 20,
  listSessions: (...args: unknown[]) => listSessions(...args),
  logout: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => "/history",
}));

import { HistoryScreen, LAST_WEEK_LABEL, groupSessionsByWeek } from "./HistoryScreen";

function summary(index: number): SessionSummary {
  return {
    id: `session-${String(index)}`,
    session_date: "2026-09-28",
    sport: "tennis",
    duration_min: index === 0 ? 45 : null,
    session_rpe: null,
    surface: null,
    activity_count: index + 1,
    match_count: 0,
    overall_confidence: 0.4,
    source: "reported",
    created_at: "2026-09-28T10:00:00Z",
    wearable_linked: false,
  };
}

describe("HistoryScreen", () => {
  beforeEach(() => {
    listSessions.mockReset();
    replace.mockReset();
  });

  it("renders items with date, sport, duration and activity count, and loads the next page", async () => {
    const user = userEvent.setup();
    const firstPage = Array.from({ length: 20 }, (_, i) => summary(i));
    listSessions
      .mockResolvedValueOnce({ items: firstPage, total: 21, limit: 20, offset: 0 })
      .mockResolvedValueOnce({ items: [summary(20)], total: 21, limit: 20, offset: 20 });

    render(<HistoryScreen />);

    const first = await screen.findByRole("link", { name: /45 min, 1 activity/ });
    expect(first).toHaveAttribute("href", "/sessions/session-0");
    expect(first).toHaveTextContent("Tennis");
    expect(first).toHaveTextContent("45 min");
    expect(screen.getByRole("link", { name: /duration not set, 2 activities/ })).toBeInTheDocument();
    expect(screen.getByText("Showing 20 of 21")).toBeInTheDocument();
    expect(listSessions).toHaveBeenCalledWith(20, 0);

    await user.click(screen.getByRole("button", { name: "Show more" }));

    expect(listSessions).toHaveBeenLastCalledWith(20, 20);
    expect(await screen.findByText("Showing 21 of 21")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show more" })).not.toBeInTheDocument();
  });

  it("shows the empty state with a link to /today", async () => {
    listSessions.mockResolvedValueOnce({ items: [], total: 0, limit: 20, offset: 0 });

    render(<HistoryScreen />);

    expect(await screen.findByText("No sessions yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Log a session" })).toHaveAttribute("href", "/today");
  });

  it("shows an error with a retry button", async () => {
    const { ApiError } = await import("@/lib/api/client");
    listSessions
      .mockRejectedValueOnce(new ApiError({ status: 0, code: "network_error", message: "Couldn't reach AthleteOS." }))
      .mockResolvedValueOnce({ items: [], total: 0, limit: 20, offset: 0 });
    const user = userEvent.setup();

    render(<HistoryScreen />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't reach AthleteOS.");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No sessions yet")).toBeInTheDocument();
  });

  it("redirects to /login on 401", async () => {
    const { ApiError } = await import("@/lib/api/client");
    listSessions.mockRejectedValueOnce(
      new ApiError({ status: 401, code: "not_authenticated", message: "Please log in to continue." }),
    );

    render(<HistoryScreen />);

    await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/login?next=%2Fhistory"));
  });
});

describe("groupSessionsByWeek", () => {
  const on = (date: string, index: number): SessionSummary => ({ ...summary(index), session_date: date });

  it("lists sessions under This week, Last week, or the week's own range, keeping their order", () => {
    // Wednesday 2 Dec 2026: this week starts Mon 30 Nov, last week Mon 23 Nov.
    const now = new Date(2026, 11, 2);
    const groups = groupSessionsByWeek([on("2026-12-01", 0), on("2026-11-30", 1), on("2026-11-29", 2), on("2026-11-10", 3)], now);
    expect(groups.map((group) => group.label)).toEqual(["This week", LAST_WEEK_LABEL, expect.stringContaining("2026")]);
    expect(groups.map((group) => group.items.map((item) => item.id))).toEqual([["session-0", "session-1"], ["session-2"], ["session-3"]]);
    expect(groups.map((group) => group.start)).toEqual(["2026-11-30", "2026-11-23", "2026-11-09"]);
  });

  it("returns nothing for an empty list", () => {
    expect(groupSessionsByWeek([], new Date(2026, 11, 2))).toEqual([]);
  });
});
