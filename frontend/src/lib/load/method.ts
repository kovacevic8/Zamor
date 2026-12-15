/**
 * Phase 7b (ROADMAP 7b item 8, AC7b.13): load numbers no longer carry the word "Estimated".
 * Each one shows its value with a small info control (`LoadInfo`) that opens how it was worked
 * out, what it rests on and its source. Since 2026-12-02 "what it rests on" is a statement of
 * facts (`lib/load/basis.ts`), not a Low / Medium / High word; the confidence value itself stays
 * in the API and in "How was this calculated?" (CLAUDE.md rule 3: never dropped).
 * The panel itself says that the number is an estimate, so the safety framing
 * (docs/SAFETY_AND_LANGUAGE.md: never exact physiology) moves into it, not away. Since
 * 2026-12-03 the panel is two short sentences, the source and a link to the Science page.
 */
export const LOAD_INFO_BUTTON_PREFIX = "About";
export const LOAD_INFO_ACCESSIBLE_SUFFIX = "how it is worked out, what it rests on and source";
/** Labels of the facts on a muscle's or tendon's detail (the info control itself has no headings). */
export const BASIS_HEADING = "What it rests on";
export const SOURCE_HEADING = "Source";
/** Always in the panel: the number is an estimate, never exact physiology. */
export const ESTIMATE_NOTE = "An estimate, not a medical measurement.";
export const SOURCE_NOT_AVAILABLE = "Not available";

/** The one page that holds the method, the evidence and the limits; every sheet links to it. */
export const SCIENCE_PATH = "/science";
export const SCIENCE_LINK_LABEL = "How Zamor works";
/** The sections of the Science page a screen can link to. */
export type ScienceAnchor = "session-load" | "body-regions" | "muscles-tendons" | "joints-tendons-bone" | "pain-log" | "levels" | "trends" | "limits" | "sources";

export function scienceHref(anchor?: ScienceAnchor): string {
  return anchor ? `${SCIENCE_PATH}#${anchor}` : SCIENCE_PATH;
}

export function loadInfoLabel(name: string): string {
  return `${LOAD_INFO_BUTTON_PREFIX} ${name}: ${LOAD_INFO_ACCESSIBLE_SUFFIX}`;
}

/**
 * One short sentence per number, for its info control. The full method (the scales, the weights,
 * what a number does not mean) is on the Science page, which every info control links to.
 */
export const METHODS = {
  session: "Effort (RPE 0–10) × minutes: 60 minutes at RPE 6 is 360 AU.",
  weeklyTotal: "Every session load this week, added up.",
  daily: "The day's session loads, added up.",
  region: "How much each muscle group was involved, from expert-set weights per matched activity.",
  regionHistory: "The region's estimate for each of the last 28 days.",
  heatmap: "Each cell is one region's estimate for that day or week.",
  wholeBody: "Whole-body demand, not tied to one region, from expert-set weights.",
  rolling: "A daily average of your session loads; recent days count more.",
  sessionsList: "Each session's RPE × minutes.",
  sessionRegions: "How much each muscle group was involved in this session, from expert-set weights.",
  planned: "RPE × minutes, for the proposal and for what you logged.",
  brief: "Session loads added up over the days before the tournament.",
  digest: "Weekly totals from each athlete's logged sessions, compared with their own history.",
} as const;

/** The body map's heading (was "Estimated exposure by region" before Phase 7b). */
export const EXPOSURE_HEADING = "Muscle groups, estimated";
