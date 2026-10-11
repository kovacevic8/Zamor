/**
 * A stand-in for `@/lib/api/endpoints` that answers the load calls from `loadFixtures.ts` and
 * the Phase 3 calls from `phase3Fixtures.ts`, so the screens and hooks run unchanged without
 * a network:
 *
 *   vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));
 *
 * Every export is a `vi.fn` with the fixture behaviour as its implementation, so a test can
 * queue a failure (`vi.mocked(getWeeklyLoad).mockRejectedValueOnce(...)`) or assert on calls.
 * The fixture week is re-dated to the requested `start`; `FIXTURE_EMPTY_WEEK_START` is empty
 * and `FIXTURE_STALE_WEEK_START` is stale, which gives the screens every state they must
 * render. State is kept in memory exactly as the real API would keep it: a choice made through
 * the picker (`patchActivity` with a `canonical_id`) removes the activity from the unmapped
 * list; vocabulary, wellness and soreness upserts and deletes show up in later GETs; a weekly
 * report can be regenerated three times before a 429. `resetFixtureState()` reseeds everything
 * and clears call history.
 *
 * Only the functions the load, Today, Body, Trends, /you and session-detail screens call are
 * provided; a test that needs `getSession`, `patchSession`, ... adds its own mocks on top.
 */
import { vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import type { ActivityPatch, SessionDetail, WeeklySummary } from "@/lib/api/types";
import type {
  SorenessCreateRequest,
  SorenessCreateResponse,
  SorenessEntry,
  SorenessRangeResponse,
  VocabularyCreateRequest,
  VocabularyItem,
  VocabularyListResponse,
  WeeklyReport,
  WellnessCheckin,
  WellnessRangeResponse,
  WellnessUpsertRequest,
} from "@/lib/phase3/types";
import { addDays } from "@/lib/load/week";
import {
  EMPTY_WEEKLY_LOAD_FIXTURE,
  FIXTURE_EMPTY_WEEK_START,
  FIXTURE_STALE_WEEK_START,
  KB_ACTIVITIES_FIXTURE,
  RECOMPUTE_FIXTURE,
  SESSION_LOAD_EXPLANATION_FIXTURE,
  STALE_WEEKLY_LOAD_FIXTURE,
  WEEKLY_LOAD_FIXTURE,
  redateWeek,
} from "./loadFixtures";
import {
  FIXTURE_FALLBACK_REPORT_START,
  FIXTURE_TODAY,
  FIXTURE_UNAVAILABLE_REPORT_START,
  RESERVED_PHRASES_FIXTURE,
  RESERVED_PHRASE_MESSAGE_FIXTURE,
  REGENERATE_DAILY_LIMIT,
  VOCABULARY_FIXTURE,
  WEEKLY_REPORT_FALLBACK_FIXTURE,
  WEEKLY_REPORT_FIXTURE,
  WEEKLY_REPORT_UNAVAILABLE_FIXTURE,
  baselinesAsOf,
  checkinWithUsual,
  fixtureRegionName,
  guidanceAsOf,
  guidanceByRegion,
  normalizePhrase,
  seededSoreness,
  seededWellness,
  vocabularyItemsByPhrase,
} from "./phase3Fixtures";

// --- Load (Phase 2) --------------------------------------------------------------------------

/** Activities mapped through the picker in this process (fixture state only). */
const mappedActivities = new Set<string>();

function mappedKey(sessionId: string, activityPosition: number): string {
  return `${sessionId}:${String(activityPosition)}`;
}

function withoutMapped(week: WeeklySummary): WeeklySummary {
  if (mappedActivities.size === 0) return week;
  const unmapped = week.unmapped.filter(
    (item) => !mappedActivities.has(mappedKey(item.session_id, item.activity_position)),
  );
  const removedBySession = new Map<string, number>();
  for (const item of week.unmapped) {
    if (unmapped.includes(item)) continue;
    removedBySession.set(item.session_id, (removedBySession.get(item.session_id) ?? 0) + 1);
  }
  return {
    ...week,
    unmapped,
    sessions: week.sessions.map((item) => ({
      ...item,
      unmapped: Math.max(0, item.unmapped - (removedBySession.get(item.session_id) ?? 0)),
    })),
  };
}

/**
 * Engine 0.2.4: each region's `change_vs_previous_week_pct` as the real API would compute it
 * from the week the fixture serves before `start` (null after the empty week, 0 after a week
 * with the same numbers). The 4-week field is static in the fixture.
 */
function withRegionDeltas(week: WeeklySummary, start: string): WeeklySummary {
  const previousEmpty = addDays(start, -7) === FIXTURE_EMPTY_WEEK_START;
  return {
    ...week,
    regions: week.regions.map((region) => ({
      ...region,
      change_vs_previous_week_pct: previousEmpty || region.total <= 0 ? null : 0,
    })),
  };
}

/** Resolves on the next macrotask, so `loading` is observable before the data arrives. */
function settle<T>(value: T): Promise<T> {
  return new Promise((resolve) => {
    setTimeout(() => resolve(value), 0);
  });
}

export const logout = vi.fn(async (): Promise<void> => settle(undefined));

/** `GET /load/weekly?start=`: the fixture week moved to `start` (empty or stale for the two special starts). */
export const getWeeklyLoad = vi.fn((start: string): Promise<WeeklySummary> => {
  if (start === FIXTURE_EMPTY_WEEK_START) return settle(redateWeek(EMPTY_WEEKLY_LOAD_FIXTURE, start));
  if (start === FIXTURE_STALE_WEEK_START) {
    return settle(withRegionDeltas(withoutMapped(redateWeek(STALE_WEEKLY_LOAD_FIXTURE, start)), start));
  }
  return settle(withRegionDeltas(withoutMapped(redateWeek(WEEKLY_LOAD_FIXTURE, start)), start));
});

/** `GET /load/sessions/{id}`: the Wednesday explanation under the requested id. */
export const getSessionLoad = vi.fn((sessionId: string) =>
  settle({
    ...SESSION_LOAD_EXPLANATION_FIXTURE,
    estimate: { ...SESSION_LOAD_EXPLANATION_FIXTURE.estimate, session_id: sessionId },
  }),
);

/** `GET /kb/activities` */
export const listKbActivities = vi.fn(() => settle(KB_ACTIVITIES_FIXTURE));

/** `POST /load/recompute` */
export const recomputeLoad = vi.fn(() => settle(RECOMPUTE_FIXTURE));

/**
 * `PATCH /sessions/{id}/activities/{position}`: a `canonical_id` is remembered so the activity
 * leaves the unmapped list; the returned detail is not used by the load screens.
 */
export const patchActivity = vi.fn(
  async (sessionId: string, position: number, patch: ActivityPatch): Promise<SessionDetail> => {
    if (patch.canonical_id) mappedActivities.add(mappedKey(sessionId, position));
    return settle({ id: sessionId } as SessionDetail);
  },
);

// --- Vocabulary (Phase 3) --------------------------------------------------------------------

let vocabulary: VocabularyItem[] = [];
let nextId = 0;

function fixtureId(prefix: string): string {
  nextId += 1;
  return `${prefix}-${String(nextId).padStart(4, "0")}`;
}

function notFound(what: string): ApiError {
  return new ApiError({ status: 404, code: "not_found", message: `${what} not found.` });
}

/** `GET /vocabulary`: sorted by normalised phrase. */
export const listVocabulary = vi.fn((): Promise<VocabularyListResponse> =>
  settle({ kb_version: VOCABULARY_FIXTURE.kb_version, items: vocabularyItemsByPhrase(vocabulary) }),
);

/**
 * `POST /vocabulary`: upserts by normalised phrase; the activity name comes from the KB fixture.
 * A repeat phrase is a 422 `reserved_phrase`, as in the API.
 */
export const createVocabulary = vi.fn((body: VocabularyCreateRequest): Promise<VocabularyItem> => {
  const phrase = normalizePhrase(body.phrase);
  if (phrase.length === 0) {
    return Promise.reject(
      new ApiError({ status: 422, code: "validation_error", message: "phrase needs at least one letter or number" }),
    );
  }
  if (RESERVED_PHRASES_FIXTURE.includes(phrase)) {
    return Promise.reject(new ApiError({ status: 422, code: "reserved_phrase", message: RESERVED_PHRASE_MESSAGE_FIXTURE }));
  }
  const activity = KB_ACTIVITIES_FIXTURE.items.find((item) => item.id === body.canonical_id);
  if (!activity) {
    return Promise.reject(new ApiError({ status: 422, code: "validation_error", message: "Unknown activity." }));
  }
  const existing = vocabulary.find((item) => item.phrase_normalized === phrase);
  const item: VocabularyItem = {
    id: existing?.id ?? fixtureId("vocab"),
    phrase_normalized: phrase,
    canonical_id: activity.id,
    activity_name: activity.name,
    confirmed_at: new Date().toISOString(),
  };
  vocabulary = [...vocabulary.filter((entry) => entry.id !== item.id), item];
  return settle(item);
});

/** `DELETE /vocabulary/{id}` */
export const deleteVocabulary = vi.fn((id: string): Promise<void> => {
  if (!vocabulary.some((item) => item.id === id)) return Promise.reject(notFound("Phrase"));
  vocabulary = vocabulary.filter((item) => item.id !== id);
  return settle(undefined);
});

// --- Wellness (Phase 3) ----------------------------------------------------------------------

let wellness = new Map<string, WellnessCheckin>();

function wellnessEntries(): WellnessCheckin[] {
  return [...wellness.values()].sort((a, b) => a.date.localeCompare(b.date));
}

/** `PUT /wellness/{date}`: upserts and compares the day with the 28 days before it. */
export const putWellness = vi.fn((date: string, body: WellnessUpsertRequest): Promise<WellnessCheckin> => {
  const others = wellnessEntries().filter((entry) => entry.date !== date);
  const entry = checkinWithUsual(date, { ...body, note: body.note ? body.note : null }, baselinesAsOf(others, date));
  wellness.set(date, entry);
  return settle(entry);
});

/** `GET /wellness?start=&end=`: the check-ins in the range, oldest first, plus the baselines as of `end`. */
export const getWellness = vi.fn((start: string, end: string): Promise<WellnessRangeResponse> =>
  settle({
    items: wellnessEntries().filter((entry) => entry.date >= start && entry.date <= end),
    baselines: baselinesAsOf(wellnessEntries(), end),
    start,
    end,
  }),
);

/** `DELETE /wellness/{date}` */
export const deleteWellness = vi.fn((date: string): Promise<void> => {
  if (!wellness.has(date)) return Promise.reject(notFound("Check-in"));
  wellness.delete(date);
  return settle(undefined);
});

// --- Soreness and pain (Phase 3) -------------------------------------------------------------

let soreness: SorenessEntry[] = [];

/** `POST /soreness`: stores the entry and attaches the guidance as of its date and as of `FIXTURE_TODAY`. */
export const createSoreness = vi.fn((body: SorenessCreateRequest): Promise<SorenessCreateResponse> => {
  const stored = { ...body, note: body.note ? body.note : null, id: fixtureId("sore") };
  const all = [...soreness, stored];
  const entry: SorenessEntry = {
    ...stored,
    region_name: fixtureRegionName(body.region_id),
    guidance: guidanceAsOf(all, body.region_id, body.date),
  };
  soreness = [...soreness, entry];
  return settle({ ...entry, guidance_today: guidanceAsOf(soreness, body.region_id, FIXTURE_TODAY) });
});

/** `GET /soreness?start=&end=`: entries in the range, oldest first, plus the guidance per region as of `end`. */
export const getSoreness = vi.fn((start: string, end: string): Promise<SorenessRangeResponse> =>
  settle({
    items: soreness
      .filter((entry) => entry.date >= start && entry.date <= end)
      .sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id)),
    start,
    end,
    guidance_by_region: guidanceByRegion(soreness, start, end),
  }),
);

