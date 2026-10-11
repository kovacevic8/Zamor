/**
 * Weekly serve totals (docs/LOAD_MODEL.md section 9): a reported count in serves, not AU and
 * not an estimate. Shown as a training-volume descriptor relative to the athlete's own weeks,
 * never as risk and never against a "safe" number.
 */
import { SAME_THRESHOLD_PCT, formatDeltaVsLastWeek } from "@/lib/load/format";
import { resolveLocale } from "@/lib/locale";

/** `80` -> `"80 serves"`, `1` -> `"1 serve"` (device locale grouping). */
export function formatServes(count: number, locale?: string): string {
  const text = new Intl.NumberFormat(resolveLocale(locale), { maximumFractionDigits: 0 }).format(count);
  return count === 1 ? `${text} serve` : `${text} serves`;
}

/** "+15% vs last week" / "about the same as last week" / null without a baseline. */
export function describeServesVsLastWeek(pct: number | null | undefined): string | null {
  const text = formatDeltaVsLastWeek(pct);
  return text ? `${text.charAt(0).toUpperCase()}${text.slice(1)}` : null;
}

/**
 * The Phase 2 baseline wording for counts (section 9.2): "About 20% fewer than your average of
 * the last 4 weeks", "About 15% more than ...", "About the same as ..."; null without a baseline.
 */
export function describeServesVs4Weeks(pct: number | null | undefined, locale?: string): string | null {
  if (pct === null || pct === undefined || !Number.isFinite(pct)) return null;
  if (Math.abs(pct) < SAME_THRESHOLD_PCT) return "About the same as your average of the last 4 weeks";
  const rounded = Math.round(Math.abs(pct) / 5) * 5;
  const amount = new Intl.NumberFormat(resolveLocale(locale), { maximumFractionDigits: 0 }).format(rounded);
  return `About ${amount}% ${pct > 0 ? "more" : "fewer"} than your average of the last 4 weeks`;
}
