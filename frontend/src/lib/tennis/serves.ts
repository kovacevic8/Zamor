/**
 * Weekly serve totals (docs/LOAD_MODEL.md section 9): a reported count in serves, not AU and
 * not an estimate. Shown as a training-volume descriptor relative to the athlete's own weeks,
 * never as risk and never against a "safe" number.
 */
import { SAME_THRESHOLD_PCT, formatDeltaVsLastWeek, fourWeekBaselinePhrase } from "@/lib/load/format";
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
export function describeServesVs4Weeks(pct: number | null | undefined, locale?: string, weeks?: number | null): string | null {
  if (pct === null || pct === undefined || !Number.isFinite(pct)) return null;
  // With fewer than four logged weeks the baseline says how many it is built from.
  const baseline = fourWeekBaselinePhrase(weeks);
  if (Math.abs(pct) < SAME_THRESHOLD_PCT) return `About the same as ${baseline}`;
  const rounded = Math.round(Math.abs(pct) / 5) * 5;
  const amount = new Intl.NumberFormat(resolveLocale(locale), { maximumFractionDigits: 0 }).format(rounded);
  return `About ${amount}% ${pct > 0 ? "more" : "fewer"} than ${baseline}`;
}

// --- Match play counts (2026-12-02) -----------------------------------------------------------

/** `5` -> `"5 sets"`, `1` -> `"1 set"`. */
export function formatSets(count: number): string {
  return count === 1 ? "1 set" : `${String(count)} sets`;
}

/** `"1 game"`, `"23 games"`. */
export function formatGames(count: number): string {
  return count === 1 ? "1 game" : `${String(count)} games`;
}

/** "1 match without games entered" / "2 matches without games entered"; null for none. */
export function describeMatchesWithoutGames(count: number | null | undefined): string | null {
  if (count === null || count === undefined || count <= 0) return null;
  return count === 1 ? "1 match without games entered" : `${String(count)} matches without games entered`;
}

/** "Last week: 18 games". Null when the API gives no value for last week (no session logged in it). */
export function describeLastWeekGames(games: number | null | undefined): string | null {
  if (games === null || games === undefined) return null;
  return `Last week: ${formatGames(games)}`;
}

/** Whole minutes: `180` -> `"180 min"`. */
export function formatMatchMinutes(minutes: number, locale?: string): string {
  return `${new Intl.NumberFormat(resolveLocale(locale), { maximumFractionDigits: 0 }).format(minutes)} min`;
}

/** "1 match without a score is not counted." / "2 matches without a score are not counted."; null for none. */
export function describeMatchesWithoutScore(count: number): string | null {
  if (count <= 0) return null;
  return count === 1 ? "1 match without a score is not counted." : `${String(count)} matches without a score are not counted.`;
}

/** "1 match without a duration is not counted."; null for none. */
export function describeMatchesWithoutMinutes(count: number): string | null {
  if (count <= 0) return null;
  return count === 1 ? "1 match without a duration is not counted." : `${String(count)} matches without a duration are not counted.`;
}

/** Which sets the estimate covers: "from the 3 sets of matches with no serve count". The per-set assumption itself is the API's `serves_estimate_note`. */
export function describeServeEstimateSets(sets: number): string {
  return `from the ${formatSets(sets)} of matches with no serve count`;
}

/**
 * "Assumes about 40 serves per set for the 3 sets of matches with no serve count." Only for an
 * API that sends no `serves_estimate_note`; with the note, the card shows the note and
 * `describeServeEstimateSets`, so the assumption is printed once.
 */
export function describeServeEstimateAssumption(perSet: number, sets: number): string {
  return `Assumes about ${String(perSet)} serves per set for the ${formatSets(sets)} of matches with no serve count.`;
}

/** "Last week: 2 sets, 50 min of match play." Completed weeks only; null when last week was not logged. */
export function describeLastWeekMatchPlay(sets: number | null | undefined, minutes: number | null | undefined, locale?: string): string | null {
  if (sets === null || sets === undefined || minutes === null || minutes === undefined) return null;
  return `Last week: ${formatSets(sets)}, ${formatMatchMinutes(minutes, locale)} of match play.`;
}