/** `DELETE /soreness/{id}` */
export const deleteSoreness = vi.fn((id: string): Promise<void> => {
  if (!soreness.some((entry) => entry.id === id)) return Promise.reject(notFound("Entry"));
  soreness = soreness.filter((entry) => entry.id !== id);
  return settle(undefined);
});

// --- Weekly narrative (Phase 3) --------------------------------------------------------------

const regenerations = new Map<string, number>();

function reportFor(start: string): WeeklyReport {
  if (start === FIXTURE_UNAVAILABLE_REPORT_START) return { ...WEEKLY_REPORT_UNAVAILABLE_FIXTURE, week_start: start };
  if (start === FIXTURE_FALLBACK_REPORT_START) return { ...WEEKLY_REPORT_FALLBACK_FIXTURE, week_start: start };
  return { ...WEEKLY_REPORT_FIXTURE, week_start: start };
}

/** `GET /reports/weekly?start=`: ok for any week, fallback and unavailable for the two special starts. */
export const getWeeklyReport = vi.fn((start: string): Promise<WeeklyReport> => settle(reportFor(start)));

/** `POST /reports/weekly/regenerate?start=`: a fresh `generated_at`, 429 after the daily limit. */
export const regenerateWeeklyReport = vi.fn((start: string): Promise<WeeklyReport> => {
  const count = (regenerations.get(start) ?? 0) + 1;
  regenerations.set(start, count);
  if (count > REGENERATE_DAILY_LIMIT) {
    return Promise.reject(
      new ApiError({
        status: 429,
        code: "regenerate_limit",
        message: "You have regenerated this week's report 3 times today.",
        retryAfter: 3600,
      }),
    );
  }
  const report = reportFor(start);
  return settle({ ...report, generated_at: report.status === "unavailable" ? null : new Date().toISOString() });
});

// --- Reset -----------------------------------------------------------------------------------

/** Forgets picker choices, reseeds the Phase 3 stores and clears call history (tests call this between cases). */
export function resetFixtureState(): void {
  mappedActivities.clear();
  vocabulary = [...VOCABULARY_FIXTURE.items];
  wellness = new Map(seededWellness().map((entry) => [entry.date, entry]));
  soreness = seededSoreness();
  regenerations.clear();
  nextId = 0;
  for (const fn of [
    logout,
    getWeeklyLoad,
    getSessionLoad,
    listKbActivities,
    recomputeLoad,
    patchActivity,
    listVocabulary,
    createVocabulary,
    deleteVocabulary,
    putWellness,
    getWellness,
    deleteWellness,
    createSoreness,
    getSoreness,
    deleteSoreness,
    getWeeklyReport,
    regenerateWeeklyReport,
  ]) {
    fn.mockClear();
  }
}

resetFixtureState();
