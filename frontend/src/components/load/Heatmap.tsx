import { Card, ConfidenceDots, SourceBadge } from "@/components/ui";
import type { Source } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatAu, formatAuNumber } from "@/lib/load/format";
import { LOAD_LEVELS, LOAD_LEVEL_CLASSES, LOAD_LEVEL_SHORT_LABELS, loadLevel } from "@/lib/load/levels";

export type HeatmapColumn = {
  key: string;
  /** The printed header ("Tue", "5 Oct"). */
  label: string;
  /** The accessible name of the column ("Tuesday", "week of Mon 5 Oct"). */
  name: string;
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
  /** The shown week's confidence (0..1 or null), shown once for the whole grid (AC2.4). */
  confidence: number | null | undefined;
  /** The shown week's source (`WeeklySummary.source`), shown next to the confidence. */
  source: Source | null | undefined;
  /** What the indicator refers to; defaults to "Confidence and source for this week". */
  confidenceNote?: string;
};

export const HEATMAP_LEGEND = "Levels are relative to the largest cell in the grid.";
export const HEATMAP_CONFIDENCE_NOTE = "Confidence and source for this week";

/** The level of each cell is relative to the largest cell of the whole grid (docs/DESIGN.md section 6). */
export function gridMax(rows: HeatmapRow[]): number {
  return Math.max(0, ...rows.flatMap((row) => row.values.flatMap((value) => (value === null ? [] : [value]))));
}

/**
 * The Trends heatmap: rows are regions, columns days or weeks, each cell coloured by its level
 * relative to the largest cell and printing its number, with "<region>, <column>, estimated
 * N AU" as its accessible name. Scrolls horizontally inside the card at 375px with the region
 * column sticky.
 */
export function Heatmap({
  rows,
  columns,
  heading,
  caption,
  notice,
  confidence,
  source,
  confidenceNote = HEATMAP_CONFIDENCE_NOTE,
}: HeatmapProps) {
  const max = gridMax(rows);
  return (
    <Card as="section" aria-labelledby="heatmap-heading" className="flex flex-col gap-3">
      <h2 id="heatmap-heading" className="text-lg font-bold">
        {heading}
      </h2>
      {/*
        `relative`: the cells' sr-only text is absolutely positioned, so without a positioned
        scroller it would sit at the document level and widen the page past 375px. The scroller
        is focusable and named so the grid can be scrolled sideways from the keyboard (axe
        `scrollable-region-focusable`).
      */}
      <div
        className="scrollbar-none relative -mx-4 overflow-x-auto rounded-chip px-4"
        tabIndex={0}
        role="region"
        aria-label={`${heading}, scrolls sideways`}
      >
        <table className="w-full min-w-[30rem] border-separate border-spacing-0.5 text-[11px] tabular-nums">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr>
              <th scope="col" className="sticky left-0 z-[1] bg-surface pr-2 text-left font-semibold text-muted">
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
                  className="sticky left-0 z-[1] bg-surface pr-2 text-left font-semibold whitespace-nowrap"
                >
                  <span aria-hidden="true">{row.shortName}</span>
                  <span className="sr-only">{row.name}</span>
                </th>
                {row.values.map((value, index) => {
                  const column = columns[index];
                  const level = value === null ? "rest" : loadLevel(value, max);
                  return (
                    <td
                      key={column?.key ?? String(index)}
                      className={cn(
                        "h-7 min-w-9 rounded-[4px] text-center",
                        value === null ? "border border-dashed border-border bg-surface text-muted" : LOAD_LEVEL_CLASSES[level],
                      )}
                      data-level={value === null ? "none" : level}
                    >
                      <span aria-hidden="true">{value === null ? "–" : formatAuNumber(value)}</span>
                      <span className="sr-only">
                        {row.name}, {column?.name ?? ""}, {value === null ? "not available" : `estimated ${formatAu(value)}`}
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
        <ul className="flex flex-wrap gap-x-3 gap-y-1" aria-label="Load levels">
          {LOAD_LEVELS.map((level) => (
            <li key={level} className="inline-flex items-center gap-1.5">
              <span aria-hidden="true" className={cn("inline-block h-3 w-3 rounded-sm border border-border", LOAD_LEVEL_CLASSES[level])} />
              <span>{LOAD_LEVEL_SHORT_LABELS[level]}</span>
            </li>
          ))}
        </ul>
        <p>{HEATMAP_LEGEND} Every cell prints its estimate in AU.</p>
        <p className="flex flex-wrap items-center gap-1.5" data-testid="heatmap-confidence">
          <span>{confidenceNote}:</span>
          <ConfidenceDots value={confidence} />
          {source ? <SourceBadge source={source} /> : null}
        </p>
      </div>
      {notice ? <div className="text-sm">{notice}</div> : null}
    </Card>
  );
}
