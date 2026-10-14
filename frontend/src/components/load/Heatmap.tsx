"use client";

import { useEffect, useRef, useState } from "react";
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
/** Shown under the grid only while it is wider than its card (very narrow screens). */
export const HEATMAP_SCROLL_HINT = "Swipe sideways to see every column";

/** True while the element's content is wider than the element itself. */
function useOverflowsX<T extends HTMLElement>(): [React.RefObject<T | null>, boolean] {
  const ref = useRef<T>(null);
  const [overflows, setOverflows] = useState(false);
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const measure = () => setOverflows(element.scrollWidth > element.clientWidth + 1);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [ref, overflows];
}

/** The level of each cell is relative to the largest cell of the whole grid (docs/DESIGN.md section 6). */
export function gridMax(rows: HeatmapRow[]): number {
  return Math.max(0, ...rows.flatMap((row) => row.values.flatMap((value) => (value === null ? [] : [value]))));
}

/**
 * The Trends heatmap: rows are regions, columns days or weeks, each cell coloured by its level
 * relative to the largest cell and printing its number, with "<region>, <column>, estimated
 * N AU" as its accessible name. Compact cells fit the whole week at 375px; on anything
 * narrower the grid scrolls sideways inside the card with the region column sticky, a fade on
 * the right edge and a one-line hint.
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
  const [scrollerRef, overflows] = useOverflowsX<HTMLDivElement>();
  return (
    <Card as="section" aria-labelledby="heatmap-heading" className="flex flex-col gap-3">
      <h2 id="heatmap-heading" className="text-lg leading-snug font-bold tracking-tight">
        {heading}
      </h2>
      {/*
        `relative`: the cells' sr-only text is absolutely positioned, so without a positioned
        scroller it would sit at the document level and widen the page past 375px. The scroller
        is focusable and named so the grid can be scrolled sideways from the keyboard (axe
        `scrollable-region-focusable`).
      */}
      <div className="relative -mx-4">
      <div
        ref={scrollerRef}
        className="scrollbar-none relative overflow-x-auto rounded-chip px-4"
        tabIndex={0}
        role="region"
        aria-label={`${heading}, scrolls sideways`}
      >
        <table className="w-full min-w-[19rem] table-fixed border-separate border-spacing-0.5 text-[10px] tabular-nums sm:text-[11px] lg:text-xs">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr>
              <th scope="col" className="sticky left-0 z-[1] w-[4.75rem] bg-surface pr-1 pb-1 text-left font-semibold text-muted sm:w-24 lg:w-32">
                Region
              </th>
              {columns.map((column) => (
                <th key={column.key} scope="col" className="px-0 pb-1 font-semibold text-muted">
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
                  className="sticky left-0 z-[1] truncate bg-surface pr-1 text-left font-semibold whitespace-nowrap"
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
                        "h-7 rounded-[4px] px-0 text-center whitespace-nowrap lg:h-8",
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
      {overflows ? (
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-y-0 right-0 w-8 bg-gradient-to-l from-surface to-transparent"
        />
      ) : null}
      </div>
      {overflows ? (
        <p className="-mt-1 flex items-center gap-1 text-xs text-muted" data-testid="heatmap-scroll-hint">
          {HEATMAP_SCROLL_HINT} <span aria-hidden="true">→</span>
        </p>
      ) : null}
      <div className="flex flex-col gap-1.5 border-t border-border pt-3 text-xs text-muted">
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
