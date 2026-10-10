import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { formatRatio } from "@/lib/load/format";
import { EXPLAIN_BUTTON_LABEL, LoadStat } from "./LoadStat";

describe("LoadStat", () => {
  it("always shows Estimated, the unit and a confidence word", () => {
    render(<LoadStat label="Weekly total" value={1365.4} confidence={0.62} />);

    expect(screen.getByText("Estimated weekly total")).toBeInTheDocument();
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("1,365 AU");
    expect(screen.getByText("Medium confidence")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: EXPLAIN_BUTTON_LABEL })).not.toBeInTheDocument();
  });

  it("shows where the inputs came from when a source is given", () => {
    render(<LoadStat label="Session load" value={270} confidence={null} source="reported" />);
    expect(screen.getByText("Reported by you")).toBeInTheDocument();
    expect(screen.getByText("Confidence not available")).toBeInTheDocument();
  });

  it("keeps the confidence slot filled when confidence is null", () => {
    render(<LoadStat label="Strain" value={null} confidence={null} />);

    expect(screen.getByText("Estimated strain")).toBeInTheDocument();
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("Not available");
    expect(screen.getByText("Confidence not available")).toBeInTheDocument();
  });

  it("accepts another formatter for ratios and still says Estimated", () => {
    render(<LoadStat label="Monotony" value={0.815} format={formatRatio} confidence={0.6} hint="How even the week was." />);

    expect(screen.getByText("Estimated monotony")).toBeInTheDocument();
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("0.8");
    expect(screen.getByText("How even the week was.")).toBeInTheDocument();
  });

  it("offers How was this calculated? when an explain handler is given", async () => {
    const user = userEvent.setup();
    const onExplain = vi.fn();
    render(<LoadStat label="Weekly total" value={100} confidence={0.9} onExplain={onExplain} />);

    const button = screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL });
    expect(button).toHaveAccessibleDescription("Estimated weekly total");
    await user.click(button);
    expect(onExplain).toHaveBeenCalledTimes(1);
  });
});
