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
  GuidanceReason,
  SorenessEntry,
  SorenessGuidance,
  SorenessRangeResponse,
  VocabularyItem,
  VocabularyListResponse,
  WeeklyReport,
  WellnessBaseline,
  WellnessCheckin,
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
  "This pain has been severe or has lasted several days. It may be worth talking to a qualified professional, such as a physio or doctor. Zamor can't tell you what is causing it.";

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

/** 28-day means: the days before `date`, excluding it (backend `WellnessBaseline`). */
export const BASELINE_WINDOW_DAYS = 28;
/** Under this many logged days the mean (and every "vs your usual") is null. */
export const BASELINE_MIN_DAYS = 3;
/** Within this distance of the mean a day reads "about your usual". */
export const ABOUT_USUAL_TOLERANCE = 0.5;

function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

/** The baselines as of `date`: the 28 days before it, excluding it, over `entries`. */
export function baselinesAsOf(entries: readonly WellnessUpsertRequest[] | readonly WellnessCheckin[], date: string): WellnessBaseline[] {
  const windowStart = addDays(date, -BASELINE_WINDOW_DAYS);
  const inWindow = (entries as readonly WellnessCheckin[]).filter((entry) => entry.date >= windowStart && entry.date < date);
  return WELLNESS_METRICS.map((metric) => {
    const values = inWindow.map((entry) => entry[metric]);
    const mean = values.length >= BASELINE_MIN_DAYS ? round2(values.reduce((sum, v) => sum + v, 0) / values.length) : null;
    return { metric, mean_28d: mean, days_logged: values.length };
  });
}

export function describeVsUsualValue(value: number, mean: number | null): VsUsual | null {
  if (mean === null) return null;
  const diff = value - mean;
  if (Math.abs(diff) <= ABOUT_USUAL_TOLERANCE) return "about your usual";
  return diff > 0 ? "above your usual" : "below your usual";
}

/** A check-in with its descriptors against `baselines`. */
export function checkinWithUsual(date: string, body: WellnessUpsertRequest, baselines: WellnessBaseline[]): WellnessCheckin {
  const meanOf = (metric: WellnessMetric) => baselines.find((b) => b.metric === metric)?.mean_28d ?? null;
  return {
    date,
    sleep_quality: body.sleep_quality,
    fatigue: body.fatigue,
    stress: body.stress,
    soreness: body.soreness,
    note: body.note ?? null,
    vs_usual: {
      sleep_quality: describeVsUsualValue(body.sleep_quality, meanOf("sleep_quality")),
      fatigue: describeVsUsualValue(body.fatigue, meanOf("fatigue")),
      stress: describeVsUsualValue(body.stress, meanOf("stress")),
      soreness: describeVsUsualValue(body.soreness, meanOf("soreness")),
    },
    baselines,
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
    items.push(checkinWithUsual(date, { sleep_quality, fatigue, stress, soreness, note }, baselinesAsOf(items, date)));
  }
  return items;
}

/** `GET /wellness?start=<14 days ago>&end=<today>` as the fixture answers it on `FIXTURE_TODAY`. */
export const WELLNESS_RANGE_FIXTURE: WellnessRangeResponse = {
  items: seededWellness(),
  baselines: baselinesAsOf(seededWellness(), FIXTURE_TODAY),
  start: FIXTURE_RANGE_START,
  end: FIXTURE_TODAY,
};

// --- Soreness and pain -----------------------------------------------------------------------

/** The backend's guidance window: the 7 days ending on the reference date. */
export const GUIDANCE_WINDOW_DAYS = 7;
export const SEVERE_THRESHOLD = 7;
export const PERSISTENT_DAYS = 3;

type SorenessSeed = { id: string; date: string; region_id: string; severity: number; kind: "soreness" | "pain"; note: string | null };

