/**
 * What a region's level, colour and percentage are compared with (docs/DESIGN.md section 16.9,
 * docs/LOAD_MODEL.md section 6.15; docs/research/app-data-audit.md A3 and A4).
 *
 * Until 2026-12-02 a level was relative to the largest region of the same week, so every week
 * with any training had a "Very high" region. Now the denominator is the athlete's own highest
 * region value in the shown week or the logged weeks among the 4 before it
 * (`WeeklySummary.regional_reference`, computed by the engine). The band cut-offs are unchanged.
 *
 * Regional values are an expert-set estimate on their own scale, so they are no longer printed
 * as an AU figure: Simple shows the level word, Detailed the share of the reference rounded to
 * the nearest 5%. The raw values stay in the API and in "How was this calculated?".
 */
import type { RegionSummary, RegionalReference } from "@/lib/api/types";
import { resolveLocale } from "@/lib/locale";
import { LEVEL_LEGEND_TEXT } from "./levels";
import { MAPPED_REGION_IDS, WHOLE_BODY_ID } from "./regions";

export type RegionScale = {
  /** The denominator for a mapped region's weekly value (under the load-type filter, if any). 0 when there is none. */
  region: number;
  /** The denominator for one region on one day. 0 when there is none. */
  regionDay: number;
  /** The denominator for the whole-body value. 0 when there is none. */
  wholeBody: number;
  /**
   * How many earlier logged weeks stand behind it. 0: only the shown week (regions are compared
   * with each other). Null: the API sent no reference, so the week's own largest region is used.
   */
  weeks: number | null;
};

function valueOf(region: RegionSummary, loadType: string | null): number {
  return loadType ? (region.by_load_type[loadType] ?? 0) : region.total;
}

/** The scale of one week, from the API's reference; falls back to the week's own largest region. */
export function scaleOf(
  regions: readonly RegionSummary[],
  reference: RegionalReference | null | undefined,
  loadType: string | null = null,
): RegionScale {
  const mapped = new Set<string>(MAPPED_REGION_IDS);
  const ownMax = Math.max(0, ...regions.filter((region) => mapped.has(region.region_id)).map((region) => valueOf(region, loadType)));
  const ownDayMax = Math.max(
    0,
    ...regions.filter((region) => mapped.has(region.region_id)).flatMap((region) => region.by_day.map((day) => day.total)),
  );
  const wholeBody = regions.find((region) => region.region_id === WHOLE_BODY_ID);
  const ownWholeBody = wholeBody ? valueOf(wholeBody, loadType) : 0;
  if (!reference) return { region: ownMax, regionDay: ownDayMax, wholeBody: ownWholeBody, weeks: null };
  return {
    // Never below the shown week's own values, so a share cannot pass 100%.
    region: Math.max(ownMax, loadType ? (reference.by_load_type[loadType] ?? 0) : reference.region),
    regionDay: Math.max(ownDayMax, reference.region_day),
    wholeBody: Math.max(ownWholeBody, loadType ? (reference.whole_body_by_load_type[loadType] ?? 0) : reference.whole_body),
    weeks: reference.weeks,
  };
}

/** True when earlier weeks stand behind the scale (otherwise regions are compared with each other). */
export function hasEarlierWeeks(weeks: number | null | undefined): boolean {
  return typeof weeks === "number" && weeks > 0;
}

/** `value / reference`, 0 without a reference or a value. */
export function shareOf(value: number | null | undefined, reference: number): number {
  if (value === null || value === undefined || !Number.isFinite(value) || value <= 0 || reference <= 0) return 0;
  return value / reference;
}

/** Shares under this read "under 5%". */
const SMALLEST_STEP = 0.025;

function pctNumber(pct: number, locale?: string): string {
  return new Intl.NumberFormat(resolveLocale(locale), { maximumFractionDigits: 0 }).format(pct);
}

/**
 * A share of the reference in words, rounded to the nearest 5 so it never claims precision the
 * estimate does not have: 0.62 -> "about 60%", 0.01 -> "under 5%", 0 -> "0%".
 */
export function formatShare(share: number, locale?: string): string {
  if (!Number.isFinite(share) || share <= 0) return "0%";
  if (share < SMALLEST_STEP) return "under 5%";
  return `about ${pctNumber(Math.round((share * 100) / 5) * 5, locale)}%`;
}

/** The same for tight places (a shape on the flat body map): "60%", "<5%", "0%", always with the unit. */
export function formatShareNumber(share: number, locale?: string): string {
  if (!Number.isFinite(share) || share <= 0) return "0%";
  if (share < SMALLEST_STEP) return "<5%";
  return `${pctNumber(Math.round((share * 100) / 5) * 5, locale)}%`;
}

/** A percentage that is already a share (a load type within a region), as coarsely: 54 -> "about 55%". */
export function formatCoarsePct(pct: number | null | undefined, locale?: string): string {
  if (pct === null || pct === undefined || !Number.isFinite(pct)) return "–";
  return formatShare(pct / 100, locale);
}

/**
 * What the levels are compared with, as the phrase after "compared with":
 *   4 -> "your highest region in this week or the last 4 weeks"
 *   2 -> "your highest region in this week or the 2 logged weeks of the last 4"
 *   1 -> "your highest region in this week or the 1 logged week of the last 4"
 */
export function referencePhrase(weeks: number, subject = "region"): string {
  const rounded = Math.round(weeks);
  if (rounded >= 4) return `your highest ${subject} in this week or the last 4 weeks`;
  if (rounded === 1) return `your highest ${subject} in this week or the 1 logged week of the last 4`;
  return `your highest ${subject} in this week or the ${String(rounded)} logged weeks of the last 4`;
}

/** The legend sentence when no earlier week exists (or the API sent no reference). */
export const WITHIN_WEEK_LEGEND = LEVEL_LEGEND_TEXT;

/**
 * What a level word or colour is compared with: "compared with your highest region in this week
 * or the last 4 weeks", or "relative to your other regions this week" without earlier weeks.
 * Since 2026-12-03 it is said in the body map's accessible description, not printed beside every
 * level (the Science page explains it once). Descriptive only: a comparison with the athlete's
 * own training, never a limit or a target.
 */
export function levelLegend(weeks: number | null | undefined): string {
  return hasEarlierWeeks(weeks) ? `compared with ${referencePhrase(weeks ?? 0)}` : WITHIN_WEEK_LEGEND;
}

/** What a percentage is a share of, for the line under a list or grid. */
export function shareLegend(weeks: number | null | undefined, subject = "region"): string {
  const of = hasEarlierWeeks(weeks) ? referencePhrase(weeks ?? 0, subject) : `this week's highest ${subject}`;
  return `Each percentage is a share of ${of}, rounded to the nearest 5.`;
}
