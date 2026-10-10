/**
 * Deltas and number formatting for the landing page: the app's own formatters (docs/DESIGN.md
 * section 1.3: nearest 5%, "about the same" under 5%, typographic minus) pinned to the
 * design's English figures (`EXAMPLE_LOCALE`), never the device locale. Section 9's table
 * holds the raw inputs, so the shoulder's +38% reads "+40% vs last week" on the page.
 */
import {
  changePct,
  describeOverallChange,
  formatAu,
  formatAuNumber,
  formatDeltaVsLastWeek,
  formatPct,
  formatSignedPct,
} from "@/lib/load/format";
import { EXAMPLE_LOCALE } from "./exampleWeek";

/** `1240` -> `1,240 AU`, always in the design's locale. */
export function formatExampleAu(value: number | null | undefined): string {
  return formatAu(value, EXAMPLE_LOCALE);
}

/** `1240` -> `1,240`. */
export function formatExampleNumber(value: number | null | undefined): string {
  return formatAuNumber(value, EXAMPLE_LOCALE);
}

/** `52.02` -> `52%`. */
export function formatExamplePct(pct: number | null | undefined): string {
  return formatPct(pct, EXAMPLE_LOCALE);
}

/** Percentage change between two totals, unrounded; null without a baseline. */
export function exampleDeltaPct(current: number, previous: number | null | undefined): number | null {
  return changePct(current, previous);
}

/** `37.9` -> `+40%`, `-5.96` -> `−5%`, `3` -> `0%`; null when there is no baseline (the app's rounding). */
export function formatExampleSignedPct(pct: number | null | undefined): string | null {
  return formatSignedPct(pct, EXAMPLE_LOCALE);
}

/**
 * The delta line of a region or the week (docs/DESIGN.md section 1.3), through the app's
 * shared formatter: 37.9 -> "+40% vs last week", -5.96 -> "−5% vs last week",
 * 3 -> "about the same as last week". Null when there is nothing to compare against.
 */
export function formatExampleDelta(pct: number | null | undefined): string | null {
  return formatDeltaVsLastWeek(pct, EXAMPLE_LOCALE);
}

/** The overall-load pill (section 4): "Above last week · +20%", "Below last week · −10%", "About the same as last week". */
export function describeExampleOverall(pct: number | null | undefined): string | null {
  return describeOverallChange(pct, EXAMPLE_LOCALE);
}
