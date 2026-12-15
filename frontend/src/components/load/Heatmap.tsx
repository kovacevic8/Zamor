import { Card, SourceBadge } from "@/components/ui";
import { METHODS } from "@/lib/load/method";
import { LoadInfo } from "./LoadInfo";
import type { Source } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { EXPERT_WEIGHTS_BASIS } from "@/lib/load/basis";
import { DAY_STATE_LABEL, DAY_STATE_MARK, type DayState } from "@/lib/load/coverage";
import { LOAD_LEVELS, LOAD_LEVEL_CLASSES, LOAD_LEVEL_CODES, LOAD_LEVEL_LABELS, LOAD_LEVEL_SHORT_LABELS, loadLevel } from "@/lib/load/levels";

export type HeatmapColumn = {
  key: string;
  /** The printed header ("Tue", "5 Oct"). */
  label: string;
  /** The accessible name of the column ("Tuesday", "week of Mon 5 Oct"). */
  name: string;
  /**
   * A day column without a session: a rest day, a day not logged or a day still to come
   * (`dayStateOf`). Its cells print the day's mark ("Rest", "–", "·", as on the day bars) instead
   * of "0", which would read as a trained day with no load.
   */
  state?: Exclude<DayState, "logged">;
};

export type HeatmapRow = {
  id: string;
  /** Full name, the row header's accessible name. */
  name: string;
  /** Printed in the sticky first column. */
  shortName: string;
  /** One per column; null when that cell's week is not available. */
  values: Array<number | null>;
};

type HeatmapProps = {
  rows: HeatmapRow[];
  columns: HeatmapColumn[];
  /** Visible heading of the card. */
  heading: string;
  /** The table caption for assistive tech. */
  caption: string;
  /** A one-line notice under the grid (a failed week, loading). */
  notice?: React.ReactNode;
  /** The shown week's confidence (0..1 or null): kept for the info control, no longer printed. */
  confidence: number | null | undefined;
  /** The shown week's source (`WeeklySummary.source`), shown next to the confidence. */
  source: Source | null | undefined;
  /** What the grid's estimates rest on, said once under it (`describeRegionBasis`). */
  basis?: string;
  /**
   * What every cell is compared with: the athlete's highest region-day (week grid) or region
   * week (4-weeks grid) of recent weeks (`lib/load/reference.ts`). Omitted or 0: the largest
   * cell of the grid.
   */
  reference?: number;
};

/** The level of each cell is relative to the largest cell of the whole grid (docs/DESIGN.md section 6). */
export function gridMax(rows: HeatmapRow[]): number {
  return Math.max(0, ...rows.flatMap((row) => row.values.flatMap((value) => (value === null ? [] : [value]))));
}

/**
 * The Trends heatmap: rows are regions, columns days or weeks, each cell shaded by its level
 * against the athlete's own reference. No number is printed in a cell (medical-biomechanics
 * review 4.2, 2026-12-04): a percentage of an unvalidated estimate per cell reads as more precise
 * than it is. Each cell prints a short level code ("L", "M", "H", "VH", "N" for none; aria-hidden,
 * keyed under the grid) and its accessible name is "<region>, <column>, <level>", so the shade is
 * never the only cue (neighbouring shades differ by only about 1.5-2:1); one info control for the grid (AC7b.13) gives the method and source and links to
 * the Science page. Under the grid: the level swatches as short labels, no sentences (owner,
 * 2026-12-03). Scrolls horizontally inside the card at 375px with the region column sticky.
 */
