import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { RegionHistory, WeekSlot } from "@/lib/load/hooks";
import { dayShort } from "@/lib/load/week";
import { EMPTY_WEEKLY_LOAD_FIXTURE, WEEKLY_LOAD_FIXTURE, redateWeek } from "@/test/loadFixtures";
import { runAxe } from "@/test/axe";
import { HISTORY_CAPTION, HISTORY_HEADING, HISTORY_LOADING, RegionHistoryCard, daysOf, describeFailures } from "./RegionHistoryCard";

function slot(start: string, overrides: Partial<WeekSlot> = {}): WeekSlot {
  return { start, data: redateWeek(WEEKLY_LOAD_FIXTURE, start), loading: false, error: null, ...overrides };
}

function history(weeks: WeekSlot[], retry = vi.fn()): RegionHistory {
  return {
    weeks,
    loading: weeks.some((week) => week.loading),
    failed: weeks.filter((week) => week.error !== null).length,
    retry,
  };
}

const FULL = history([slot("2026-09-14"), slot("2026-09-21"), slot("2026-09-28", { data: redateWeek(EMPTY_WEEKLY_LOAD_FIXTURE, "2026-09-28") }), slot("2026-10-05")]);

describe("RegionHistoryCard", () => {
  it("draws 28 labelled bars (this week solid, earlier weeks lighter), the mean with confidence and the caption", async () => {
    const { container } = render(
      <RegionHistoryCard regionId="quadriceps" history={FULL} weekStart="2026-10-05" confidence={0.62} />,
    );

    expect(screen.getByRole("heading", { name: HISTORY_HEADING })).toBeInTheDocument();
    expect(screen.getByText(HISTORY_CAPTION)).toBeInTheDocument();
    const bars = screen.getAllByTestId("history-bar");
    expect(bars).toHaveLength(28);
    // Quadriceps in the fixture week: 280 AU on Wednesday (side-to-side + point play), 132 on Saturday.
    expect(screen.getByLabelText("Wed 7 Oct, estimated 280 AU")).toBeInTheDocument();
    expect(screen.getByLabelText("Sat 10 Oct, estimated 132 AU")).toBeInTheDocument();
    expect(screen.getByLabelText("Mon 5 Oct, estimated 0 AU")).toBeInTheDocument();
    // The empty week reads 0 on every day; the earlier fixture weeks repeat the numbers.
    expect(screen.getByLabelText(`${dayShort("2026-09-30")}, estimated 0 AU`)).toBeInTheDocument();
    expect(screen.getByLabelText(`${dayShort("2026-09-16")}, estimated 280 AU`)).toBeInTheDocument();
    expect(bars.filter((bar) => bar.getAttribute("data-current") === "true")).toHaveLength(7);
    // Four week groups, each named by its Monday.
    expect(screen.getByRole("list", { name: `Week of ${dayShort("2026-09-14")}` })).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Week of Mon 5 Oct" })).toBeInTheDocument();
    // Mean over the 28 days: (412 x 3) / 28 = 44.14 -> "44 AU", printed with the confidence.
    const mean = screen.getByTestId("history-mean");
    expect(mean).toHaveTextContent("Average of the 28 days shown: Estimated 44 AU");
    expect(within(mean).getByText("Medium confidence")).toBeInTheDocument();
    expect(screen.getByTestId("history-mean-line")).toBeInTheDocument();
    expect(screen.queryByTestId("history-skeleton")).not.toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows skeleton bars for weeks still loading and a status line", () => {
    const partial = history([slot("2026-09-14", { data: null, loading: true }), slot("2026-09-21", { data: null, loading: true }), slot("2026-09-28"), slot("2026-10-05")]);
    render(<RegionHistoryCard regionId="quadriceps" history={partial} weekStart="2026-10-05" confidence={0.62} />);
    expect(screen.getAllByTestId("history-skeleton")).toHaveLength(14);
    expect(screen.getAllByTestId("history-bar")).toHaveLength(14);
    expect(screen.getByRole("status")).toHaveTextContent(HISTORY_LOADING);
    expect(screen.getByTestId("history-mean")).toHaveTextContent("Average of the 14 days shown");
  });

  it("renders the weeks that loaded when one failed, says so, and offers to try again", async () => {
    const user = userEvent.setup();
    const retry = vi.fn();
    const partial = history(
      [slot("2026-09-14", { data: null, error: "Couldn't fetch your estimates. Please try again." }), slot("2026-09-21"), slot("2026-09-28"), slot("2026-10-05")],
      retry,
    );
    render(<RegionHistoryCard regionId="quadriceps" history={partial} weekStart="2026-10-05" confidence={0.62} />);

    expect(screen.getAllByTestId("history-bar")).toHaveLength(21);
    const missing = screen.getAllByTestId("history-missing");
    expect(missing).toHaveLength(7);
    expect(missing[0]).toHaveAttribute("aria-label", `${dayShort("2026-09-14")}, not available`);
    expect(screen.getByRole("status")).toHaveTextContent("1 of the 4 weeks couldn't be fetched.");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalledTimes(1);
    expect(describeFailures(0)).toBeNull();
    expect(describeFailures(2)).toBe("2 of the 4 weeks couldn't be fetched.");
  });

  it("says it is fetching before the week start is known", () => {
    render(<RegionHistoryCard regionId="quadriceps" history={history([])} weekStart="2026-10-05" confidence={null} />);
    expect(screen.getByRole("status")).toHaveTextContent(HISTORY_LOADING);
    expect(screen.queryByTestId("history-bar")).not.toBeInTheDocument();
  });

  it("daysOf reads a region's by_day, zeros for a region the week has nothing for", () => {
    const days = daysOf(slot("2026-10-05"), "shoulder");
    expect(days.map((day) => (day.kind === "value" ? day.value : null))).toEqual([252, 0, 48, 0, 0, 0, 0]);
    const chest = daysOf(slot("2026-10-05"), "chest");
    expect(chest.every((day) => day.kind === "value" && day.value === 0)).toBe(true);
    expect(daysOf(slot("2026-10-05", { data: null, loading: true }), "shoulder")[0]?.kind).toBe("loading");
    expect(daysOf(slot("2026-10-05", { data: null, error: "x" }), "shoulder")[6]).toEqual({ kind: "missing", date: "2026-10-11" });
  });
});
