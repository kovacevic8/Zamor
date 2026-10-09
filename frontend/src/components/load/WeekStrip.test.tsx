import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { WEEKLY_LOAD_FIXTURE } from "@/lib/load/fixtures";
import { NOT_LOGGED_MARK, WeekStrip, describeDay } from "./WeekStrip";

describe("WeekStrip", () => {
  it("shows one column per day with the number as text", () => {
    render(<WeekStrip days={WEEKLY_LOAD_FIXTURE.days} selectedDate={null} onSelect={vi.fn()} />);

    const values = screen.getAllByTestId("day-value").map((el) => el.textContent);
    expect(values).toEqual(["360", NOT_LOGGED_MARK, "630", NOT_LOGGED_MARK, NOT_LOGGED_MARK, "375", NOT_LOGGED_MARK]);
    expect(screen.getAllByRole("button")).toHaveLength(7);
    expect(screen.getByText("Mon")).toBeInTheDocument();
    expect(screen.getByText(/means nothing was logged that day/)).toBeInTheDocument();
  });

  it("describes each day for assistive tech, including not-logged days", () => {
    render(<WeekStrip days={WEEKLY_LOAD_FIXTURE.days} selectedDate={null} onSelect={vi.fn()} />);

    expect(screen.getByRole("button", { name: "Mon 5 Oct: 360 AU estimated, 1 session" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tue 6 Oct: not logged" })).toBeInTheDocument();
    expect(describeDay({ date: "2026-10-07", session_rpe_load: 630, sessions: 2, logged: true })).toBe(
      "Wed 7 Oct: 630 AU estimated, 2 sessions",
    );
  });

  it("marks the selected day and reports taps", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(<WeekStrip days={WEEKLY_LOAD_FIXTURE.days} selectedDate="2026-10-07" onSelect={onSelect} />);

    expect(screen.getByRole("button", { name: /^Wed 7 Oct/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: /^Mon 5 Oct/ })).toHaveAttribute("aria-pressed", "false");

    await user.click(screen.getByRole("button", { name: /^Sat 10 Oct/ }));
    expect(onSelect).toHaveBeenCalledWith("2026-10-10");
  });
});
