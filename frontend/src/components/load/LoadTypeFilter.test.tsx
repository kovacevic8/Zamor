import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { LOAD_TYPE_FILTER_LABEL, LoadTypeFilter } from "./LoadTypeFilter";

describe("LoadTypeFilter", () => {
  it("offers All plus the nine load types as 44px chips and toggles the choice", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    const { rerender } = render(<LoadTypeFilter value={null} onChange={onChange} />);

    const group = screen.getByRole("group", { name: LOAD_TYPE_FILTER_LABEL });
    const chips = within(group).getAllByRole("button");
    expect(chips.map((chip) => chip.textContent)).toEqual([
      "All",
      "Muscular",
      "Joint",
      "Tendon",
      "Rotational",
      "Deceleration",
      "Impact",
      "Neuromuscular",
      "Metabolic",
      "Repetition",
    ]);
    expect(chips[0]).toHaveAttribute("aria-pressed", "true");
    expect(chips[0]!.className).toContain("min-h-11");

    await user.click(within(group).getByRole("button", { name: "Rotational" }));
    expect(onChange).toHaveBeenLastCalledWith("rotational");

    rerender(<LoadTypeFilter value="rotational" onChange={onChange} />);
    expect(within(group).getByRole("button", { name: "Rotational" })).toHaveAttribute("aria-pressed", "true");
    await user.click(within(group).getByRole("button", { name: "Rotational" }));
    expect(onChange).toHaveBeenLastCalledWith(null);
    await user.click(within(group).getByRole("button", { name: "All" }));
    expect(onChange).toHaveBeenLastCalledWith(null);
  });
});
