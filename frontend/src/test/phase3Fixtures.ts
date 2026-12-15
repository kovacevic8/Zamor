/**
 * Fixture data for the Phase 3 endpoints (vocabulary, wellness, soreness, weekly narrative),
 * typed against the generated schema through `@/lib/phase3/types`. `fixtureEndpoints.ts` serves it in place of `@/lib/api/endpoints`, with the
 * same stateful behaviour as the real API: upserts and deletes show up in later GETs.
 *
 * Dates sit in and just before the Phase 2 fixture week (2026-10-05 .. 2026-10-11). Tests that
 * depend on "today" pin the clock to `FIXTURE_TODAY` (`vi.useFakeTimers({ toFake: ["Date"] })`
 * + `vi.setSystemTime`) so the seeded history lands in the same place on every machine.
 *
 * The two safety-critical strings below are copies of backend constants
 * (`backend/app/services/soreness.py` GUIDANCE_MESSAGE, `backend/app/safety/language.py`
 * SAFE_FALLBACK, via `./wording`): the UI never hardcodes them, it renders whatever the API sends; the fixture
 * carries them so the screens can be tested without the backend.
 */
import { BODY_REGION_NAMES, isBodyRegionId } from "@/lib/load/regions";
import { addDays } from "@/lib/load/week";
import type {
  AreaGuidance,
  BodyAreasResponse,
  SafetyNotesResponse,
  SorenessEntry,
  SorenessGuidance,
  SorenessRangeResponse,
  VocabularyItem,
  VocabularyListResponse,
  WeeklyReport,
  SleepHoursSummary,
  WellnessBaseline,
  WellnessCheckin,
  WellnessComparison,
  WellnessMetric,
  WellnessRangeResponse,
  WellnessUpsertRequest,
  VsUsual,
} from "@/lib/phase3/types";
import { SAFE_FALLBACK } from "./wording";
import { FIXTURE_KB_VERSION, FIXTURE_SESSION_IDS, FIXTURE_STALE_WEEK_START, FIXTURE_EMPTY_WEEK_START } from "./loadFixtures";

/** The Saturday of the fixture week; tests pin the clock here when "today" matters. */
export const FIXTURE_TODAY = "2026-10-10";
/** The 14-day range ending on `FIXTURE_TODAY` (what the Body screen and /you show). */
export const FIXTURE_RANGE_DAYS = 14;
export const FIXTURE_RANGE_START = addDays(FIXTURE_TODAY, -(FIXTURE_RANGE_DAYS - 1));

/** Copy of `backend/app/services/soreness.py` GUIDANCE_MESSAGE (rendered verbatim by the UI). */
export const GUIDANCE_MESSAGE_FIXTURE =
  "This may be worth having checked by a qualified professional, such as a physio or doctor. Zamor can't tell you what is causing it.";

/** `backend/app/safety/language.py` SAFE_FALLBACK (the fallback narrative's text; drift-tested in `wording.test.ts`). */
export const SAFE_FALLBACK_FIXTURE = SAFE_FALLBACK;

/** `backend/app/schemas/reports.py` REPORT_LABEL, the `label` of every report response. */
export const REPORT_LABEL_FIXTURE = "Written by AI from your logged sessions and check-ins";

// --- Vocabulary -----------------------------------------------------------------------------

/** Three confirmed phrases, sorted by phrase as the API sorts them; "red ball footwork" is the fixture week's unmatched drill. */
export const VOCABULARY_FIXTURE: VocabularyListResponse = {
  kb_version: FIXTURE_KB_VERSION,
  items: [
    {
      id: "b1a7e0c2-1d3f-4e5a-9b6c-7d8e9f0a1b03",
      phrase_normalized: "nordics",
      canonical_id: "nordic_curl",
      activity_name: "Nordic hamstring curl",
      confirmed_at: "2026-09-26T08:05:00Z",
    },
    {
      id: "b1a7e0c2-1d3f-4e5a-9b6c-7d8e9f0a1b01",
      phrase_normalized: "red ball footwork",
      canonical_id: "tennis_footwork_drill",
      activity_name: "Tennis footwork drill",
      confirmed_at: "2026-10-08T19:12:00Z",
    },
    {
      id: "b1a7e0c2-1d3f-4e5a-9b6c-7d8e9f0a1b02",
      phrase_normalized: "s2s",
      canonical_id: "tennis_side_to_side_drill",
      activity_name: "Side-to-side groundstroke drill",
      confirmed_at: "2026-10-01T17:40:00Z",
    },
  ],
};

