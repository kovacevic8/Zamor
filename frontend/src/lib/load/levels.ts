/**
 * Load levels (docs/DESIGN.md sections 1.4 and 16.9). A level describes a region **compared
 * with the athlete's own highest region in the shown week or the logged weeks among the 4
 * before it** (`lib/load/reference.ts`), never on an absolute scale: very high is at least 75%
 * of that reference, high at least 50%, moderate at least 25%, low anything above zero, and rest
 * exactly zero (printed "None": no estimate, which is not the same as a rest day; a day that was
 * not logged or an activity that was not matched also gives zero). Without an earlier week the reference is the week's own largest region. Levels
 * colour the body map and the pills, but the word is always printed too (AC2.5).
 */

export type LoadLevel = "rest" | "low" | "moderate" | "high" | "very_high";

export const LOAD_LEVELS: readonly LoadLevel[] = ["rest", "low", "moderate", "high", "very_high"];

export const LOAD_LEVEL_LABELS: Record<LoadLevel, string> = {
  rest: "None",
  low: "Low",
  moderate: "Moderate",
  high: "High",
  very_high: "Very high",
};

/** Short forms for tight legends (the heatmap, step 2). */
export const LOAD_LEVEL_SHORT_LABELS: Record<LoadLevel, string> = {
  rest: "None",
  low: "Low",
  moderate: "Mod",
  high: "High",
  very_high: "V. high",
};

/**
 * One- or two-letter codes printed in each heat-map cell (2026-12-04), so a cell's level never
 * rests on its shade alone (neighbouring shades differ by only about 1.5-2:1). The grid's key
 * pairs each code with its word; the cell's accessible name carries the word, so the code is
 * hidden from assistive tech.
 */
export const LOAD_LEVEL_CODES: Record<LoadLevel, string> = {
  rest: "N",
  low: "L",
  moderate: "M",
  high: "H",
  very_high: "VH",
};

/**
 * The legend sentence when no earlier week exists; with earlier weeks it is
 * `levelLegend(weeks)` from `lib/load/reference.ts`. A level word or colour always sits next
 * to one of the two.
 */
export const LEVEL_LEGEND_TEXT = "relative to your other regions this week";

/** Thresholds as a share of the reference (`lib/load/reference.ts`). */
export const LEVEL_THRESHOLDS = { very_high: 0.75, high: 0.5, moderate: 0.25 } as const;

/** The level of `value` given the reference `max` it is compared with. */
export function loadLevel(value: number | null | undefined, max: number): LoadLevel {
  if (value === null || value === undefined || !Number.isFinite(value) || value <= 0) return "rest";
  if (max <= 0) return "rest";
  const share = value / max;
  if (share >= LEVEL_THRESHOLDS.very_high) return "very_high";
  if (share >= LEVEL_THRESHOLDS.high) return "high";
  if (share >= LEVEL_THRESHOLDS.moderate) return "moderate";
  return "low";
}

/** The CSS token behind each level, for inline SVG fills and bars. */
export const LOAD_LEVEL_FILL: Record<LoadLevel, string> = {
  rest: "var(--load-rest)",
  low: "var(--load-low)",
  moderate: "var(--load-moderate)",
  high: "var(--load-high)",
  very_high: "var(--load-very-high)",
};

/** Tailwind classes for a swatch or pill of each level (background plus readable text). */
export const LOAD_LEVEL_CLASSES: Record<LoadLevel, string> = {
  rest: "bg-load-rest text-on-load-rest",
  low: "bg-load-low text-on-load-low",
  moderate: "bg-load-moderate text-on-load-moderate",
  high: "bg-load-high text-on-load-high",
  very_high: "bg-load-very-high text-on-load-very-high",
};
