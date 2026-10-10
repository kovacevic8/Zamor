/**
 * Load levels (docs/DESIGN.md section 1.4). A level describes a region **relative to the
 * athlete's other regions in the shown period**, never on an absolute scale: very high is at
 * least 75% of the largest region's total, high at least 50%, moderate at least 25%, low
 * anything above zero, and rest exactly zero. Levels colour the body map and the pills, but the
 * word or the number is always printed too (AC2.5).
 */

export type LoadLevel = "rest" | "low" | "moderate" | "high" | "very_high";

export const LOAD_LEVELS: readonly LoadLevel[] = ["rest", "low", "moderate", "high", "very_high"];

export const LOAD_LEVEL_LABELS: Record<LoadLevel, string> = {
  rest: "Rest",
  low: "Low",
  moderate: "Moderate",
  high: "High",
  very_high: "Very high",
};

/** Short forms for tight legends (the heatmap, step 2). */
export const LOAD_LEVEL_SHORT_LABELS: Record<LoadLevel, string> = {
  rest: "Rest",
  low: "Low",
  moderate: "Mod",
  high: "High",
  very_high: "V. high",
};

/** The legend sentence that every level word or colour must sit next to. */
export const LEVEL_LEGEND_TEXT = "relative to your other regions this week";

/** Thresholds as a share of the largest value in the period. */
export const LEVEL_THRESHOLDS = { very_high: 0.75, high: 0.5, moderate: 0.25 } as const;

/** The level of `value` given the largest value `max` in the same period. */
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
