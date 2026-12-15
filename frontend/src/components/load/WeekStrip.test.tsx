import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { NOT_LOGGED_MARK, WeekStrip, describeDay } from "./WeekStrip";

describe("WeekStrip", () => {
  it("shows one column per day with the number as text", () => {
    render(<WeekStrip days={WEEKLY_LOAD_FIXTURE.days} selectedDate={null} onSelect={vi.fn()} />);

    const values = screen.getAllByTestId("day-value").map((el) => el.textContent);
    // A logged day's number carries its unit (review 2.1).
    expect(values).toEqual(["360 AU", NOT_LOGGED_MARK, "630 AU", NOT_LOGGED_MARK, NOT_LOGGED_MARK, "375 AU", NOT_LOGGED_MARK]);
    expect(screen.getAllByRole("button").filter((button) => !button.hasAttribute("data-load-info"))).toHaveLength(7);
    expect(screen.getByText("Mon")).toBeInTheDocument();
    // The unit and the dash as short labels, not a sentence (2026-12-03).
    expect(screen.getByTestId("week-strip-legend")).toHaveTextContent("AU per day– Nothing logged");
    expect(screen.queryByText(/means nothing was logged that day/)).not.toBeInTheDocument();
  });

  it("puts a value axis in AU beside the bars and draws the bars against its top (review 2.1)", () => {
    const { container } = render(<WeekStrip days={WEEKLY_LOAD_FIXTURE.days} selectedDate={null} onSelect={vi.fn()} />);
    // Largest day 630 AU: ticks 0, 250, 500, 750.
    const axis = screen.getByTestId("value-axis");
    expect([...axis.querySelectorAll("[data-tick]")].map((tick) => tick.textContent)).toEqual(["0", "250", "500", "750"]);
    expect(axis.closest("[aria-hidden='true']")).not.toBeNull();
    const bars = [...container.querySelectorAll<HTMLElement>("ol .rounded-t")].map((bar) => bar.style.height);
    expect(bars).toEqual(["48%", "84%", "50%"]);
    // The accessible text still states every value.
    expect(screen.getByRole("button", { name: "Wed 7 Oct: 630 AU, 1 session" })).toBeInTheDocument();
  });

  it("has no axis for a week without load", () => {
    const empty = WEEKLY_LOAD_FIXTURE.days.map((entry) => ({ ...entry, session_rpe_load: 0, sessions: 0, logged: false }));
    render(<WeekStrip days={empty} selectedDate={null} onSelect={vi.fn()} />);
    expect(screen.queryByTestId("value-axis")).not.toBeInTheDocument();
  });

  it("describes each day for assistive tech, including not-logged days", () => {
    render(<WeekStrip days={WEEKLY_LOAD_FIXTURE.days} selectedDate={null} onSelect={vi.fn()} />);

    expect(screen.getByRole("button", { name: "Mon 5 Oct: 360 AU, 1 session" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tue 6 Oct: not logged" })).toBeInTheDocument();
    expect(describeDay({ date: "2026-10-07", session_rpe_load: 630, sessions: 2, logged: true })).toBe(
      "Wed 7 Oct: 630 AU, 2 sessions",
    );
  });

  it("names rest days, days not logged and days still to come when the API says which (2026-12-02)", () => {
    const states = ["logged", "rest", "logged", "not_logged", "upcoming", "logged", "upcoming"] as const;
    const days = WEEKLY_LOAD_FIXTURE.days.map((entry, index) => ({ ...entry, state: states[index] }));
    render(<WeekStrip days={days} selectedDate={null} onSelect={vi.fn()} />);

    expect(screen.getByRole("button", { name: "Tue 6 Oct: rest day" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Thu 8 Oct: not logged" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Fri 9 Oct: still to come" })).toBeInTheDocument();
    const values = screen.getAllByTestId("day-value").map((el) => el.textContent);
    expect(values).toEqual(["360 AU", "Rest", "630 AU", NOT_LOGGED_MARK, "·", "375 AU", "·"]);
    expect(screen.getByTestId("week-strip-legend")).toHaveTextContent("AU per day– Not logged· Still to come");
    expect(screen.queryByText(/Rest = rest day/)).not.toBeInTheDocument();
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
