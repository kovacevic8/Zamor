import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { EMPTY_WEEKLY_LOAD_FIXTURE, WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import { NO_PREVIOUS_WEEK_MESSAGE, OverallLoadCard } from "./OverallLoadCard";

describe("OverallLoadCard", () => {
  it("shows the change pill, the total with confidence and source, completeness and the explain button", async () => {
    const user = userEvent.setup();
    const onExplain = vi.fn();
    render(<OverallLoadCard week={WEEKLY_LOAD_FIXTURE} onExplain={onExplain} />);

    expect(screen.getByRole("region", { name: "Overall load" })).toBeInTheDocument();
    expect(screen.getByTestId("overall-change")).toHaveTextContent("Above last week · +40%");
    expect(screen.getByTestId("overall-four-week")).toHaveTextContent("About 20% below your average of the last 4 weeks.");
    expect(screen.getByText("Estimated weekly total")).toBeInTheDocument();
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("1,365 AU");
    expect(screen.getByText("Medium confidence")).toBeInTheDocument();
    expect(screen.getByText("Reported by you")).toBeInTheDocument();
    expect(screen.getByText("3 of 7 days logged")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    expect(onExplain).toHaveBeenCalledTimes(1);
  });

  it("says when there is no previous week", () => {
    render(<OverallLoadCard week={EMPTY_WEEKLY_LOAD_FIXTURE} onExplain={vi.fn()} />);
    expect(screen.queryByTestId("overall-change")).not.toBeInTheDocument();
    expect(screen.queryByTestId("overall-four-week")).not.toBeInTheDocument();
    expect(screen.getByText(NO_PREVIOUS_WEEK_MESSAGE)).toBeInTheDocument();
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("0 AU");
    expect(screen.getByText("Confidence not available")).toBeInTheDocument();
  });
});
