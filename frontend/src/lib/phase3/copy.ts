/**
 * Athlete-facing wording for the check-in and the soreness log (docs/SAFETY_AND_LANGUAGE.md):
 * ratings are the athlete's own and are only ever compared with the athlete's own usual; no
 * "good" / "bad", no advice, no alarm framing. The professional-help message itself is never
 * written here: it comes from the API (`SorenessGuidance.message`) and is rendered verbatim.
 */
import type { GuidanceReason, SorenessKind, VsUsual, WellnessCheckin, WellnessMetric } from "./types";

export type WellnessMetricSpec = {
  key: WellnessMetric;
  /** Row label on the card. */
  label: string;
  /** Short form for the collapsed line and the "vs your usual" text. */
  short: string;
};

/** The four metrics in response order (docs/ROADMAP.md Phase 3: sleep quality, fatigue, stress, soreness). */
export const WELLNESS_METRICS: readonly WellnessMetricSpec[] = [
  { key: "sleep_quality", label: "Sleep quality", short: "Sleep" },
  { key: "fatigue", label: "Fatigue", short: "Fatigue" },
  { key: "stress", label: "Stress", short: "Stress" },
  { key: "soreness", label: "Soreness", short: "Soreness" },
];

export const SCALE_MIN = 1;
export const SCALE_MAX = 7;
/** Plain anchors for every 1-7 row; the same words for every metric, so nothing reads as a score. */
export const SCALE_HINT = "1 = very low · 7 = very high";
export const NOTE_MAX_CHARS = 500;

export const SEVERITY_MIN = 0;
export const SEVERITY_MAX = 10;
export const SEVERITY_HINT = "0 = none · 10 = very intense";

export const SORENESS_KIND_LABELS: Record<SorenessKind, string> = {
  soreness: "Soreness",
  pain: "Pain",
};

/** Why the API's guidance applies, in plain words (`SorenessGuidance.reasons`). */
export const GUIDANCE_REASON_LABELS: Record<GuidanceReason, string> = {
  severe: "severe pain",
  persistent: "pain on 3 or more consecutive days",
};

/** "severe pain" / "severe pain and pain on 3 or more consecutive days"; unknown reasons are shown as sent. */
export function describeGuidanceReasons(reasons: readonly string[]): string {
  const words = reasons.map((reason) => (GUIDANCE_REASON_LABELS as Record<string, string | undefined>)[reason] ?? reason);
  if (words.length <= 1) return words[0] ?? "";
  return `${words.slice(0, -1).join(", ")} and ${words[words.length - 1] ?? ""}`;
}

export const GUIDANCE_REASONS_PREFIX = "Shown because of";

/** Shown while the API has no 28-day mean to compare with (fewer than three logged days). */
export const NO_BASELINE_YET = "Log a few more days to compare with your usual";

/**
 * "Sleep: about your usual · Fatigue: above your usual"; metrics without a baseline are left
 * out, and null when none has one.
 */
export function describeVsUsual(vsUsual: Partial<Record<WellnessMetric, VsUsual | null>>): string | null {
  const parts = WELLNESS_METRICS.flatMap((metric) => {
    const value = vsUsual[metric.key];
    return value ? [`${metric.short}: ${value}`] : [];
  });
  return parts.length > 0 ? parts.join(" · ") : null;
}

/** The collapsed line's numbers: "5 · 3 · 2 · 4" (sleep · fatigue · stress · soreness). */
export function formatCheckinValues(checkin: Pick<WellnessCheckin, WellnessMetric>): string {
  return WELLNESS_METRICS.map((metric) => String(checkin[metric.key])).join(" · ");
}

/** Accessible version of the collapsed line: "Sleep quality 5, Fatigue 3, Stress 2, Soreness 4". */
export function describeCheckinValues(checkin: Pick<WellnessCheckin, WellnessMetric>): string {
  return WELLNESS_METRICS.map((metric) => `${metric.label} ${String(checkin[metric.key])}`).join(", ");
}

/** "3 of 10" for a severity, "5 of 7" for a rating: the number never stands alone for assistive tech. */
export function describeRating(value: number, max: number): string {
  return `${String(value)} of ${String(max)}`;
}
