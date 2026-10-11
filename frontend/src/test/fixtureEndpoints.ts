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
 * Phase 4: the athlete (`me`, `updateProfile`; `setFixtureHandedness`), matches, tournaments
 * (October Open ahead, September Open over) and equipment are stateful too; the week starting
 * `FIXTURE_DROPPED_WEEK_START` lists a region that dropped to zero, the week starting
 * `FIXTURE_SURFACE_WEEK_START` is surface-adjusted, and with no dominant hand set the weekly
 * regions and the session explanation carry no split.
 *
 * Only the functions the load, Today, Body, Trends, /you, tournament and session-detail screens
 * call are provided; a test that needs `getSession`, `patchSession`, ... adds its own mocks on top.
 */
import { vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import type {
  ActivityPatch,
  AthleteOut,
  AuthResponse,
  EquipmentDetail,
  EquipmentEventIn,
  EquipmentEventOut,
  EquipmentIn,
  EquipmentListResponse,
  EquipmentOut,
  EquipmentPatch,
  MatchIn,
  MatchOut,
  MatchPatch,
  ProfilePatch,
  SessionDetail,
  TournamentDetail,
  TournamentIn,
  TournamentListResponse,
  TournamentOut,
  TournamentPatch,
  WeeklySummary,
} from "@/lib/api/types";
import { MAX_MATCHES_PER_SESSION, WALKOVER_SCORE, isValidScore, normalizeScore, scoreEndsInRetirement } from "@/lib/tennis/matchForm";
import { USAGE_RESET_EVENTS } from "@/lib/tennis/equipment";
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
  ATHLETE_FIXTURE,
  OCTOBER_DETAIL,
  OCTOBER_OPEN,
  SEPTEMBER_DETAIL,
  SEPTEMBER_OPEN,
  TENNIS_FIXTURE_TODAY,
  authResponse,
  seededEquipment,
} from "./tennisFixtures";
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
      // Engine 0.3.2: per load type, the same numbers last week -> 0 (all null without a logged previous week).
      by_load_type_change_vs_previous_week_pct: Object.fromEntries(
        Object.entries(region.by_load_type).map(([type, value]) => [type, previousEmpty || value <= 0 ? null : 0]),
      ),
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

/**
 * The week starting here also lists the elbow as a region that dropped to zero (engine 0.3.0,
 * docs/LOAD_MODEL.md section 6.9: total 0, both deltas -100).
 */
export const FIXTURE_DROPPED_WEEK_START = "2026-09-14";

/**
 * The week starting here was played on clay (engine 0.3.1, docs/LOAD_MODEL.md section 7.4):
 * the regions the surface multipliers reach, and the week, are `surface_adjusted`. From engine
 * 0.3.2 clay changes impact only, so those are the regions with impact exposure (knee, calves).
 */
export const FIXTURE_SURFACE_WEEK_START = "2026-09-07";
export const FIXTURE_SURFACE_REGIONS: ReadonlySet<string> = new Set(
  WEEKLY_LOAD_FIXTURE.regions.filter((item) => (item.by_load_type.impact ?? 0) > 0).map((item) => item.region_id),
);

function withSurfaceAdjusted(week: WeeklySummary): WeeklySummary {
  return {
    ...week,
    surface_adjusted: true,
    regions: week.regions.map((item) => ({ ...item, surface_adjusted: FIXTURE_SURFACE_REGIONS.has(item.region_id) })),
  };
}

function withDroppedElbow(week: WeeklySummary): WeeklySummary {
  return {
    ...week,
    regions: [
      ...week.regions,
      {
        region_id: "elbow",
        name: "Elbow",
        total: 0,
        confidence: null,
        change_vs_previous_week_pct: -100,
        change_vs_4_week_average_pct: -100,
        by_load_type: {},
        top_contributors: [],
        sessions: 0,
        by_day: week.days.map((day) => ({ date: day.date, total: 0 })),
        side_split: null,
        surface_adjusted: false,
      },
    ],
  };
}

/** The API sends no split while the athlete's dominant hand is not set (section 8.3). */
function withHandedness(week: WeeklySummary): WeeklySummary {
  if (athlete.handedness !== null) return week;
  return { ...week, regions: week.regions.map((item) => ({ ...item, side_split: null })) };
}