export function Heatmap({
  rows,
  columns,
  heading,
  caption,
  notice,
  confidence,
  source,
  basis = EXPERT_WEIGHTS_BASIS,
  reference,
}: HeatmapProps) {
  // Never below the grid's own largest cell, so a level is never above "Very high" by accident.
  const max = Math.max(gridMax(rows), reference ?? 0);
  return (
    <Card as="section" aria-labelledby="heatmap-heading" className="flex flex-col gap-3" data-load-info-scope="">
      <div className="flex flex-wrap items-center justify-between">
        <h2 id="heatmap-heading" className="text-lg font-bold">
          {heading}
        </h2>
        <LoadInfo name={heading} method={METHODS.heatmap} confidence={confidence} basis={basis} source={source ?? null} anchor="trends" />
      </div>
      {/*
        `relative`: the cells' sr-only text is absolutely positioned, so without a positioned
        scroller it would sit at the document level and widen the page past 375px. The scroller
        is focusable and named so the grid can be scrolled sideways from the keyboard (axe
        `scrollable-region-focusable`).
      */}
      <div
        className="scrollbar-none relative -mx-4 overflow-x-auto rounded-chip px-4 lg:mx-0 lg:px-0"
        tabIndex={0}
        role="region"
        aria-label={`${heading}, scrolls sideways`}
      >
        <table className="w-full min-w-[30rem] border-separate border-spacing-0.5 text-[11px] tabular-nums">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr>
              <th scope="col" className="sticky left-0 z-[1] bg-surface-solid pr-2 text-left font-semibold text-muted">
                Region
              </th>
              {columns.map((column) => (
                <th key={column.key} scope="col" className="px-0.5 font-semibold text-muted">
                  <span aria-hidden="true">{column.label}</span>
                  <span className="sr-only">{column.name}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <th
                  scope="row"
                  title={row.name}
                  className="sticky left-0 z-[1] bg-surface-solid pr-2 text-left font-semibold whitespace-nowrap"
                >
                  <span aria-hidden="true">{row.shortName}</span>
                  <span className="sr-only">{row.name}</span>
                </th>
                {row.values.map((value, index) => {
                  const column = columns[index];
                  const level = value === null ? "rest" : loadLevel(value, max);
                  // A day without a session and nothing in the cell: the day's state, not a level.
                  const dayState = column?.state && !value ? column.state : null;
                  if (dayState) {
                    return (
                      <td
                        key={column?.key ?? String(index)}
                        className="h-7 min-w-9 rounded-[4px] border border-dashed border-border bg-surface text-center text-muted"
                        data-level="none"
                        data-day-state={dayState}
                      >
                        <span aria-hidden="true">{DAY_STATE_MARK[dayState]}</span>
                        <span className="sr-only">
                          {row.name}, {column?.name ?? ""}, {DAY_STATE_LABEL[dayState].toLowerCase()}
                        </span>
                      </td>
                    );
                  }
                  return (
                    <td
                      key={column?.key ?? String(index)}
                      className={cn(
                        "h-7 min-w-9 rounded-[4px] text-center",
                        value === null ? "border border-dashed border-border bg-surface text-muted" : LOAD_LEVEL_CLASSES[level],
                      )}
                      data-level={value === null ? "none" : level}
                    >
                      {/* The level code, so the shade is never the only cue; the word is in the accessible name. */}
                      <span aria-hidden="true" className="font-semibold" data-testid="heatmap-level-code">
                        {value === null ? "–" : LOAD_LEVEL_CODES[level]}
                      </span>
                      <span className="sr-only">
                        {row.name}, {column?.name ?? ""}, {value === null ? "not available" : LOAD_LEVEL_LABELS[level].toLowerCase()}
                      </span>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-col gap-1 text-xs text-muted">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <ul className="flex flex-wrap gap-x-3 gap-y-1" aria-label="Load levels">
          {LOAD_LEVELS.map((level) => (
            <li key={level} className="inline-flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className={cn("inline-flex h-4 min-w-5 items-center justify-center rounded-sm border border-border px-0.5 text-[10px] font-semibold", LOAD_LEVEL_CLASSES[level])}
              >
                {LOAD_LEVEL_CODES[level]}
              </span>
              <span>{LOAD_LEVEL_SHORT_LABELS[level]}</span>
            </li>
          ))}
          {/* The key of the marks in the columns of days without a session ("Rest" names itself). */}
          {(["not_logged", "upcoming"] as const)
            .filter((state) => columns.some((column) => column.state === state))
            .map((state) => (
              <li key={state} className="inline-flex items-center gap-1.5" data-testid="heatmap-day-state-key">
                <span aria-hidden="true">{DAY_STATE_MARK[state]}</span>
                <span>{DAY_STATE_LABEL[state]}</span>
              </li>
            ))}
        </ul>
        </div>
        <p className="flex flex-wrap items-center gap-1.5" data-testid="heatmap-basis">
          <span>{basis}</span>
          {source ? <SourceBadge source={source} /> : null}
        </p>
      </div>
      {notice ? <div className="text-sm">{notice}</div> : null}
    </Card>
  );
}
