import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { EMPTY_WEEKLY_LOAD_FIXTURE, WEEKLY_LOAD_FIXTURE } from "@/lib/load/fixtures";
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
    expect(screen.getByText("About 20% below your 4-week average.")).toBeInTheDocument();

    expect(screen.getByText("Estimated monotony")).toBeInTheDocument();
    expect(screen.getByText("Estimated strain")).toBeInTheDocument();
    expect(screen.getByText("Estimated recent average")).toBeInTheDocument();
    expect(screen.getByText("Estimated 4-week average")).toBeInTheDocument();
    const values = screen.getAllByTestId("load-stat-value").map((el) => el.textContent);
    expect(values).toEqual(["1,365 AU", "0.8", "1,113 AU", "249 AU", "182 AU"]);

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

  it("handles an empty week: nulls read as not available and no comparison", () => {
    render(<WeekSummary week={EMPTY_WEEKLY_LOAD_FIXTURE} onExplain={vi.fn()} />);

    expect(screen.getByText("0 of 7 days logged")).toBeInTheDocument();
    expect(screen.getByText(NO_COMPARISON_MESSAGE)).toBeInTheDocument();
    expect(screen.getAllByText("Not available")).toHaveLength(4);
    expect(screen.getAllByText("Confidence not available").length).toBeGreaterThan(0);
    expect(screen.getByText("Nothing logged this week.")).toBeInTheDocument();
  });
});