/** `GET /load/weekly?start=`: the fixture week moved to `start` (empty, stale or with a dropped region for the special starts). */
export const getWeeklyLoad = vi.fn((start: string): Promise<WeeklySummary> => {
  if (start === FIXTURE_EMPTY_WEEK_START) return settle(redateWeek(EMPTY_WEEKLY_LOAD_FIXTURE, start));
  if (start === FIXTURE_STALE_WEEK_START) {
    return settle(withHandedness(withRegionDeltas(withoutMapped(redateWeek(STALE_WEEKLY_LOAD_FIXTURE, start)), start)));
  }
  const week = withHandedness(withRegionDeltas(withoutMapped(redateWeek(WEEKLY_LOAD_FIXTURE, start)), start));
  if (start === FIXTURE_SURFACE_WEEK_START) return settle(withSurfaceAdjusted(week));
  return settle(start === FIXTURE_DROPPED_WEEK_START ? withDroppedElbow(week) : week);
});

/** `GET /load/sessions/{id}`: the Wednesday explanation under the requested id (no split without a dominant hand). */
export const getSessionLoad = vi.fn((sessionId: string) =>
  settle({
    ...SESSION_LOAD_EXPLANATION_FIXTURE,
    estimate: { ...SESSION_LOAD_EXPLANATION_FIXTURE.estimate, session_id: sessionId },
    side_split: athlete.handedness === null ? {} : SESSION_LOAD_EXPLANATION_FIXTURE.side_split,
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

export const DEFAULT_PAGE_SIZE = 20;

/** `GET /sessions`: an empty history (screens that list sessions add their own mock when they need rows). */
export const listSessions = vi.fn((limit: number = 20, offset: number = 0) => settle({ items: [], total: 0, limit, offset }));

// --- Profile (Phase 4: dominant hand) --------------------------------------------------------

let athlete: AthleteOut = { ...ATHLETE_FIXTURE };

/** Sets the fixture athlete's dominant hand (tests of the "set your dominant hand" prompt). */
export function setFixtureHandedness(handedness: AthleteOut["handedness"]): void {
  athlete = { ...athlete, handedness };
}

/** `GET /auth/me` */
export const me = vi.fn(() => settle(authResponse(athlete)));

/** `PATCH /auth/profile`: stores the dominant hand. */
export const updateProfile = vi.fn((body: ProfilePatch): Promise<AuthResponse> => {
  athlete = { ...athlete, handedness: body.handedness };
  return settle(authResponse(athlete));
});

// --- Matches (Phase 4) -----------------------------------------------------------------------

let matches: MatchOut[] = [];

function invalid(code: string, message: string): ApiError {
  return new ApiError({ status: 422, code, message });
}

/**
 * The backend's `MatchIn` pairing rules (Phase 5 T0): `w/o` goes with `walkover` (a walkover may
 * have no score); `retired_by` only with result `retired` or a score ending in `ret`.
 */
function matchRuleError(score: string | null, result: MatchOut["result"], retiredBy: MatchOut["retired_by"]): string | null {
  if (score !== null && (score === WALKOVER_SCORE) !== (result === "walkover")) return "score 'w/o' and result 'walkover' go together";
  if (retiredBy !== null && result !== "retired" && !scoreEndsInRetirement(score)) return "retired_by needs result 'retired' or a score ending in 'ret'";
  return null;
}

/** `POST /sessions/{id}/matches`: validates the score and pairings like the API and appends. */
export const createMatch = vi.fn((sessionId: string, body: MatchIn): Promise<MatchOut> => {
  const score = body.score === null || body.score === undefined ? null : normalizeScore(body.score);
  if (score !== null && !isValidScore(score)) return Promise.reject(invalid("validation_error", "score must be 1-5 sets like '6-4 7-6(5)'"));
  const ruleError = matchRuleError(score, body.result, body.retired_by ?? null);
  if (ruleError) return Promise.reject(invalid("validation_error", ruleError));
  const existing = matches.filter((item) => item.session_id === sessionId);
  if (existing.length >= MAX_MATCHES_PER_SESSION) {
    return Promise.reject(invalid("too_many_matches", "A session can hold at most 10 matches."));
  }
  const now = new Date().toISOString();
  const created: MatchOut = {
    id: fixtureId("match"),
    session_id: sessionId,
    session_date: TENNIS_FIXTURE_TODAY,
    position: existing.reduce((max, item) => Math.max(max, item.position + 1), 0),
    score,
    result: body.result,
    retired_by: body.retired_by ?? null,
    opponent_level: body.opponent_level ?? null,
    surface: body.surface ?? null,
    self_rating: body.self_rating ?? null,
    tournament_id: body.tournament_id ?? null,
    created_at: now,
    updated_at: now,
  };
  matches = [...matches, created];
  return settle(created);
});

/** `PATCH /matches/{id}` */
export const patchMatch = vi.fn((id: string, body: MatchPatch): Promise<MatchOut> => {
  const stored = matches.find((item) => item.id === id);
  if (!stored) return Promise.reject(notFound("Match"));
  const score = "score" in body ? (body.score ? normalizeScore(body.score) : null) : stored.score;
  const next: MatchOut = { ...stored, ...body, score, result: body.result ?? stored.result, retired_by: "retired_by" in body ? (body.retired_by ?? null) : stored.retired_by, updated_at: new Date().toISOString() };
  const ruleError = matchRuleError(next.score, next.result, next.retired_by);
  if (ruleError) return Promise.reject(invalid("invalid_match", ruleError));
  matches = matches.map((item) => (item.id === id ? next : item));
  return settle(next);
});

/** `DELETE /matches/{id}` */
export const deleteMatch = vi.fn((id: string): Promise<void> => {
  matches = matches.filter((item) => item.id !== id);
  return settle(undefined);
});

/** The matches the fixture API holds for a session (for assertions). */
export function fixtureMatchesOf(sessionId: string): MatchOut[] {
  return matches.filter((item) => item.session_id === sessionId);
}

// --- Tournaments (Phase 4) -------------------------------------------------------------------

let tournaments: TournamentOut[] = [];

function sortedTournaments(): TournamentOut[] {
  return [...tournaments].sort((a, b) => b.start_date.localeCompare(a.start_date) || a.id.localeCompare(b.id));
}

function checkRange(start: string, end: string): ApiError | null {
  if (end < start) return invalid("invalid_range", "end_date must not be before start_date");
  const days = (Date.parse(`${end}T00:00:00Z`) - Date.parse(`${start}T00:00:00Z`)) / 86_400_000;
  return days > 31 ? invalid("invalid_range", "A tournament can last at most 31 days after its start.") : null;
}

/** `GET /tournaments?limit=&offset=` */
export const listTournaments = vi.fn((limit: number = 20, offset: number = 0): Promise<TournamentListResponse> => {
  const all = sortedTournaments();
  return settle({ items: all.slice(offset, offset + limit), total: all.length, limit, offset });
});

/** `POST /tournaments` */
export const createTournament = vi.fn((body: TournamentIn): Promise<TournamentOut> => {
  const problem = checkRange(body.start_date, body.end_date);
  if (problem) return Promise.reject(problem);
  const now = new Date().toISOString();
  const created: TournamentOut = {
    id: fixtureId("tournament"),
    name: body.name.trim(),
    start_date: body.start_date,
    end_date: body.end_date,
    surface: body.surface ?? null,
    location: body.location ?? null,
    created_at: now,
    updated_at: now,
  };
  tournaments = [...tournaments, created];
  return settle(created);
});

/** `GET /tournaments/{id}`: the two seeded ones carry their detail; a new one gets the October brief. */
export const getTournament = vi.fn((id: string): Promise<TournamentDetail> => {
  const stored = tournaments.find((item) => item.id === id);
  if (!stored) return Promise.reject(notFound("Tournament"));
  const base = id === SEPTEMBER_OPEN.id ? SEPTEMBER_DETAIL : OCTOBER_DETAIL;
  return settle({ ...base, ...stored, matches: id === OCTOBER_OPEN.id || id === SEPTEMBER_OPEN.id ? base.matches : [], sessions: id === SEPTEMBER_OPEN.id ? base.sessions : [] });
});

/** `PATCH /tournaments/{id}` */
export const patchTournament = vi.fn((id: string, body: TournamentPatch): Promise<TournamentOut> => {
  const stored = tournaments.find((item) => item.id === id);
  if (!stored) return Promise.reject(notFound("Tournament"));
  const next: TournamentOut = {
    ...stored,
    name: body.name ?? stored.name,
    start_date: body.start_date ?? stored.start_date,
    end_date: body.end_date ?? stored.end_date,
    surface: "surface" in body ? (body.surface ?? null) : stored.surface,
    location: "location" in body ? (body.location ?? null) : stored.location,
    updated_at: new Date().toISOString(),
  };
  const problem = checkRange(next.start_date, next.end_date);
  if (problem) return Promise.reject(problem);
  tournaments = tournaments.map((item) => (item.id === id ? next : item));
  return settle(next);
});

/** `DELETE /tournaments/{id}` */
export const deleteTournament = vi.fn((id: string): Promise<void> => {
  if (!tournaments.some((item) => item.id === id)) return Promise.reject(notFound("Tournament"));
  tournaments = tournaments.filter((item) => item.id !== id);
  return settle(undefined);
});

// --- Equipment (Phase 4) ---------------------------------------------------------------------

let equipment: EquipmentDetail[] = [];
const KIND_ORDER = { racket: 0, strings: 1, shoes: 2 } as const;

function summaryOf(item: EquipmentDetail): EquipmentOut {
  const { events: _events, ...rest } = item;
  void _events;
  return rest;
}

/** `GET /equipment`: active first, then racket, strings, shoes, then oldest first. */
export const listEquipment = vi.fn((): Promise<EquipmentListResponse> =>
  settle({
    items: [...equipment]
      .sort(
        (a, b) =>
          Number(b.active) - Number(a.active) ||
          KIND_ORDER[a.kind] - KIND_ORDER[b.kind] ||
          a.created_at.localeCompare(b.created_at),
      )
      .map(summaryOf),
  }),
);

/** `POST /equipment` */
export const createEquipment = vi.fn((body: EquipmentIn): Promise<EquipmentDetail> => {
  const now = new Date().toISOString();
  const created: EquipmentDetail = {
    id: fixtureId("equipment"),
    kind: body.kind,
    name: body.name.trim(),
    details: body.details ?? null,
    active: body.active,
    created_at: now,
    updated_at: now,
    last_event: null,
    usage_minutes_since_last_event: null,
    events: [],
  };
  equipment = [...equipment, created];
  return settle(created);
});

/** `GET /equipment/{id}` */
export const getEquipment = vi.fn((id: string): Promise<EquipmentDetail> => {
  const stored = equipment.find((item) => item.id === id);
  return stored ? settle(stored) : Promise.reject(notFound("Equipment"));
});

/** `PATCH /equipment/{id}`: an inactive item has no usage count. */
export const patchEquipment = vi.fn((id: string, body: EquipmentPatch): Promise<EquipmentDetail> => {
  const stored = equipment.find((item) => item.id === id);
  if (!stored) return Promise.reject(notFound("Equipment"));
  const active = body.active ?? stored.active;
  const next: EquipmentDetail = {
    ...stored,
    name: body.name ?? stored.name,
    details: "details" in body ? (body.details ?? null) : stored.details,
    active,
    usage_minutes_since_last_event: active ? stored.usage_minutes_since_last_event : null,
    updated_at: new Date().toISOString(),
  };
  equipment = equipment.map((item) => (item.id === id ? next : item));
  return settle(next);
});

/** `DELETE /equipment/{id}` */
export const deleteEquipment = vi.fn((id: string): Promise<void> => {
  if (!equipment.some((item) => item.id === id)) return Promise.reject(notFound("Equipment"));
  equipment = equipment.filter((item) => item.id !== id);
  return settle(undefined);
});

/** `POST /equipment/{id}/events`: a restrung/replaced/started-using date restarts the count at 0. */
export const createEquipmentEvent = vi.fn((id: string, body: EquipmentEventIn): Promise<EquipmentEventOut> => {
  const stored = equipment.find((item) => item.id === id);
  if (!stored) return Promise.reject(notFound("Equipment"));
  if (body.date > TENNIS_FIXTURE_TODAY) return Promise.reject(invalid("date_in_future", "The date can't be in the future."));
  const created: EquipmentEventOut = {
    id: fixtureId("event"),
    equipment_id: id,
    kind: body.kind,
    date: body.date,
    note: body.note ?? null,
    created_at: new Date().toISOString(),
  };
  const resets = USAGE_RESET_EVENTS.has(body.kind);
  const next: EquipmentDetail = {
    ...stored,
    events: [created, ...stored.events],
    last_event: created,
    usage_minutes_since_last_event: resets && stored.active ? 0 : stored.usage_minutes_since_last_event,
  };
  equipment = equipment.map((item) => (item.id === id ? next : item));
  return settle(created);
});

/** `DELETE /equipment/events/{id}` */
export const deleteEquipmentEvent = vi.fn((id: string): Promise<void> => {
  equipment = equipment.map((item) => ({ ...item, events: item.events.filter((entry) => entry.id !== id) }));
  return settle(undefined);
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
  athlete = { ...ATHLETE_FIXTURE };
  matches = [];
  tournaments = [OCTOBER_OPEN, SEPTEMBER_OPEN];
  equipment = seededEquipment();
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
    me,
    updateProfile,
    listSessions,
    createMatch,
    patchMatch,
    deleteMatch,
    listTournaments,
    createTournament,
    getTournament,
    patchTournament,
    deleteTournament,
    listEquipment,
    createEquipment,
    getEquipment,
    patchEquipment,
    deleteEquipment,
    createEquipmentEvent,
    deleteEquipmentEvent,
  ]) {
    fn.mockClear();
  }
}

resetFixtureState();
