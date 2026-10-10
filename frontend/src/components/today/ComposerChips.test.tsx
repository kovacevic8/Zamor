import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ComposerChips, QUICK_LOG_LABEL, SAME_AS_LAST_TIME_LABEL } from "./ComposerChips";

describe("ComposerChips", () => {
  it("offers Same as last time and the saved phrases as 44px chips", async () => {
    const user = userEvent.setup();
    const onSameAsLastTime = vi.fn();
    const onInsertPhrase = vi.fn();
    render(<ComposerChips phrases={["red ball footwork", "s2s", "nordics"]} onSameAsLastTime={onSameAsLastTime} onInsertPhrase={onInsertPhrase} />);

    const group = screen.getByRole("group", { name: QUICK_LOG_LABEL });
    const chips = within(group).getAllByRole("button");
    expect(chips.map((chip) => chip.textContent)).toEqual([SAME_AS_LAST_TIME_LABEL, "red ball footwork", "s2s", "nordics"]);
    for (const chip of chips) expect(chip.className).toContain("min-h-11");

    await user.click(chips[0]!);
    expect(onSameAsLastTime).toHaveBeenCalledTimes(1);
    await user.click(within(group).getByRole("button", { name: "Insert “s2s”" }));
    expect(onInsertPhrase).toHaveBeenCalledWith("s2s");
  });

  it("shows only Same as last time without saved phrases", () => {
    render(<ComposerChips phrases={[]} onSameAsLastTime={vi.fn()} onInsertPhrase={vi.fn()} />);
    expect(screen.getAllByRole("button")).toHaveLength(1);
  });
});
