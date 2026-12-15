import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { DailyLoad } from "@/lib/api/types";
import { runAxe } from "@/test/axe";
import { WEEK_BARS_LABEL, WEEK_BARS_LEGEND_DAY, WEEK_BARS_LEGEND_HIGHEST, WeekBars, describeWeekBars } from "./WeekBars";

function day(date: string, load: number, logged = load > 0): DailyLoad {
  return { date, session_rpe_load: load, sessions: logged ? 1 : 0, logged };
}

const DAYS: DailyLoad[] = [
  day("2026-10-05", 360),
  day("2026-10-06", 0),
  day("2026-10-07", 640),
  day("2026-10-08", 0),
  day("2026-10-09", 150),
  day("2026-10-10", 0),
  day("2026-10-11", 0),
];

describe("WeekBars", () => {
  it("is one image whose name states every day's value", () => {
    render(<WeekBars days={DAYS} />);
    const chart = screen.getByRole("img");
    const name = chart.getAttribute("aria-label") ?? "";
    expect(name).toBe(describeWeekBars(DAYS));
    expect(name).toContain(WEEK_BARS_LABEL);
    expect(name).toContain("360 AU");
    expect(name).toContain("640 AU");
    expect(name.match(/nothing logged/g)).toHaveLength(4);
    // The highest day is named in words, and in the legend, never by colour alone.
    expect(name).toMatch(/; highest day: .*7 Oct/);
    expect(screen.getByText(WEEK_BARS_LEGEND_HIGHEST)).toBeInTheDocument();
    expect(screen.getByText(WEEK_BARS_LEGEND_DAY)).toHaveTextContent("(AU)");
    expect(chart).toHaveAttribute("data-load-number");
  });

  it("draws a bar per logged day, a rest line otherwise, and marks only the highest day", () => {
    const { container } = render(<WeekBars days={DAYS} />);
    expect(container.querySelectorAll(".app-bar")).toHaveLength(3);
    expect(container.querySelectorAll(".app-bar-rest")).toHaveLength(4);
    const peaks = container.querySelectorAll('.app-bar[data-peak="true"]');
    expect(peaks).toHaveLength(1);
    // Drawn against the value axis top (750 AU), not the highest day: 640 / 750.
    expect((peaks[0] as HTMLElement).style.height).toBe("85.3%");
    expect(container.querySelectorAll(".app-avg-line")).toHaveLength(1);
  });

  it("draws a small day true to the axis, with only a fixed 2px floor (no 6% minimum)", () => {
    const small = DAYS.map((item) => (item.date === "2026-10-11" ? day("2026-10-11", 10) : item));
    const { container } = render(<WeekBars days={small} />);
    const bars = [...container.querySelectorAll<HTMLElement>(".app-bar")];
    const tiny = bars[bars.length - 1]!;
    // 10 / 750 = 1.3% of the axis, not inflated to 6%.
    expect(tiny.style.height).toBe("1.3%");
    expect(tiny.style.minHeight).toBe("2px");
    for (const bar of bars) expect(bar.style.minHeight).toBe("2px");
  });

  it("has a value axis in AU with round ticks and a faint line at each (review 2.1)", () => {
    const { container } = render(<WeekBars days={DAYS} />);
    const axis = screen.getByTestId("value-axis");
    expect([...axis.querySelectorAll("[data-tick]")].map((tick) => tick.textContent)).toEqual(["0", "250", "500", "750"]);
    expect(axis).toHaveAttribute("aria-hidden", "true");
    expect(container.querySelectorAll("[data-gridline]")).toHaveLength(4);
    expect((container.querySelector("[data-tick='500']") as HTMLElement).style.bottom).toBe("66.7%");
    // The unit is named in the legend.
    expect(screen.getByText(WEEK_BARS_LEGEND_DAY)).toHaveTextContent("(AU)");
  });

  it("shows no average line and no bars for an empty week, and never says Estimated", () => {
    const empty = DAYS.map((entry) => day(entry.date, 0));
    const { container } = render(<WeekBars days={empty} />);
    expect(container.querySelectorAll(".app-bar")).toHaveLength(0);
    expect(container.querySelectorAll(".app-avg-line")).toHaveLength(0);
    expect(screen.queryByTestId("value-axis")).not.toBeInTheDocument();
    expect(container.textContent).not.toMatch(/estimated/i);
  });

  it("tells a rest day, a day not logged and a day still to come apart in text and in the accessible name (2026-12-02)", async () => {
    const states: DailyLoad[] = [
      { ...day("2026-10-05", 360), state: "logged" },
      { ...day("2026-10-06", 0), state: "rest" },
      { ...day("2026-10-07", 640), state: "logged" },
      { ...day("2026-10-08", 0), state: "not_logged" },
      { ...day("2026-10-09", 0), state: "upcoming" },
      { ...day("2026-10-10", 0), state: "upcoming" },
      { ...day("2026-10-11", 0), state: "upcoming" },
    ];
    const { container } = render(<WeekBars days={states} />);
    const name = screen.getByRole("img").getAttribute("aria-label") ?? "";
    expect(name).toContain("Tue 6 Oct rest day");
    expect(name).toContain("Thu 8 Oct not logged");
    expect(name.match(/still to come/g)).toHaveLength(3);
    expect(name).not.toContain("nothing logged");
    // Text marks, not colour: "Rest", a dash, a dot; and a legend that explains them.
    expect(container.querySelector('[data-day-state="rest"]')).toHaveTextContent("Rest");
    expect(container.querySelector('[data-day-state="not_logged"]')).toHaveTextContent("–");
    expect(container.querySelectorAll('[data-day-state="upcoming"]')).toHaveLength(3);
    expect(screen.getAllByTestId("week-bars-state").map((item) => item.textContent)).toEqual(["–Not logged", "·Still to come"]);
    expect(screen.queryByText(/Rest = rest day/)).not.toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows no state legend where the API sends no states (a shared view)", () => {
    render(<WeekBars days={DAYS} />);
    expect(screen.queryByTestId("week-bars-state")).not.toBeInTheDocument();
  });

  it("has no accessibility violations", async () => {
    const { container } = render(<WeekBars days={DAYS} />);
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
