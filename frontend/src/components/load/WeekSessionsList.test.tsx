import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { WEEKLY_SESSIONS_FIXTURE } from "@/test/loadFixtures";
import { NOT_COUNTED_LABEL, WEEK_SESSIONS_HEADING, WeekSessionsList } from "./WeekSessionsList";

describe("WeekSessionsList", () => {
  it("lists each session with its session load and source, linking to the detail", () => {
    render(<WeekSessionsList sessions={WEEKLY_SESSIONS_FIXTURE.map((s, i) => (i === 1 ? { ...s, stale: true } : s))} />);
    const list = screen.getByRole("list", { name: WEEK_SESSIONS_HEADING });
    const links = within(list).getAllByRole("link");
    expect(links).toHaveLength(3);
    expect(links[0]).toHaveTextContent("Mon 5 Oct · Tennis");
    expect(links[0]).toHaveTextContent("360 AU");
    // No confidence dots: the session reference's confidence describes its body-region
    // estimate, not the session load printed here (docs/research/app-data-audit.md A6).
    expect(links[0]).not.toHaveTextContent(/confidence/i);
    expect(links[0]).toHaveTextContent("Reported by you");
    expect(links[0]).toHaveAttribute("href", "/sessions/0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a01");
    expect(links[1]).toHaveTextContent("older rule set");
    expect(links[1]).toHaveTextContent("1 not matched");
    expect(links[2]).toHaveTextContent("Sat 10 Oct · Strength");
  });

  it("says 'Not counted' for a session without an effort rating or a duration", () => {
    render(<WeekSessionsList sessions={[{ ...WEEKLY_SESSIONS_FIXTURE[0]!, session_rpe_load: null }]} />);
    const link = within(screen.getByRole("list", { name: WEEK_SESSIONS_HEADING })).getByRole("link");
    expect(link).toHaveTextContent(NOT_COUNTED_LABEL);
    expect(link).not.toHaveTextContent("Not available");
  });

  it("has an empty state", () => {
    render(<WeekSessionsList sessions={[]} />);
    expect(screen.getByText("Nothing logged this week.")).toBeInTheDocument();
  });
});
