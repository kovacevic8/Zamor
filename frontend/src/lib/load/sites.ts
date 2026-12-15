/**
 * "Joints, tendons and bone" (docs/DESIGN.md 16.20; docs/LOAD_MODEL.md section 15;
 * medical-biomechanics review 4.2): named sites, each with plain counts of what was logged this
 * week and in the last completed week. No estimate is computed for a site, so nothing here has a
 * level, a share, a colour or a comparison word: two numbers side by side and where each comes
 * from. Site names and fact labels are the API's (`WeeklySummary.sites`, own view only).
 */
import type { SiteFact, SiteSummary, WeeklySummary } from "@/lib/api/types";
import { resolveLocale } from "@/lib/locale";

export const SITES_HEADING = "Joints, tendons and bone";
/** One line under the heading: what the list is, and that it is not an estimate. */
export const SITES_CAPTION = "What you logged, as counts. Not an estimate, and no level.";
export const SITES_EMPTY = "Nothing counted for these this week.";
export const LAST_WEEK_NOT_LOGGED = "last week not logged";

/** Where a count comes from, in the athlete's terms. */
export const SITE_BASIS_WORDS: Record<SiteFact["basis"], string> = {
  stated: "you stated",
  estimated: "estimated",
  logged: "from your log",
};

/** Profile answers the API sends as ids. */
const TEXT_VALUES: Readonly<Record<string, string>> = {
  one_handed: "One-handed",
  two_handed: "Two-handed",
  left: "Left",
  right: "Right",
};

/** The week's sites; empty in a shared view or from an older backend (the block is then hidden). */
export function weekSites(week: Partial<Pick<WeeklySummary, "sites">> | null | undefined): SiteSummary[] {
  return Array.isArray(week?.sites) ? week.sites.filter((site) => site.facts.length > 0) : [];
}

function wholeNumber(value: number, locale?: string): string {
  return new Intl.NumberFormat(resolveLocale(locale), { maximumFractionDigits: 0 }).format(value);
}

/** A count with its unit: "190 serves", "45 min", "4 sets", "5.2 km", "800 m". */
export function formatSiteNumber(value: number, unit: string | null | undefined, locale?: string): string {
  if (unit === "m") {
    if (value >= 1000) return `${new Intl.NumberFormat(resolveLocale(locale), { maximumFractionDigits: 1 }).format(value / 1000)} km`;
    return `${wholeNumber(value, locale)} m`;
  }
  if (unit === "sets" && Math.round(value) === 1) return "1 set";
  if (unit === "serves" && Math.round(value) === 1) return "1 serve";
  return unit ? `${wholeNumber(value, locale)} ${unit}` : wholeNumber(value, locale);
}

/** This week's value: a count with its unit ("about" before an estimate), or the profile answer in words. */
export function formatSiteValue(fact: Pick<SiteFact, "value" | "unit" | "basis">, locale?: string): string {
  if (typeof fact.value === "string") return TEXT_VALUES[fact.value] ?? fact.value.replace(/_/g, " ");
  const text = formatSiteNumber(fact.value, fact.unit, locale);
  return fact.basis === "estimated" ? `about ${text}` : text;
}

/** "last week 150 serves", "last week not logged"; null for a profile answer (it has no last week). */
export function formatSiteLastWeek(fact: Pick<SiteFact, "value" | "unit" | "previous_week_value" | "basis">, locale?: string): string | null {
  if (typeof fact.value === "string") return null;
  if (fact.previous_week_value === null || fact.previous_week_value === undefined) return LAST_WEEK_NOT_LOGGED;
  const text = formatSiteNumber(fact.previous_week_value, fact.unit, locale);
  return `last week ${fact.basis === "estimated" ? "about " : ""}${text}`;
}

/** One fact as a sentence part: "Serves counted: 190 serves (you stated) · last week 150 serves". */
export function describeSiteFact(fact: SiteFact, locale?: string): string {
  const lastWeek = formatSiteLastWeek(fact, locale);
  return `${fact.label}: ${formatSiteValue(fact, locale)} (${SITE_BASIS_WORDS[fact.basis]})${lastWeek ? ` · ${lastWeek}` : ""}`;
}
