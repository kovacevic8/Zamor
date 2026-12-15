import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { EMPTY_WEEKLY_LOAD_FIXTURE, WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { withoutFields } from "@/test/muscleGroups";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import type { WeeklySummary } from "@/lib/api/types";
import { NO_COMPARISON_MESSAGE, WeekSummary, settlingNote, settlingOf, daysOfData } from "./WeekSummary";

/** The fixture week as an API older than engine 0.8.0 sent it: no `ewma_days_fed`, no `ewma_settling_days`. */
function withoutSettlingFields(week: WeeklySummary): WeeklySummary {
  return withoutFields(week, "ewma_days_fed", "ewma_settling_days");
}

/** A date after the fixture week (2026-10-05 to 2026-10-11): the week is complete. */
const LATER = "2026-12-02";

describe("WeekSummary", () => {
  it("shows the total, completeness, comparisons, averages and sport mix", () => {
    render(<WeekSummary week={WEEKLY_LOAD_FIXTURE} onExplain={vi.fn()} inProgress={false} today={LATER} />);

    expect(screen.getByText("Weekly total")).toBeInTheDocument();
    expect(screen.getAllByTestId("load-stat-value")[0]).toHaveTextContent("1,365 AU");
    expect(screen.getByText("3 of 7 days logged")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "3");

    expect(screen.getByText("About 40% above your previous week.")).toBeInTheDocument();
    expect(screen.getByText("About 20% below your average of the last 4 weeks.")).toBeInTheDocument();

    // Monotony and strain are no longer shown (2026-12-02, evidence file sections 1 and 4).
    expect(screen.queryByText("Monotony")).not.toBeInTheDocument();
    expect(screen.queryByText("Strain")).not.toBeInTheDocument();
    expect(screen.queryByText("How the week was spread")).not.toBeInTheDocument();
    expect(screen.getByText("Rolling daily average (7 days)")).toBeInTheDocument();
    expect(screen.getByText("Rolling daily average (28 days)")).toBeInTheDocument();
    const values = screen.getAllByTestId("load-stat-value").map((el) => el.textContent);
    expect(values).toEqual(["1,365 AU", "249 AU", "182 AU"]);

    // Every week-level number carries its source; none shows the week's confidence, which
    // describes the body-region estimates (docs/research/app-data-audit.md A6).
    const stats = screen.getAllByTestId("load-stat");
    expect(stats).toHaveLength(3);
    for (const stat of stats) {
      expect(within(stat).getByText("Reported by you")).toBeInTheDocument();
      expect(stat).not.toHaveTextContent(/confidence/i);
    }

    const bySport = screen.getByRole("heading", { name: "By sport" }).parentElement!;
    expect(within(bySport).getByText("Tennis")).toBeInTheDocument();
    expect(within(bySport).getByText("990 AU · 73%")).toBeInTheDocument();
    expect(within(bySport).getByText("Strength")).toBeInTheDocument();
    expect(within(bySport).getByText("375 AU · 27%")).toBeInTheDocument();
  });

  it("opens the explanation for the stat that was tapped", async () => {
    const user = userEvent.setup();
    const onExplain = vi.fn();
    render(<WeekSummary week={WEEKLY_LOAD_FIXTURE} onExplain={onExplain} inProgress={false} today={LATER} />);

    const buttons = screen.getAllByRole("button", { name: EXPLAIN_BUTTON_LABEL });
    expect(buttons).toHaveLength(3);
    await user.click(buttons[0]!);
    expect(onExplain).toHaveBeenLastCalledWith("total");
    await user.click(buttons[1]!);
    expect(onExplain).toHaveBeenLastCalledWith("ewma_7");
    await user.click(buttons[2]!);
    expect(onExplain).toHaveBeenLastCalledWith("ewma_28");
  });

  it("shows the least certain source of the week, e.g. when a session was estimated by AI", () => {
    render(<WeekSummary week={{ ...WEEKLY_LOAD_FIXTURE, source: "ai_estimated" }} onExplain={vi.fn()} inProgress={false} today={LATER} />);
    expect(screen.getAllByText("Filled in by AI")).toHaveLength(3);
    expect(screen.queryByText("Reported by you")).not.toBeInTheDocument();
  });

  it("handles an empty week: nulls read as not available, no comparison and no source", () => {
    render(<WeekSummary week={EMPTY_WEEKLY_LOAD_FIXTURE} onExplain={vi.fn()} inProgress={false} today={LATER} />);

    expect(screen.getByText("0 of 7 days logged")).toBeInTheDocument();
    expect(screen.getByText(NO_COMPARISON_MESSAGE)).toBeInTheDocument();
    expect(screen.getAllByText("Not available")).toHaveLength(2);
    expect(screen.queryByText("Reported by you")).not.toBeInTheDocument();
    expect(screen.getByText("Nothing logged this week.")).toBeInTheDocument();
    // Engine 0.8.0 says how many days fed the averages: none yet, so they are still settling.
    expect(screen.getByTestId("rolling-settling")).toHaveTextContent(/^Still settling · 0 of 42 days$/);
  });

  it("an empty week from an API without the settling fields and without a first session date has no settling note", () => {
    render(<WeekSummary week={withoutSettlingFields(EMPTY_WEEKLY_LOAD_FIXTURE)} onExplain={vi.fn()} inProgress={false} today={LATER} />);
    expect(screen.getAllByText("Not available")).toHaveLength(2);
    expect(screen.queryByTestId("rolling-settling")).not.toBeInTheDocument();
  });
});

describe("WeekSummary: the current, unfinished week (audit B2)", () => {
  it("compares nothing with a full week and labels the total as so far", () => {
    render(<WeekSummary week={WEEKLY_LOAD_FIXTURE} onExplain={vi.fn()} inProgress today="2026-10-06" />);
    expect(screen.getAllByTestId("load-stat")[0]).toHaveTextContent("Weekly total · so far · est.");
    // No comparison section and no sentence about it: the "so far" label says it (2026-12-03).
    expect(screen.queryByRole("heading", { name: "Compared with your history" })).not.toBeInTheDocument();
    expect(screen.queryByText(/still in progress/)).not.toBeInTheDocument();
    expect(screen.queryByText(/your previous week/)).not.toBeInTheDocument();
    expect(screen.queryByText(/last 4 weeks/)).not.toBeInTheDocument();
  });
});

describe("WeekSummary: honest baselines (audit B3 and C1)", () => {
  it("says how many weeks the 4-week comparison is built from", () => {
    render(<WeekSummary week={{ ...WEEKLY_LOAD_FIXTURE, four_week_baseline_weeks: 2 }} onExplain={vi.fn()} inProgress={false} today={LATER} />);
    expect(screen.getByText("About 20% below your average of the 2 logged weeks in the last 4.")).toBeInTheDocument();
    expect(screen.queryByText(/your average of the last 4 weeks/)).not.toBeInTheDocument();
  });

  it("marks the rolling averages as still settling from the engine's count of days fed (ewma_days_fed of ewma_settling_days)", () => {
    const fed = (days: number, extra: Partial<WeeklySummary> = {}) => (
      <WeekSummary week={{ ...WEEKLY_LOAD_FIXTURE, ewma_days_fed: days, ...extra }} onExplain={vi.fn()} inProgress={false} today={LATER} />
    );
    // The fixture week: 60 days fed of 42, settled.
    expect(settlingOf(WEEKLY_LOAD_FIXTURE)).toEqual({ days: 60, length: 42 });
    const { rerender } = render(fed(60));
    expect(screen.queryByTestId("rolling-settling")).not.toBeInTheDocument();

    rerender(fed(12));
    expect(screen.getByTestId("rolling-settling")).toHaveTextContent(/^Still settling · 12 of 42 days$/);
    expect(screen.getByTestId("rolling-settling")).not.toHaveTextContent(/Both averages start/);
    // The last settling day, then settled.
    rerender(fed(41));
    expect(screen.getByTestId("rolling-settling")).toHaveTextContent("Still settling · 41 of 42 days");
    rerender(fed(42));
    expect(screen.queryByTestId("rolling-settling")).not.toBeInTheDocument();

    // The engine's count wins over the calendar: a first session 7 days before the week's end,
    // but days not logged are skipped, so fewer days were fed. With a long history and few days
    // fed, the calendar alone (far past 42) would have hidden the note.
    rerender(fed(5, { first_session_date: "2026-10-05" }));
    expect(screen.getByTestId("rolling-settling")).toHaveTextContent(/^Still settling · 5 of 42 days$/);
    rerender(fed(12, { first_session_date: "2026-01-01" }));
    expect(screen.getByTestId("rolling-settling")).toHaveTextContent(/^Still settling · 12 of 42 days$/);
    // ...and it can say settled where the calendar would not.
    rerender(fed(50, { first_session_date: "2026-10-05" }));
    expect(screen.queryByTestId("rolling-settling")).not.toBeInTheDocument();

    // The length is the engine's too.
    rerender(fed(20, { ewma_settling_days: 28 }));
    expect(screen.getByTestId("rolling-settling")).toHaveTextContent(/^Still settling · 20 of 28 days$/);
    rerender(fed(28, { ewma_settling_days: 28 }));
    expect(screen.queryByTestId("rolling-settling")).not.toBeInTheDocument();

    expect(settlingNote(12)).toBe("Still settling · 12 of 42 days");
    expect(settlingNote(12, 28)).toBe("Still settling · 12 of 28 days");
  });

  it("settlingOf needs both engine fields, as numbers", () => {
    expect(settlingOf({ ewma_days_fed: 12, ewma_settling_days: 42 })).toEqual({ days: 12, length: 42 });
    expect(settlingOf({ ewma_days_fed: 0, ewma_settling_days: 42 })).toEqual({ days: 0, length: 42 });
    expect(settlingOf({ ewma_days_fed: 12 })).toBeNull();
    expect(settlingOf({ ewma_settling_days: 42 })).toBeNull();
    expect(settlingOf({})).toBeNull();
    expect(settlingOf({ ewma_days_fed: null, ewma_settling_days: 42 } as unknown as WeeklySummary)).toBeNull();
  });

  it("falls back to the days since the first session, against 42, when the response lacks the engine's fields", () => {
    const OLDER = withoutSettlingFields(WEEKLY_LOAD_FIXTURE);
    expect(settlingOf(OLDER)).toBeNull();
    // First session on the Monday of the shown week: 7 days of data at the week's end.
    const { unmount } = render(
      <WeekSummary week={{ ...OLDER, first_session_date: "2026-10-05" }} onExplain={vi.fn()} inProgress={false} today={LATER} />,
    );
    expect(screen.getByTestId("rolling-settling")).toHaveTextContent("Still settling · 7 of 42 days");
    expect(screen.getByTestId("rolling-settling")).not.toHaveTextContent(/Both averages start/);
    unmount();
    // 28 days (14 Sep to 11 Oct): still settling, the 28-day average carries its start past day 28.
    const second = render(<WeekSummary week={{ ...OLDER, first_session_date: "2026-09-14" }} onExplain={vi.fn()} inProgress={false} today={LATER} />);
    expect(screen.getByTestId("rolling-settling")).toHaveTextContent("Still settling · 28 of 42 days");
    second.unmount();
    // 41 days (1 Sep to 11 Oct): the last settling day.
    const third = render(<WeekSummary week={{ ...OLDER, first_session_date: "2026-09-01" }} onExplain={vi.fn()} inProgress={false} today={LATER} />);
    expect(screen.getByTestId("rolling-settling")).toHaveTextContent("Still settling · 41 of 42 days");
    third.unmount();
    // 42 days exactly (31 Aug to 11 Oct): settled.
    const fourth = render(<WeekSummary week={{ ...OLDER, first_session_date: "2026-08-31" }} onExplain={vi.fn()} inProgress={false} today={LATER} />);
    expect(screen.queryByTestId("rolling-settling")).not.toBeInTheDocument();
    fourth.unmount();
    // Only one of the two fields: still the fallback (7 days), not a half-read engine count.
    render(<WeekSummary week={{ ...OLDER, ewma_days_fed: 30, first_session_date: "2026-10-05" }} onExplain={vi.fn()} inProgress={false} today={LATER} />);
    expect(screen.getByTestId("rolling-settling")).toHaveTextContent("Still settling · 7 of 42 days");
  });

  it("counts the days of data to the week's end, or to today while the week is in progress", () => {
    const week = { first_session_date: "2026-09-15", end: "2026-10-11" };
    expect(daysOfData(week, LATER)).toBe(27);
    expect(daysOfData({ ...week, first_session_date: "2026-09-14" }, LATER)).toBe(28);
    expect(daysOfData(week, "2026-10-06")).toBe(22);
    expect(daysOfData({ ...week, first_session_date: "2026-10-05" }, "2026-10-05")).toBe(1);
    // No first date (an older API, or no session at all): unknown, so no note.
    expect(daysOfData({ first_session_date: null, end: "2026-10-11" }, LATER)).toBeNull();
    expect(daysOfData({ end: "2026-10-11" }, LATER)).toBeNull();
  });
});

describe("WeekSummary: days not logged behind the comparisons and averages (2026-12-02)", () => {
  const COVERAGE = {
    today: LATER,
    days_elapsed: 7,
    days_logged: 3,
    rest_days: 1,
    days_not_logged: 3,
    days_upcoming: 0,
    completeness: 4 / 7,
    previous_week_days_not_logged: 4,
    four_week_days_not_logged: 11,
    ewma_7_days_not_logged: 3,
    ewma_28_days_not_logged: 14,
  };

  it("says how many days of each compared window and of the rolling windows were not logged", () => {
    render(<WeekSummary week={{ ...WEEKLY_LOAD_FIXTURE, coverage: COVERAGE }} onExplain={vi.fn()} inProgress={false} today={LATER} />);
    expect(screen.getByTestId("comparison-not-logged")).toHaveTextContent("Last week: 4 days not logged · 4 weeks before: 11 days not logged");
    expect(screen.getByTestId("rolling-not-logged")).toHaveTextContent("Not logged: 3 of last 7 days · 14 of last 28");
    expect(screen.queryByText(/count as 0 in the averages/)).not.toBeInTheDocument();
    expect(screen.getByTestId("coverage-parts")).toHaveTextContent("· 1 rest day · 3 days not logged");
  });

  it("adds no comparison note while the week is in progress, and none without coverage", () => {
    const { rerender } = render(<WeekSummary week={{ ...WEEKLY_LOAD_FIXTURE, coverage: COVERAGE }} onExplain={vi.fn()} inProgress today={LATER} />);
    expect(screen.queryByTestId("comparison-not-logged")).not.toBeInTheDocument();
    rerender(<WeekSummary week={WEEKLY_LOAD_FIXTURE} onExplain={vi.fn()} inProgress={false} today={LATER} />);
    expect(screen.queryByTestId("comparison-not-logged")).not.toBeInTheDocument();
    expect(screen.queryByTestId("rolling-not-logged")).not.toBeInTheDocument();
  });
});
