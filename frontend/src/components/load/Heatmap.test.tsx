import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { runAxe } from "@/test/axe";
import { HEATMAP_CONFIDENCE_NOTE, HEATMAP_LEGEND, Heatmap, gridMax, type HeatmapColumn, type HeatmapRow } from "./Heatmap";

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
  it("prints every cell's number and names it region, column, estimated N AU; levels are relative to the largest cell", async () => {
    const { container } = render(
      <Heatmap
        rows={ROWS}
        columns={COLUMNS}
        heading="Estimated exposure by region"
        caption="Exposure by region and day, in AU"
        confidence={0.6}
        source="reported"
      />,
    );

    const table = screen.getByRole("table", { name: "Exposure by region and day, in AU" });
    expect(within(table).getAllByRole("columnheader").map((th) => th.textContent)).toEqual(["Region", "MonMonday", "TueTuesday", "WedWednesday"]);
    expect(within(table).getByRole("rowheader", { name: "Quadriceps" })).toBeInTheDocument();

    const cell = within(table).getByRole("cell", { name: "Shoulder, Tuesday, estimated 310 AU" });
    expect(cell).toHaveTextContent("310");
    expect(cell).toHaveAttribute("data-level", "very_high"); // 310 / 400 = 77.5% >= 75%
    expect(within(table).getByRole("cell", { name: "Shoulder, Monday, estimated 400 AU" })).toHaveAttribute("data-level", "very_high");
    expect(within(table).getByRole("cell", { name: "Quadriceps, Tuesday, estimated 250 AU" })).toHaveAttribute("data-level", "high");
    expect(within(table).getByRole("cell", { name: "Quadriceps, Monday, estimated 100 AU" })).toHaveAttribute("data-level", "moderate");
    expect(within(table).getByRole("cell", { name: "Shoulder, Wednesday, estimated 0 AU" })).toHaveAttribute("data-level", "rest");
    const missing = within(table).getByRole("cell", { name: "Chest, Wednesday, not available" });
    expect(missing).toHaveAttribute("data-level", "none");
    expect(missing).toHaveTextContent("–");

    const legend = screen.getByRole("list", { name: "Load levels" });
    expect(within(legend).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["Rest", "Low", "Mod", "High", "V. high"]);
    expect(screen.getByText(new RegExp(HEATMAP_LEGEND))).toBeInTheDocument();
    // AC2.4: the grid's numbers carry a confidence and a source, once for the card.
    const indicator = screen.getByTestId("heatmap-confidence");
    expect(indicator).toHaveTextContent(`${HEATMAP_CONFIDENCE_NOTE}:`);
    expect(within(indicator).getByText("Medium confidence")).toBeInTheDocument();
    expect(within(indicator).getByText("Reported by you")).toBeInTheDocument();
    expect(gridMax(ROWS)).toBe(400);
    expect(gridMax([{ id: "x", name: "x", shortName: "x", values: [null, null] }])).toBe(0);
    expect(await runAxe(container)).toHaveNoViolations();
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
        confidenceNote="Confidence for the shown week"
        notice={<span>{"1 of the 4 weeks couldn't be fetched."}</span>}
      />,
    );
    // No sessions: the slot still says so instead of disappearing.
    const indicator = screen.getByTestId("heatmap-confidence");
    expect(indicator).toHaveTextContent("Confidence for the shown week:");
    expect(within(indicator).getByText("Confidence not available")).toBeInTheDocument();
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