/** The 422 `reserved_phrase` message of `POST /vocabulary` (docs/API.md "Vocabulary"). */
export const RESERVED_PHRASE_MESSAGE_FIXTURE = "That phrase is used for repeating a session, so it can't be saved.";

/**
 * A few normalised repeat phrases the fixture refuses to save, like the backend does for
 * anything `vocabulary.detect_repeat` recognises (the fixture does not reimplement the regex).
 */
export const RESERVED_PHRASES_FIXTURE: readonly string[] = ["same as last time", "the usual", "same as yesterday", "repeat my last session"];

/** The backend's alias normalisation (`app.knowledge.models.normalize_alias`): lower case, letters and digits, single spaces. */
export function normalizePhrase(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim()
    .replace(/\s+/g, " ");
}

/** `GET /vocabulary` order: by normalised phrase. */
export function vocabularyItemsByPhrase(items: VocabularyItem[]): VocabularyItem[] {
  return [...items].sort((a, b) => a.phrase_normalized.localeCompare(b.phrase_normalized));
}

// --- Wellness -------------------------------------------------------------------------------

export const WELLNESS_METRICS: readonly WellnessMetric[] = ["sleep_quality", "fatigue", "stress", "soreness"];

/** 28-day window: the days before `date`, excluding it (backend `WellnessBaseline`). */
export const BASELINE_WINDOW_DAYS = 28;
/** Under this many logged days the mean is null. */
export const BASELINE_MIN_DAYS = 3;
/** Under this many logged days a comparison reads "not enough days yet" (backend `WellnessComparison`). */
export const COMPARISON_MIN_DAYS = 14;

const COMPARISON_LABELS = {
  above: "above your usual",
  below: "below your usual",
  about: "about your usual",
  not_enough_days: "not enough days yet",
} as const;

function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

type WellnessRow = WellnessUpsertRequest & { date: string };

function windowBefore(entries: readonly WellnessRow[], date: string): WellnessRow[] {
  const windowStart = addDays(date, -BASELINE_WINDOW_DAYS);
  return entries.filter((entry) => entry.date >= windowStart && entry.date < date);
}

