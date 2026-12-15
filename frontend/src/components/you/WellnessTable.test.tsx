import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { WellnessCheckin } from "@/lib/phase3/types";
import { runAxe } from "@/test/axe";
import { WELLNESS_RANGE_FIXTURE, baselinesAsOf, checkinWithUsual, sleepSummaryAsOf } from "@/test/phase3Fixtures";
import { BANNED_WORDING } from "@/test/wording";
import { MEAN_ROW_LABEL, NO_CHECKINS_MESSAGE, WellnessTable } from "./WellnessTable";

const TODAY = "2026-10-10";

function rows(hours: ReadonlyArray<number | null>): WellnessCheckin[] {
  const items: WellnessCheckin[] = [];
  hours.forEach((sleep_hours, index) => {
    const date = `2026-10-0${String(index + 1)}`;
    items.push(checkinWithUsual(date, { sleep_quality: 5, fatigue: 3, stress: 2, soreness: 4, sleep_hours, note: null }, items));
  });
  return items;
}

function headers() {
  return within(screen.getByTestId("wellness-table")).getAllByRole("columnheader").map((cell) => cell.textContent);
}

describe("WellnessTable", () => {
  it("has no hours column while no shown day has hours slept", async () => {
    const { items, baselines, sleep } = WELLNESS_RANGE_FIXTURE;
    const { container } = render(<WellnessTable items={items} baselines={baselines} sleep={sleep} onDelete={vi.fn()} />);
    expect(headers()).toEqual(["SleepSleep quality", "FatigueFatigue", "StressStress", "SorenessSoreness", "Actions"].flatMap((text, index) => (index === 0 ? ["Date", text] : [text])));
    expect(screen.queryByTestId("wellness-hours")).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: /Hours slept/ })).not.toBeInTheDocument();
    const firstRow = within(screen.getByTestId("wellness-table")).getAllByTestId("wellness-row")[0]!;
    // Four ratings and the delete cell.
    expect(within(firstRow).getAllByRole("cell")).toHaveLength(5);
    expect(within(screen.getByTestId("wellness-means")).getAllByRole("cell")).toHaveLength(5);
    expect(screen.getByTestId("wellness-table")).not.toHaveTextContent(/ h\b/);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("adds a Slept column once any row has hours, with a dash for a day without them and the 28-day mean in the mean row", async () => {
    const items = rows([7.5, null, 8, 6.5]);
    const sleep = sleepSummaryAsOf(items, TODAY);
    expect(sleep.mean_28d).toBe(7.33);
    const { container } = render(<WellnessTable items={items} baselines={baselinesAsOf(items, TODAY)} sleep={sleep} onDelete={vi.fn()} />);
    const table = screen.getByTestId("wellness-table");
    // After the four ratings, before the actions; "Slept" on screen, "Hours slept" for assistive tech.
    expect(headers()).toEqual(["Date", "SleepSleep quality", "FatigueFatigue", "StressStress", "SorenessSoreness", "SleptHours slept", "Actions"]);
    expect(within(table).getByRole("columnheader", { name: "Hours slept" })).toHaveAttribute("title", "Hours slept");
    // Newest first; a day without hours shows a dash, never 0.
    expect(within(table).getAllByTestId("wellness-hours").map((cell) => cell.textContent)).toEqual(["6.5 h", "8 h", "–", "7.5 h"]);
    const newest = within(table).getAllByTestId("wellness-row")[0]!;
    expect(newest).toHaveTextContent("Sun 4 Oct");
    expect(within(newest).getAllByRole("cell").slice(0, 5).map((cell) => cell.textContent)).toEqual(["5", "3", "2", "4", "6.5 h"]);

    const means = within(table).getByTestId("wellness-means");
    expect(means).toHaveTextContent(MEAN_ROW_LABEL);
    // The athlete's own 28-day mean of hours, to one decimal, under the hours column.
    expect(within(means).getAllByRole("cell").map((cell) => cell.textContent)).toEqual(["5.0", "3.0", "2.0", "4.0", "7.3 h", ""]);
    // Numbers only: no target, verdict or colour on the hours.
    expect(table.textContent).not.toMatch(BANNED_WORDING);
    expect(table.textContent).not.toMatch(/recommended|target|enough|too (little|much)/i);
    for (const cell of within(table).getAllByTestId("wellness-hours")) expect(cell.className).not.toMatch(/error|red|green|success|warning/);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows a dash in the mean row when the API has no 28-day mean of hours, or no summary was passed", () => {
    // Two days with hours: under the three a mean needs.
    const items = rows([7.5, 8]);
    const sleep = sleepSummaryAsOf(items, TODAY);
    expect(sleep).toMatchObject({ mean_28d: null, days_logged: 2 });
    const { rerender } = render(<WellnessTable items={items} baselines={baselinesAsOf(items, TODAY)} sleep={sleep} />);
    const meanCells = () => within(screen.getByTestId("wellness-means")).getAllByRole("cell").map((cell) => cell.textContent);
    // Read-only (no delete column): four means and the hours cell.
    expect(meanCells()).toEqual(["–", "–", "–", "–", "–"]);
    rerender(<WellnessTable items={items} baselines={baselinesAsOf(items, TODAY)} />);
    expect(meanCells()).toEqual(["–", "–", "–", "–", "–"]);
    rerender(<WellnessTable items={items} baselines={baselinesAsOf(items, TODAY)} sleep={null} />);
    expect(meanCells()).toEqual(["–", "–", "–", "–", "–"]);
    expect(headers()).toEqual(["Date", "SleepSleep quality", "FatigueFatigue", "StressStress", "SorenessSoreness", "SleptHours slept"]);
  });

  it("does not show the column for a 28-day mean alone: it follows the rows on screen", () => {
    const items = rows([null, null, null]);
    render(<WellnessTable items={items} baselines={baselinesAsOf(items, TODAY)} sleep={{ mean_7d: null, days_7d: 0, mean_28d: 7.5, sd_28d: 0.5, days_logged: 20 }} />);
    expect(screen.queryByRole("columnheader", { name: "Hours slept" })).not.toBeInTheDocument();
    expect(screen.getByTestId("wellness-means")).not.toHaveTextContent("7.5 h");
  });

  it("keeps the delete button's description in step with the row, hours included", async () => {
    const user = userEvent.setup();
    const onDelete = vi.fn();
    const items = rows([7.5]);
    render(<WellnessTable items={items} baselines={baselinesAsOf(items, TODAY)} sleep={sleepSummaryAsOf(items, TODAY)} onDelete={onDelete} />);
    const button = screen.getByRole("button", { name: "Delete check-in for Thu 1 Oct" });
    expect(button).toHaveAttribute("title", "Sleep quality 5 of 7, Fatigue 3 of 7, Stress 2 of 7, Soreness 4 of 7, Hours slept 7.5 h");
    await user.click(button);
    expect(onDelete).toHaveBeenCalledWith(items[0]);
  });

  it("says so when nothing is logged", () => {
    render(<WellnessTable items={[]} baselines={[]} sleep={null} />);
    expect(screen.getByText(NO_CHECKINS_MESSAGE)).toBeInTheDocument();
    expect(screen.queryByTestId("wellness-table")).not.toBeInTheDocument();
  });
});
