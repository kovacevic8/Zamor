import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { EMPTY_WEEKLY_LOAD_FIXTURE, WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import { NO_PREVIOUS_WEEK_MESSAGE, OverallLoadCard, PREVIOUS_WEEK_ZERO_MESSAGE } from "./OverallLoadCard";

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

  const PREVIOUS = {
    start: "2026-09-28",
    end: "2026-10-04",
    logged: true,
    total_session_rpe_load: 988,
    days_logged: 3,
    sessions: 3,
    regions: [],
    confidence: 0.6,
    source: "reported" as const,
    unit: "AU",
    label: "Estimated",
  };

  it("shows last week's total from the same response (previous_week), with confidence and source", () => {
    render(<OverallLoadCard week={{ ...WEEKLY_LOAD_FIXTURE, previous_week: PREVIOUS }} onExplain={vi.fn()} />);
    const line = screen.getByTestId("overall-last-week");
    expect(line).toHaveTextContent("Last week: 988 AU estimated, from 3 sessions");
    expect(line).toHaveTextContent("Medium confidence");
    expect(line).toHaveTextContent("Reported by you");
  });

  it("leaves last week out when it was not logged, and explains a logged week with no estimated load", () => {
    const { unmount } = render(
      <OverallLoadCard week={{ ...EMPTY_WEEKLY_LOAD_FIXTURE, previous_week: { ...PREVIOUS, logged: false, total_session_rpe_load: 0, sessions: 0, confidence: null, source: null } }} onExplain={vi.fn()} />,
    );
    expect(screen.queryByTestId("overall-last-week")).not.toBeInTheDocument();
    expect(screen.getByText(NO_PREVIOUS_WEEK_MESSAGE)).toBeInTheDocument();
    unmount();
    render(
      <OverallLoadCard week={{ ...EMPTY_WEEKLY_LOAD_FIXTURE, previous_week: { ...PREVIOUS, total_session_rpe_load: 0, sessions: 1, confidence: null } }} onExplain={vi.fn()} />,
    );
    expect(screen.getByText(PREVIOUS_WEEK_ZERO_MESSAGE)).toBeInTheDocument();
    expect(screen.getByTestId("overall-last-week")).toHaveTextContent("Last week: 0 AU estimated, from 1 session");
  });
});
