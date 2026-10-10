import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { EMPTY_WEEKLY_LOAD_FIXTURE, WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import { NO_COMPARISON_MESSAGE, WeekSummary } from "./WeekSummary";

describe("WeekSummary", () => {
  it("shows the total, completeness, comparisons, spread, averages and sport mix", () => {
    render(<WeekSummary week={WEEKLY_LOAD_FIXTURE} onExplain={vi.fn()} />);

    expect(screen.getByText("Estimated weekly total")).toBeInTheDocument();
    expect(screen.getAllByTestId("load-stat-value")[0]).toHaveTextContent("1,365 AU");
    expect(screen.getByText("3 of 7 days logged")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "3");

    expect(screen.getByText("About 40% above your previous week.")).toBeInTheDocument();
    expect(screen.getByText("About 20% below your average of the last 4 weeks.")).toBeInTheDocument();

    expect(screen.getByText("Estimated monotony")).toBeInTheDocument();
    expect(screen.getByText("Estimated strain")).toBeInTheDocument();
    expect(screen.getByText("Estimated rolling daily average (7 days)")).toBeInTheDocument();
    expect(screen.getByText("Estimated rolling daily average (28 days)")).toBeInTheDocument();
    const values = screen.getAllByTestId("load-stat-value").map((el) => el.textContent);
    expect(values).toEqual(["1,365 AU", "0.8", "1,113 AU", "249 AU", "182 AU"]);

    // Every week-level number carries the week's confidence and its source (docs/LOAD_MODEL.md 6.3).
    const stats = screen.getAllByTestId("load-stat");
    expect(stats).toHaveLength(5);
    for (const stat of stats) {
      expect(within(stat).getByText("Medium confidence")).toBeInTheDocument();
      expect(within(stat).getByText("Reported by you")).toBeInTheDocument();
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
    render(<WeekSummary week={WEEKLY_LOAD_FIXTURE} onExplain={onExplain} />);

    const buttons = screen.getAllByRole("button", { name: EXPLAIN_BUTTON_LABEL });
    expect(buttons).toHaveLength(5);
    await user.click(buttons[0]!);
    expect(onExplain).toHaveBeenLastCalledWith("total");
    await user.click(buttons[1]!);
    expect(onExplain).toHaveBeenLastCalledWith("monotony");
    await user.click(buttons[4]!);
    expect(onExplain).toHaveBeenLastCalledWith("ewma_28");
  });

  it("shows the least certain source of the week, e.g. when a session was estimated by AI", () => {
    render(<WeekSummary week={{ ...WEEKLY_LOAD_FIXTURE, source: "ai_estimated" }} onExplain={vi.fn()} />);
    expect(screen.getAllByText("Estimated by AI")).toHaveLength(5);
    expect(screen.queryByText("Reported by you")).not.toBeInTheDocument();
  });

  it("handles an empty week: nulls read as not available, no comparison and no source", () => {
    render(<WeekSummary week={EMPTY_WEEKLY_LOAD_FIXTURE} onExplain={vi.fn()} />);

    expect(screen.getByText("0 of 7 days logged")).toBeInTheDocument();
    expect(screen.getByText(NO_COMPARISON_MESSAGE)).toBeInTheDocument();
    expect(screen.getAllByText("Not available")).toHaveLength(4);
    expect(screen.getAllByText("Confidence not available").length).toBeGreaterThan(0);
    expect(screen.queryByText("Reported by you")).not.toBeInTheDocument();
    expect(screen.getByText("Nothing logged this week.")).toBeInTheDocument();
  });
});
