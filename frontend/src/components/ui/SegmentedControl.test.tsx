import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { SegmentedControl } from "./SegmentedControl";

const OPTIONS = [
  { value: "week", label: "Week" },
  { value: "4weeks", label: "4 weeks" },
  { value: "season", label: "Season" },
] as const;

describe("SegmentedControl", () => {
  it("is a tablist with one tab per option, marks the selected one and wraps with the arrow keys", async () => {
    const onChange = vi.fn();
    render(<SegmentedControl options={OPTIONS} value="4weeks" onChange={onChange} label="Period" />);
    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual(["Week", "4 weeks", "Season"]);
    expect(screen.getByRole("tablist", { name: "Period" })).toBeInTheDocument();
    expect(tabs[1]).toHaveAttribute("aria-selected", "true");
    expect(tabs[1]).toHaveAttribute("tabindex", "0");
    expect(tabs[0]).toHaveAttribute("tabindex", "-1");

    const user = userEvent.setup();
    tabs[1]!.focus();
    await user.keyboard("{ArrowRight}");
    expect(onChange).toHaveBeenLastCalledWith("season");
    await user.keyboard("{ArrowLeft}");
    expect(onChange).toHaveBeenLastCalledWith("week"); // relative to the controlled value, 4 weeks
    await user.keyboard("{End}");
    expect(onChange).toHaveBeenLastCalledWith("season");
    await user.click(tabs[0]!);
    expect(onChange).toHaveBeenLastCalledWith("week");
  });
});
