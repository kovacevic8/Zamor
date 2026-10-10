import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LEVEL_LEGEND_TEXT } from "@/lib/load/levels";
import { LevelLegend, LevelPill } from "./LevelPill";

describe("LevelPill", () => {
  it("prints the level word on its swatch, with the legend sentence when asked", () => {
    render(<LevelPill level="very_high" withLegend />);
    const pill = screen.getByText("Very high");
    expect(pill).toHaveAttribute("data-level", "very_high");
    expect(pill.className).toContain("bg-load-very-high");
    expect(screen.getByText(LEVEL_LEGEND_TEXT)).toBeInTheDocument();
  });
});

describe("LevelLegend", () => {
  it("lists the levels in order and explains that they are relative", () => {
    render(<LevelLegend includeRest />);
    const items = within(screen.getByRole("list", { name: "Load levels" })).getAllByRole("listitem");
    expect(items.map((item) => item.textContent)).toEqual(["Rest", "Low", "Moderate", "High", "Very high"]);
    expect(screen.getByText(`Levels are ${LEVEL_LEGEND_TEXT}.`)).toBeInTheDocument();
  });
});