function meanOf(values: readonly number[]): number {
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function sampleSd(values: readonly number[]): number {
  const mean = meanOf(values);
  return Math.sqrt(values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (values.length - 1));
}

/** The baselines as of `date`: the 28 days before it, excluding it, over `entries`. */
export function baselinesAsOf(entries: readonly WellnessRow[], date: string): WellnessBaseline[] {
  const inWindow = windowBefore(entries, date);
  return WELLNESS_METRICS.map((metric) => {
    const values = inWindow.map((entry) => entry[metric]);
    return {
      metric,
      mean_28d: values.length >= BASELINE_MIN_DAYS ? round2(meanOf(values)) : null,
      days_logged: values.length,
      sd_28d: values.length >= COMPARISON_MIN_DAYS ? round2(sampleSd(values)) : null,
    };
  });
}

/**
 * One value against the values of the 28 days before it (backend `WellnessComparison`): above
 * or below only at one standard deviation or more from the mean and with 14 or more logged
 * days (with a standard deviation of 0, any different value); under 14 days "not enough days yet".
 */
export function comparisonOf(value: number, values: readonly number[]): WellnessComparison {
  if (values.length < COMPARISON_MIN_DAYS) {
    return { status: "not_enough_days", label: COMPARISON_LABELS.not_enough_days, days_used: values.length, mean_28d: null, sd_28d: null };
  }
  const mean = meanOf(values);
  const sd = sampleSd(values);
  const diff = value - mean;
  const away = sd === 0 ? diff !== 0 : Math.abs(diff) >= sd;
  const status = !away ? "about" : diff > 0 ? "above" : "below";
  return { status, label: COMPARISON_LABELS[status], days_used: values.length, mean_28d: round2(mean), sd_28d: round2(sd) };
}

/** Hours slept around `date`: the 7 days ending on it, and the 28 days before it. */
export function sleepSummaryAsOf(entries: readonly WellnessRow[], date: string): SleepHoursSummary {
  const hours = (rows: readonly WellnessRow[]) => rows.flatMap((entry) => (typeof entry.sleep_hours === "number" ? [entry.sleep_hours] : []));
  const week = hours(entries.filter((entry) => entry.date > addDays(date, -7) && entry.date <= date));
  const before = hours(windowBefore(entries, date));
  return {
    mean_7d: week.length > 0 ? round2(meanOf(week)) : null,
    days_7d: week.length,
    mean_28d: before.length >= BASELINE_MIN_DAYS ? round2(meanOf(before)) : null,
    sd_28d: before.length >= COMPARISON_MIN_DAYS ? round2(sampleSd(before)) : null,
    days_logged: before.length,
  };
}

/** A check-in with its comparisons against the `earlier` entries (any dates; only the 28 days before count). */
export function checkinWithUsual(date: string, body: WellnessUpsertRequest, earlier: readonly WellnessRow[]): WellnessCheckin {
  const inWindow = windowBefore(earlier, date);
  const compare = (metric: WellnessMetric) => comparisonOf(body[metric], inWindow.map((entry) => entry[metric]));
  const comparison = {
    sleep_quality: compare("sleep_quality"),
    fatigue: compare("fatigue"),
    stress: compare("stress"),
    soreness: compare("soreness"),
    sleep_hours:
      typeof body.sleep_hours === "number"
        ? comparisonOf(body.sleep_hours, inWindow.flatMap((entry) => (typeof entry.sleep_hours === "number" ? [entry.sleep_hours] : [])))
        : null,
  };
  const label = (metric: WellnessMetric): VsUsual | null => {
    const found = comparison[metric];
    return found.status === "not_enough_days" ? null : (found.label as VsUsual);
  };
  return {
    date,
    sleep_quality: body.sleep_quality,
    fatigue: body.fatigue,
    stress: body.stress,
    soreness: body.soreness,
    sleep_hours: body.sleep_hours ?? null,
    note: body.note ?? null,
    vs_usual: { sleep_quality: label("sleep_quality"), fatigue: label("fatigue"), stress: label("stress"), soreness: label("soreness") },
    comparison,
    sleep: sleepSummaryAsOf([...earlier.filter((entry) => entry.date !== date), { ...body, date }], date),
    baselines: baselinesAsOf(earlier, date),
  };
}

/** `[date, sleep, fatigue, stress, soreness, note]`: ten logged days of the 14 before `FIXTURE_TODAY`. */
const WELLNESS_SEED: ReadonlyArray<readonly [string, number, number, number, number, string | null]> = [
  ["2026-09-28", 5, 3, 3, 3, null],
  ["2026-09-29", 4, 4, 3, 4, "Late match"],
  ["2026-09-30", 5, 3, 2, 3, null],
  ["2026-10-01", 6, 2, 2, 2, null],
  ["2026-10-02", 5, 3, 3, 3, null],
  ["2026-10-04", 4, 4, 4, 3, null],
  ["2026-10-05", 5, 3, 3, 3, null],
  ["2026-10-06", 5, 4, 3, 4, null],
  ["2026-10-08", 6, 3, 2, 3, "Rest day"],
  ["2026-10-09", 4, 5, 3, 4, null],
];

/** Builds the seeded check-ins in date order, each compared with the days before it. */
export function seededWellness(): WellnessCheckin[] {
  const items: WellnessCheckin[] = [];
  for (const [date, sleep_quality, fatigue, stress, soreness, note] of WELLNESS_SEED) {
    items.push(checkinWithUsual(date, { sleep_quality, fatigue, stress, soreness, note }, items));
  }
  return items;
}

/** `GET /wellness?start=<14 days ago>&end=<today>` as the fixture answers it on `FIXTURE_TODAY`. */
export const WELLNESS_RANGE_FIXTURE: WellnessRangeResponse = {
  items: seededWellness(),
  baselines: baselinesAsOf(seededWellness(), FIXTURE_TODAY),
  sleep: sleepSummaryAsOf(seededWellness(), FIXTURE_TODAY),
  start: FIXTURE_RANGE_START,
  end: FIXTURE_TODAY,
};

// --- Soreness and pain -----------------------------------------------------------------------

/** `several_days` and `rated_high` look at the 7 days ending on the reference date. */
export const GUIDANCE_WINDOW_DAYS = 7;
/** Ticks and the training answer count for the 14 days ending on the reference date. */
export const STATEMENT_WINDOW_DAYS = 14;
/** No rule reads further back than this. */
export const LOOKBACK_DAYS = 42;
export const RATED_HIGH_THRESHOLD = 7;
export const SEVERAL_DAYS = 3;

/** Copy of `backend/knowledge_base/body_areas.yaml`: the 18 body areas in display order. */
export const BODY_AREAS_FIXTURE: BodyAreasResponse = {
  kb_version: FIXTURE_KB_VERSION,
  areas: [
    { id: "head", name: "Head" },
    { id: "neck", name: "Neck" },
    { id: "shoulder", name: "Shoulder" },
    { id: "upper_arm", name: "Upper arm" },
    { id: "elbow", name: "Elbow" },
    { id: "forearm", name: "Forearm" },
    { id: "wrist", name: "Wrist" },
    { id: "hand", name: "Hand and fingers" },
    { id: "chest", name: "Chest" },
    { id: "thoracic_spine", name: "Upper and middle back" },
    { id: "lumbosacral", name: "Lower back" },
    { id: "abdomen", name: "Abdomen" },
    { id: "hip_groin", name: "Hip and groin" },
    { id: "thigh", name: "Thigh" },
    { id: "knee", name: "Knee" },
    { id: "lower_leg", name: "Lower leg" },
    { id: "ankle", name: "Ankle" },
    { id: "foot", name: "Foot and toes" },
  ],
  region_to_area: {
    neck: "neck",
    shoulder: "shoulder",
    upper_arm: "upper_arm",
    elbow: "elbow",
    forearm_wrist: "forearm",
    hand: "hand",
    upper_back: "thoracic_spine",
    chest: "chest",
    trunk_obliques: "abdomen",
    lumbar: "lumbosacral",
    hip_glutes: "hip_groin",
    hip_adductors: "hip_groin",
    hip_flexors: "hip_groin",
    quadriceps: "thigh",
    hamstrings: "thigh",
    knee: "knee",
    calves: "lower_leg",
    shin: "lower_leg",
    achilles: "lower_leg",
    ankle_foot: "ankle",
    foot: "foot",
  },
  sides: [
    { id: "left", label: "Left" },
    { id: "right", label: "Right" },
    { id: "both", label: "Both sides" },
    { id: "centre", label: "Centre" },
  ],
  participation: [
    { id: "none", label: "No" },
    { id: "full_with_symptoms", label: "Trained fully but felt it" },
    { id: "reduced", label: "Did less or changed it" },
    { id: "could_not_train", label: "Could not train" },
  ],
  flags: [
    { id: "night_pain", label: "Woke me at night" },
    { id: "hurts_to_walk", label: "Hurts to walk on" },
    { id: "swelling", label: "Swollen" },
    { id: "locking_giving_way", label: "Locks, catches or gives way" },
    { id: "numbness_weakness", label: "Numbness, tingling or weakness" },
    { id: "sudden_onset", label: "Started with a specific moment" },
  ],
};

/** Copy of `backend/app/services/soreness.py` REASON_TEXT, in REASON_ORDER (rendered verbatim by the UI). */
export const REASON_TEXT_FIXTURE: Readonly<Record<string, string>> = {
  changed_training: "You said it stopped or changed your training.",
  "flag:night_pain": "You ticked: woke me at night.",
  "flag:hurts_to_walk": "You ticked: hurts to walk on.",
  "flag:swelling": "You ticked: swollen.",
  "flag:locking_giving_way": "You ticked: locks, catches or gives way.",
  "flag:numbness_weakness": "You ticked: numbness, tingling or weakness.",
  "flag:sudden_onset": "You ticked: started with a specific moment.",
  several_days: "Logged on 3 or more days this week.",
  over_three_weeks: "Logged for more than 3 weeks.",
  rated_high: "You rated it 7 or more.",
};

/** Copy of `backend/app/safety/notes.py` as `GET /safety-info` serves it (rendered verbatim by the UI). */
export const SAFETY_NOTES_FIXTURE: SafetyNotesResponse = {
  items: [
    {
      id: "head_knock",
      title: "A knock to the head",
      text: "After a knock to the head: neck pain, double vision, weakness or tingling in arms or legs, a severe or worsening headache, a seizure, passing out, repeated vomiting, or growing confusion are reasons to get urgent medical help. After any knock to the head with symptoms, sports medicine guidance is to stop activity until assessed by a doctor.",
      shown_when: "area_head",
    },
    {
      id: "exertion_symptoms",
      title: "Symptoms during exercise",
      text: "During exercise: chest pain or pressure, fainting or nearly fainting, a racing or irregular heartbeat, or breathlessness far beyond the effort are reasons to stop and get medical assessment.",
      shown_when: "always",
    },
  ],
};

type SorenessSeed = { id: string; date: string; region_id: string; severity: number; kind: "soreness" | "pain"; note: string | null };

/** Seeded entries are "old rows": a load region only, no side, training answer or ticks. */
const SORENESS_SEED: readonly SorenessSeed[] = [
  { id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c01", date: "2026-09-30", region_id: "calves", severity: 4, kind: "soreness", note: null },
  { id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c02", date: "2026-10-05", region_id: "hamstrings", severity: 3, kind: "soreness", note: "After nordics" },
  { id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c03", date: "2026-10-06", region_id: "knee", severity: 4, kind: "pain", note: null },
  { id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c04", date: "2026-10-07", region_id: "knee", severity: 4, kind: "pain", note: "Front of the knee" },
  { id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c05", date: "2026-10-08", region_id: "knee", severity: 3, kind: "pain", note: null },
  { id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c06", date: "2026-10-09", region_id: "shoulder", severity: 8, kind: "pain", note: "During serves" },
  { id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c07", date: "2026-10-10", region_id: "quadriceps", severity: 5, kind: "soreness", note: null },
];

/** The seeded area whose guidance reason is `rated_high` (one pain entry rated 8). */
export const FIXTURE_RATED_HIGH_AREA = "shoulder";
/** The seeded area whose guidance reason is `several_days` (pain on three days of the week). */
export const FIXTURE_SEVERAL_DAYS_AREA = "knee";

export function fixtureRegionName(regionId: string): string {
  return isBodyRegionId(regionId) ? BODY_REGION_NAMES[regionId] : regionId;
}

export function fixtureAreaName(areaId: string): string {
  return BODY_AREAS_FIXTURE.areas.find((area) => area.id === areaId)?.name ?? fixtureRegionName(areaId);
}

type GuidanceInput = Pick<SorenessEntry, "date" | "severity" | "kind" | "participation" | "flags">;
type AreaInput = Pick<SorenessEntry, "area" | "side">;

/**
 * The backend rule (`app.services.soreness.reason_codes`) for one body area and side as of
 * `asOf`: the training answer and ticks over 14 days (soreness and pain), pain on 3 or more of
 * the last 7 days, pain entries more than 21 days apart, a pain entry rated 7 or more.
 */
export function reasonCodes(entries: readonly GuidanceInput[], asOf: string): string[] {
  const lookback = entries.filter((entry) => entry.date >= addDays(asOf, -(LOOKBACK_DAYS - 1)) && entry.date <= asOf);
  const fortnightStart = addDays(asOf, -(STATEMENT_WINDOW_DAYS - 1));
  const fortnight = lookback.filter((entry) => entry.date >= fortnightStart);
  const weekPain = lookback.filter((entry) => entry.kind === "pain" && entry.date >= addDays(asOf, -(GUIDANCE_WINDOW_DAYS - 1)));
  const found = new Set<string>();
  const answers = fortnight.map((entry) => entry.participation);
  const limited = answers.filter((answer) => answer === "reduced" || answer === "could_not_train").length;
  if (limited >= 2 || answers.includes("could_not_train")) found.add("changed_training");
  for (const entry of fortnight) for (const flag of entry.flags) found.add(`flag:${flag}`);
  if (new Set(weekPain.map((entry) => entry.date)).size >= SEVERAL_DAYS) found.add("several_days");
  const painDays = lookback.filter((entry) => entry.kind === "pain").map((entry) => entry.date).sort();
  const first = painDays[0];
  const last = painDays[painDays.length - 1];
  if (painDays.length >= 3 && first && last && addDays(first, 21) < last && last >= fortnightStart) found.add("over_three_weeks");
  if (weekPain.some((entry) => entry.severity >= RATED_HIGH_THRESHOLD)) found.add("rated_high");
  return Object.keys(REASON_TEXT_FIXTURE).filter((code) => found.has(code));
}

export function guidanceFor(codes: readonly string[]): SorenessGuidance {
  return {
    show: codes.length > 0,
    reasons: [...codes],
    reason_details: codes.map((code) => ({ code, text: REASON_TEXT_FIXTURE[code] ?? code })),
    message: codes.length > 0 ? GUIDANCE_MESSAGE_FIXTURE : null,
  };
}

/** The guidance for one body area and side as of `asOf`, over every entry given. */
export function guidanceAsOf(entries: ReadonlyArray<GuidanceInput & AreaInput>, key: AreaInput, asOf: string): SorenessGuidance {
  return guidanceFor(reasonCodes(entries.filter((entry) => entry.area === key.area && entry.side === key.side), asOf));
}

/** A stored entry as the API returns it, without its guidance: the area is the one sent, else the region's. */
export function sorenessRow(
  seed: Pick<SorenessEntry, "id" | "date" | "severity" | "kind" | "note"> & Partial<Pick<SorenessEntry, "region_id" | "area" | "side" | "participation" | "flags">>,
): Omit<SorenessEntry, "guidance"> {
  const regionId = seed.region_id ?? null;
  const area = seed.area ?? (regionId ? BODY_AREAS_FIXTURE.region_to_area[regionId] ?? null : null);
  const areaName = area ? fixtureAreaName(area) : null;
  return {
    id: seed.id,
    date: seed.date,
    region_id: regionId,
    region_name: regionId ? fixtureRegionName(regionId) : areaName ?? "",
    area,
    area_name: areaName,
    side: seed.side ?? null,
    severity: seed.severity,
    kind: seed.kind,
    participation: seed.participation ?? null,
    flags: seed.flags ?? [],
    note: seed.note,
  };
}

/** Each seeded entry with its guidance as of its own date. */
export function seededSoreness(): SorenessEntry[] {
  const rows = SORENESS_SEED.map(sorenessRow);
  return rows.map((row) => ({ ...row, guidance: guidanceAsOf(rows, row, row.date) }));
}

const SIDE_ORDER: Readonly<Record<string, number>> = { left: 0, right: 1, both: 2, centre: 3 };

/** `guidance_by_area` as of `end`: one row per area and side with an entry in the range or the 42 days ending on `end`. */
export function guidanceByArea(entries: readonly SorenessEntry[], start: string, end: string): AreaGuidance[] {
  const windowStart = addDays(end, -(LOOKBACK_DAYS - 1));
  const shown = entries.filter((entry) => entry.date <= end && (entry.date >= start || entry.date >= windowStart));
  const keys = new Map<string, AreaInput>();
  for (const entry of shown) keys.set(`${entry.area ?? "whole_body"}|${entry.side ?? ""}`, { area: entry.area, side: entry.side });
  const order = BODY_AREAS_FIXTURE.areas.map((area) => area.id);
  const rank = (key: AreaInput) => (key.area && order.includes(key.area) ? order.indexOf(key.area) : order.length);
  return [...keys.values()]
    .sort((a, b) => rank(a) - rank(b) || (a.side ? SIDE_ORDER[a.side] ?? 4 : 4) - (b.side ? SIDE_ORDER[b.side] ?? 4 : 4))
    .map((key) => ({
      ...guidanceAsOf(entries, key, end),
      area: key.area ?? "whole_body",
      area_name: key.area ? fixtureAreaName(key.area) : "Whole body",
      side: key.side,
    }));
}

/** `guidance_by_region` (superseded, kept for older clients): per region id, the reasons of its entries' areas. */
export function guidanceByRegion(entries: readonly SorenessEntry[], start: string, end: string): Record<string, SorenessGuidance> {
  const rows = guidanceByArea(entries, start, end);
  const result: Record<string, SorenessGuidance> = {};
  const regions = [...new Set(entries.flatMap((entry) => (entry.region_id ? [entry.region_id] : [])))].sort();
  for (const regionId of regions) {
    const mine = entries.filter((entry) => entry.region_id === regionId);
    const codes = new Set(rows.filter((row) => mine.some((entry) => (entry.area ?? "whole_body") === row.area && entry.side === row.side)).flatMap((row) => row.reasons));
    if (mine.some((entry) => entry.date <= end && (entry.date >= start || entry.date >= addDays(end, -(LOOKBACK_DAYS - 1))))) {
      result[regionId] = guidanceFor(Object.keys(REASON_TEXT_FIXTURE).filter((code) => codes.has(code)));
    }
  }
  return result;
}

/** `GET /soreness?start=<14 days ago>&end=<today>` as the fixture answers it on `FIXTURE_TODAY`. */
export const SORENESS_RANGE_FIXTURE: SorenessRangeResponse = {
  items: seededSoreness(),
  start: FIXTURE_RANGE_START,
  end: FIXTURE_TODAY,
  guidance_by_area: guidanceByArea(seededSoreness(), FIXTURE_RANGE_START, FIXTURE_TODAY),
  guidance_by_region: guidanceByRegion(seededSoreness(), FIXTURE_RANGE_START, FIXTURE_TODAY),
};

// --- Weekly narrative ------------------------------------------------------------------------

export const FIXTURE_NARRATIVE_MODEL = "stub";
export const FIXTURE_NARRATIVE_PROMPT_VERSION = "1.0.0";

/** The fixture week's narrative: three paragraphs, each citing the session it relies on (AC3.5). */
export const WEEKLY_REPORT_FIXTURE: WeeklyReport = {
  week_start: "2026-10-05",
  status: "ok",
  paragraphs: [
    {
      text:
        "You logged three sessions this week, an estimated 1,365 AU in total, about 40% above your previous week. " +
        "Monday's serve practice and rallying put the most estimated exposure on your shoulder and trunk.",
      session_ids: [FIXTURE_SESSION_IDS.monday],
    },
    {
      text:
        "Wednesday's side-to-side drill and point play were the biggest single session (estimated 630 AU) and " +
        "account for most of this week's quadriceps and glute exposure. One drill, “red-ball footwork”, " +
        "was not matched and is not part of these numbers.",
      session_ids: [FIXTURE_SESSION_IDS.wednesday],
    },
    {
      text:
        "Saturday's strength work added estimated exposure to the hamstrings and adductors. You rated fatigue " +
        "above your usual on Friday. Three of seven days were logged, so these numbers describe those days only.",
      session_ids: [FIXTURE_SESSION_IDS.saturday, FIXTURE_SESSION_IDS.wednesday],
    },
  ],
  model: FIXTURE_NARRATIVE_MODEL,
  prompt_version: FIXTURE_NARRATIVE_PROMPT_VERSION,
  generated_at: "2026-10-11T07:00:00Z",
  errors: [],
  label: REPORT_LABEL_FIXTURE,
  stale: false,
};

/**
 * The safety checker rejected the model's text: one paragraph, the backend's SAFE_FALLBACK,
 * citing every session of the week; `errors` are coarse `<location>: <kind>` entries.
 */
export const WEEKLY_REPORT_FALLBACK_FIXTURE: WeeklyReport = {
  week_start: FIXTURE_STALE_WEEK_START,
  status: "fallback",
  paragraphs: [{ text: SAFE_FALLBACK_FIXTURE, session_ids: [FIXTURE_SESSION_IDS.monday] }],
  model: FIXTURE_NARRATIVE_MODEL,
  prompt_version: FIXTURE_NARRATIVE_PROMPT_VERSION,
  generated_at: "2026-09-28T07:00:00Z",
  errors: ["paragraphs[0]: safety:diagnosis"],
  label: REPORT_LABEL_FIXTURE,
  stale: false,
};

/** Nothing could be generated (here: an empty week): no paragraphs, `model` and `generated_at` null. */
export const WEEKLY_REPORT_UNAVAILABLE_FIXTURE: WeeklyReport = {
  week_start: FIXTURE_EMPTY_WEEK_START,
  status: "unavailable",
  paragraphs: [],
  model: null,
  prompt_version: FIXTURE_NARRATIVE_PROMPT_VERSION,
  generated_at: null,
  errors: [],
  label: REPORT_LABEL_FIXTURE,
  stale: false,
};

/** The week starting here answers with the fallback report; the empty week with "unavailable". */
export const FIXTURE_FALLBACK_REPORT_START = FIXTURE_STALE_WEEK_START;
export const FIXTURE_UNAVAILABLE_REPORT_START = FIXTURE_EMPTY_WEEK_START;

/** Manual regenerations allowed per athlete per day (docs/PROGRESS.md Phase 3 decisions). */
export const REGENERATE_DAILY_LIMIT = 3;