const SORENESS_SEED: readonly SorenessSeed[] = [
  { id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c01", date: "2026-09-30", region_id: "calves", severity: 4, kind: "soreness", note: null },
  { id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c02", date: "2026-10-05", region_id: "hamstrings", severity: 3, kind: "soreness", note: "After nordics" },
  { id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c03", date: "2026-10-06", region_id: "knee", severity: 4, kind: "pain", note: null },
  { id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c04", date: "2026-10-07", region_id: "knee", severity: 4, kind: "pain", note: "Front of the knee" },
  { id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c05", date: "2026-10-08", region_id: "knee", severity: 3, kind: "pain", note: null },
  { id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c06", date: "2026-10-09", region_id: "shoulder", severity: 8, kind: "pain", note: "During serves" },
  { id: "c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c07", date: "2026-10-10", region_id: "quadriceps", severity: 5, kind: "soreness", note: null },
];

export const FIXTURE_SEVERE_REGION = "shoulder";
export const FIXTURE_PERSISTENT_REGION = "knee";

export function fixtureRegionName(regionId: string): string {
  return isBodyRegionId(regionId) ? BODY_REGION_NAMES[regionId] : regionId;
}

/**
 * The backend rule (`app.services.soreness.evaluate_guidance`) over `pain` entries only, as of
 * `asOf`: `severe` when one is rated 7 or more in the 7 days ending on `asOf`, `persistent`
 * when there are entries on 3 or more consecutive days in that window. Soreness never counts.
 */
export function guidanceAsOf(
  entries: ReadonlyArray<Pick<SorenessEntry, "date" | "region_id" | "severity" | "kind">>,
  regionId: string,
  asOf: string,
): SorenessGuidance {
  const windowStart = addDays(asOf, -(GUIDANCE_WINDOW_DAYS - 1));
  const pain = entries.filter(
    (entry) => entry.region_id === regionId && entry.kind === "pain" && entry.date >= windowStart && entry.date <= asOf,
  );
  const reasons: GuidanceReason[] = [];
  if (pain.some((entry) => entry.severity >= SEVERE_THRESHOLD)) reasons.push("severe");
  const dates = [...new Set(pain.map((entry) => entry.date))].sort();
  let run = 0;
  let previous: string | null = null;
  let longest = 0;
  for (const date of dates) {
    run = previous !== null && addDays(previous, 1) === date ? run + 1 : 1;
    longest = Math.max(longest, run);
    previous = date;
  }
  if (longest >= PERSISTENT_DAYS) reasons.push("persistent");
  return { show: reasons.length > 0, reasons, message: reasons.length > 0 ? GUIDANCE_MESSAGE_FIXTURE : null };
}

/** Each seeded entry with its guidance as of its own date. */
export function seededSoreness(): SorenessEntry[] {
  return SORENESS_SEED.map((seed) => ({
    ...seed,
    region_name: fixtureRegionName(seed.region_id),
    guidance: guidanceAsOf(SORENESS_SEED, seed.region_id, seed.date),
  }));
}

/** `guidance_by_region` as of `asOf` for every region with an entry in the range or the window. */
export function guidanceByRegion(entries: readonly SorenessEntry[], start: string, end: string): Record<string, SorenessGuidance> {
  const windowStart = addDays(end, -(GUIDANCE_WINDOW_DAYS - 1));
  const regions = new Set(
    entries
      .filter((entry) => (entry.date >= start && entry.date <= end) || (entry.date >= windowStart && entry.date <= end))
      .map((entry) => entry.region_id),
  );
  const result: Record<string, SorenessGuidance> = {};
  for (const regionId of [...regions].sort()) result[regionId] = guidanceAsOf(entries, regionId, end);
  return result;
}

/** `GET /soreness?start=<14 days ago>&end=<today>` as the fixture answers it on `FIXTURE_TODAY`. */
export const SORENESS_RANGE_FIXTURE: SorenessRangeResponse = {
  items: seededSoreness(),
  start: FIXTURE_RANGE_START,
  end: FIXTURE_TODAY,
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
