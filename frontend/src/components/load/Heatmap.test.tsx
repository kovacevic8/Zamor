import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { runAxe } from "@/test/axe";
import { Heatmap, gridMax, type HeatmapColumn, type HeatmapRow } from "./Heatmap";

const COLUMNS: HeatmapColumn[] = [
  { key: "mon", label: "Mon", name: "Monday" },
  { key: "tue", label: "Tue", name: "Tuesday" },
  { key: "wed", label: "Wed", name: "Wednesday" },
];

const ROWS: HeatmapRow[] = [
  { id: "shoulder", name: "Shoulder", shortName: "Shoulder", values: [400, 310, 0] },
  { id: "quadriceps", name: "Quadriceps", shortName: "Quads", values: [100, 250, 150] },
  { id: "chest", name: "Chest", shortName: "Chest", values: [0, 0, null] },
];

describe("Heatmap", () => {
  it("shades every cell by level with a level code and no number in it, names it region, column, level; without a reference levels are relative to the largest cell", async () => {
    const { container } = render(
      <Heatmap
        rows={ROWS}
        columns={COLUMNS}
        heading="Exposure by region"
        caption="Exposure by region and day, in AU"
        confidence={0.6}
        source="reported"
      />,
    );

    const table = screen.getByRole("table", { name: "Exposure by region and day, in AU" });
    expect(within(table).getAllByRole("columnheader").map((th) => th.textContent)).toEqual(["Region", "MonMonday", "TueTuesday", "WedWednesday"]);
    expect(within(table).getByRole("rowheader", { name: "Quadriceps" })).toBeInTheDocument();

    // 2026-12-04 (medical-biomechanics review 4.2): the level shade only, the level in words in
    // the accessible name; no number, percentage or AU in any cell.
    const cell = within(table).getByRole("cell", { name: "Shoulder, Tuesday, very high" });
    expect(cell).toHaveAttribute("data-level", "very_high"); // 310 / 400 = 77.5% >= 75%
    expect(within(table).getByRole("cell", { name: "Shoulder, Monday, very high" })).toHaveAttribute("data-level", "very_high");
    expect(within(table).getByRole("cell", { name: "Quadriceps, Tuesday, high" })).toHaveAttribute("data-level", "high");
    expect(within(table).getByRole("cell", { name: "Quadriceps, Monday, moderate" })).toHaveAttribute("data-level", "moderate");
    expect(within(table).getByRole("cell", { name: "Shoulder, Wednesday, none" })).toHaveAttribute("data-level", "rest");
    for (const td of within(table).getAllByRole("cell")) {
      const visible = [...td.childNodes].filter((node) => !(node instanceof HTMLElement && node.classList.contains("sr-only"))).map((node) => node.textContent).join("");
      expect(visible).not.toMatch(/\d/);
      expect(td.textContent).not.toMatch(/%|\d/);
    }
    expect(table.textContent).not.toMatch(/\bAU\b/);
    // 2026-12-03: no sentence explains the cells; no unit label either now that no number is shown.
    expect(screen.queryByText(/rounded to the nearest 5/)).not.toBeInTheDocument();
    expect(screen.queryByTestId("heatmap-unit")).not.toBeInTheDocument();
    // Every cell prints its level code, hidden from assistive tech (the word is in its name).
    const code = within(cell).getByTestId("heatmap-level-code");
    expect(code).toHaveTextContent("VH");
    expect(code).toHaveAttribute("aria-hidden", "true");
    expect(within(within(table).getByRole("cell", { name: "Quadriceps, Tuesday, high" })).getByTestId("heatmap-level-code")).toHaveTextContent(/^H$/);
    expect(within(within(table).getByRole("cell", { name: "Quadriceps, Monday, moderate" })).getByTestId("heatmap-level-code")).toHaveTextContent(/^M$/);
    expect(within(within(table).getByRole("cell", { name: "Shoulder, Wednesday, none" })).getByTestId("heatmap-level-code")).toHaveTextContent(/^N$/);
    const missing = within(table).getByRole("cell", { name: "Chest, Wednesday, not available" });
    expect(missing).toHaveAttribute("data-level", "none");
    expect(missing).toHaveTextContent("–");

    const legend = screen.getByRole("list", { name: "Load levels" });
    // The key pairs each cell code with its word (2026-12-04: the shade is never the only cue).
    expect(within(legend).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["NNone", "LLow", "MMod", "HHigh", "VHV. high"]);
    expect(screen.queryByText(/Levels are/)).not.toBeInTheDocument();
    // What the grid's estimates rest on and their source, once for the card; no confidence word.
    const indicator = screen.getByTestId("heatmap-basis");
    expect(indicator).toHaveTextContent("From expert-set weights");
    expect(indicator).not.toHaveTextContent(/confidence/i);
    expect(within(indicator).getByText("Reported by you")).toBeInTheDocument();
    expect(gridMax(ROWS)).toBe(400);
    expect(gridMax([{ id: "x", name: "x", shortName: "x", values: [null, null] }])).toBe(0);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("scales every cell against the athlete's reference when one is given", () => {
    // The highest region day of recent weeks was 800: this grid's largest cell (400) is half of it.
    render(
      <Heatmap
        rows={ROWS}
        columns={COLUMNS}
        heading="Exposure by region"
        caption="grid"
        confidence={0.6}
        source="reported"
        reference={800}
      />,
    );
    const table = screen.getByRole("table", { name: "grid" });
    expect(within(table).getByRole("cell", { name: "Shoulder, Monday, high" })).toHaveAttribute("data-level", "high");
    expect(within(table).getByRole("cell", { name: "Quadriceps, Monday, low" })).toHaveAttribute("data-level", "low");
    expect(table.querySelectorAll("[data-level='very_high']")).toHaveLength(0);
    expect(table.textContent).not.toMatch(/%/);
    expect(screen.queryByText(/Levels are/)).not.toBeInTheDocument();
  });

  it("keeps the region column sticky inside a horizontal scroller and shows a notice", () => {
    render(
      <Heatmap
        rows={ROWS}
        columns={COLUMNS}
        heading="H"
        caption="C"
        confidence={null}
        source={null}
        basis="From expert-set weights · 3 of 4 activities matched"
        notice={<span>{"1 of the 4 weeks couldn't be fetched."}</span>}
      />,
    );
    const indicator = screen.getByTestId("heatmap-basis");
    expect(indicator).toHaveTextContent("From expert-set weights · 3 of 4 activities matched");
    expect(screen.queryByText("Reported by you")).not.toBeInTheDocument();
    const rowHeader = screen.getByRole("rowheader", { name: "Shoulder" });
    expect(rowHeader.className).toContain("sticky");
    const scroller = screen.getByRole("table").parentElement!;
    expect(scroller.className).toContain("overflow-x-auto");
    // The scroller is positioned so the cells' sr-only text (absolute) cannot widen the page,
    // and focusable + named so the keyboard can scroll it sideways.
    expect(scroller.className).toContain("relative");
    expect(scroller).toHaveAttribute("tabindex", "0");
    expect(scroller).toHaveAttribute("role", "region");
    expect(scroller).toHaveAccessibleName("H, scrolls sideways");
    expect(screen.getByText("1 of the 4 weeks couldn't be fetched.")).toBeInTheDocument();
  });
});
