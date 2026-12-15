import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LEVEL_LEGEND_TEXT } from "@/lib/load/levels";
import { LevelLegend, LevelPill } from "./LevelPill";

describe("LevelPill", () => {
  it("prints the level word on its swatch, with no legend sentence beside it", () => {
    render(<LevelPill level="very_high" />);
    const pill = screen.getByText("Very high");
    expect(pill).toHaveAttribute("data-level", "very_high");
    expect(pill.className).toContain("bg-load-very-high");
    expect(screen.queryByText(new RegExp(LEVEL_LEGEND_TEXT))).not.toBeInTheDocument();
  });
});

describe("LevelLegend", () => {
  it("lists the levels in order as words, with no sentence about what they are compared with", () => {
    render(<LevelLegend includeRest />);
    const items = within(screen.getByRole("list", { name: "Load levels" })).getAllByRole("listitem");
    expect(items.map((item) => item.textContent)).toEqual(["None", "Low", "Moderate", "High", "Very high"]);
    expect(screen.queryByText(new RegExp(LEVEL_LEGEND_TEXT))).not.toBeInTheDocument();
    expect(screen.queryByText(/Levels are/)).not.toBeInTheDocument();
  });
});
