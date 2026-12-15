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
 * Phase 5: grants, the sharing summary (people with an active grant), the access log, both sides
 * of the guardian link and the shared reads are stateful too (`sharingFixtures.ts`). Launch
 * final L3: a new grant is `pending_acceptance` with a masked email and no name whatever the
 * email (own email: `422`; `setFixtureGrantRateLimited(true)`: `429`); `acceptFixtureGrant` /
 * `declineFixtureGrant` play the person answering; the caller's own invitations (accept /
 * decline) need a confirmed email;
 * `setFixtureMinor(true)` makes the athlete 15. A shared read for an athlete or category that is
 * not shared is the API's single 404.
 *
 * Phase 5 planning (`planningFixtures.ts`): open proposals, own plans, accept / decline,
 * the comparison of the accepted plan, the coach's groups (create, withdraw), the weekly
 * overview (empty for `FIXTURE_EMPTY_WEEK_START`) and the guardian's copy of Nora's proposals are
 * stateful too. Proposing to an athlete who does not share training as coach is the API's 404.
 *
 * Phase 6 account: `exportAccount` answers a small file per format named
 * `zamor-export-<FIXTURE_TODAY>.<ext>` and is a 429 `rate_limited` (Retry-After 2700 s) after
 * `FIXTURE_EXPORT_LIMIT` exports; `deleteAccount` is a 422 unless `confirm` is exactly `DELETE`,
 * a 401 `invalid_credentials` unless the password is `FIXTURE_ACCOUNT_PASSWORD`, and otherwise
 * marks the account deleted (`isFixtureAccountDeleted()`), after which every account call is a
 * 401 `not_authenticated`.
 *
 * Launch final: `me` reports `email_verified` (true unless `setFixtureEmailVerified(false)`, when
 * creating a grant, widening one, a guardian invite, redeeming a code, accepting a guardian
 * link, a guardian's approval, invitations and group proposals are `403 email_not_verified`);
 * `updateProfile` takes a display name (contact details: `422 display_name_not_allowed`);
 * `resendVerification` and `changeEmail` (wrong password, same address) answer like the API.
 *
 * Phase 6 imports, reconciliation, recovery, analyses and Ask Zamor: `phase6Endpoints.ts`
 * (re-exported here, reset with everything else). Provider connections (WHOOP, Garmin):
 * `connectionsEndpoints.ts`, likewise. Phase 7b teams, memberships and records: `teamsEndpoints.ts`,
 * likewise.
 *
 * Only the functions the load, Today, Body, Trends, /you, tournament and session-detail screens
 * call are provided; a test that needs `getSession`, `patchSession`, ... adds its own mocks on top.
 */
import { validationFailure } from "./validationFixtures";
import { vi } from "vitest";
import { resetPhase6FixtureState, wearableLinkedSessionIds } from "./phase6Endpoints";
import { resetConnectionsFixtureState } from "./connectionsEndpoints";
import { resetTeamsFixtureState } from "./teamsEndpoints";
import { resetIllnessFixtureState } from "./illnessEndpoints";
import { resetHealthRecordsFixtureState } from "./healthRecordsEndpoints";
import type { SessionDateRange } from "@/lib/api/endpoints";
import type {
  CoachDigestResponse,
  GroupPlanCreate,
  GroupPlanListResponse,
  GroupPlanOut,
  GuardianProposalListResponse,
  PlanAcceptRequest,
  PlanAcceptResponse,
  PlanCreate,
  PlannedSessionListResponse,
  PlannedSessionOut,
  PlannedVsActual,
} from "@/lib/api/types";
import {
  COMPARISON_FIXTURE,
  PLANNING_IDS,
  digestFixture,
  seededGroups,
  seededGuardianProposals,
  seededOwnPlans,
  seededProposals,
} from "./planningFixtures";
import { ApiError, type ApiFile } from "@/lib/api/client";
import type {
  AccountDeleteRequest,
  SessionSummary,
  SessionListResponse,
  ExportFormat,
  AccessLogItem,
  AccessLogResponse,
  DataCategory,
  GrantCreate,
  GrantListResponse,
  GrantOut,
  GrantPatch,
  GuardianApproveRequest,
  GuardianGrantView,
  InvitationAcceptRequest,
  InvitationDecision,
  InvitationListResponse,
  InvitationOut,
  GuardianInviteCreated,
  GuardianLinkListResponse,
  GuardianLinkOut,
  GuardianMinorOut,
  GuardianMinorsResponse,
  SharedAthleteOut,
  SharedAthletesResponse,
  SharedMatchListResponse,
  SharedSessionListResponse,
  SharedSessionOut,
  SharingSummary,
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
  Sport,
  SportCapabilities,
  TournamentDetail,
  TournamentIn,
  TournamentListResponse,
  TournamentOut,
  TournamentPatch,
  WeeklySummary,
} from "@/lib/api/types";
import { ALL_CAPABILITIES, NO_CAPABILITIES } from "@/lib/sport/capabilities";
import { MAX_MATCHES_PER_SESSION, WALKOVER_SCORE, isValidScore, normalizeScore, scoreEndsInRetirement } from "@/lib/tennis/matchForm";
import { USAGE_RESET_EVENTS } from "@/lib/tennis/equipment";
import type {
  BodyAreasResponse,
  SafetyNotesResponse,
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
import { PROPOSAL_TITLES } from "@/lib/planning/copy";
import {
  EMPTY_WEEKLY_LOAD_FIXTURE,
  FIXTURE_EMPTY_WEEK_START,
  FIXTURE_STALE_WEEK_START,
  KB_ACTIVITIES_FIXTURE,
  RECOMPUTE_FIXTURE,
  SESSION_LOAD_EXPLANATION_FIXTURE,
  STALE_WEEKLY_LOAD_FIXTURE,
  SESSION_DETAIL_FIXTURE,
  WEEKLY_LOAD_FIXTURE,
  redateWeek,
} from "./loadFixtures";
import {
  ELIGIBLE_GRANTEES,
  FIXTURE_GUARDIAN_CODE,
  FIXTURE_INVITE_CODE,
  REDEEMED_MINOR,
  SHARING_IDS,
  anaSharedAthlete,
  seededAccessLog,
  seededGrants,
  seededGuardianLinks,
  seededGuardianMinors,
  seededInvitations,
  seededSharedAthletes,
} from "./sharingFixtures";
import {
  SEPTEMBER_MATCHES,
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
  BODY_AREAS_FIXTURE,
  SAFETY_NOTES_FIXTURE,
  baselinesAsOf,
  checkinWithUsual,
  guidanceAsOf,
  guidanceByArea,
  guidanceByRegion,
  sleepSummaryAsOf,
  sorenessRow,
  normalizePhrase,
  seededSoreness,
  seededWellness,
  vocabularyItemsByPhrase,
} from "./phase3Fixtures";

// --- Account (Phase 6) ------------------------------------------------------------------------

export const FIXTURE_ACCOUNT_PASSWORD = "correct horse battery";
export const FIXTURE_EXPORT_LIMIT = 5;
export const FIXTURE_EXPORT_RETRY_AFTER = 2700;

const EXPORT_FILES: Record<ExportFormat, { ext: string; type: string; body: string }> = {
  json: { ext: "json", type: "application/json", body: '{"export_version":"1","tables":{}}' },
  csv: { ext: "zip", type: "application/zip", body: "PK" },
  pdf: { ext: "pdf", type: "application/pdf", body: "%PDF-1.4" },
};

let exportCount = 0;
let accountDeleted = false;

function notAuthenticated(): ApiError {
  return new ApiError({ status: 401, code: "not_authenticated", message: "Not authenticated." });
}

export function isFixtureAccountDeleted(): boolean {
  return accountDeleted;
}

/** `GET /account/export?format=`: the file and its `Content-Disposition` name; 429 past the limit. */
export const exportAccount = vi.fn((format: ExportFormat): Promise<ApiFile> => {
  if (accountDeleted) return Promise.reject(notAuthenticated());
  if (exportCount >= FIXTURE_EXPORT_LIMIT) {
    return Promise.reject(
      new ApiError({ status: 429, code: "rate_limited", message: "Too many exports. Try again later.", retryAfter: FIXTURE_EXPORT_RETRY_AFTER }),
    );
  }
  exportCount += 1;
  const file = EXPORT_FILES[format];
  return settle({ blob: new Blob([file.body], { type: file.type }), filename: `zamor-export-${FIXTURE_TODAY}.${file.ext}` });
});

/** `POST /account/delete`: 422 unless `confirm` is exactly DELETE, 401 for a wrong password, else 204. */
export const deleteAccount = vi.fn((body: AccountDeleteRequest): Promise<void> => {
  if (accountDeleted) return Promise.reject(notAuthenticated());
  if ((body.confirm as string) !== "DELETE" || body.password.length === 0) {
    return Promise.reject(
      validationFailure("confirm", "literal_error", "Input should be 'DELETE'"),
    );
  }
  if (body.password !== FIXTURE_ACCOUNT_PASSWORD) {
    return Promise.reject(new ApiError({ status: 401, code: "invalid_credentials", message: "Password is incorrect." }));
  }
  accountDeleted = true;
  return settle(undefined);
});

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

/**
 * Launch final L4: `previous_week`, the week before `start` from the same response. Logged
 * whenever the served week carries a week-level change (the engine computes one only for a logged
 * previous week), with the total the static +38.2% implies; the empty fixture week itself has no
 * change, so its previous week is `logged: false` with zeros. After the empty fixture week the
 * previous week lists no regions (the fixture's region deltas are null there: nothing in both weeks).
 */
export const FIXTURE_PREVIOUS_WEEK_TOTAL = 988;
export function withPreviousWeek(week: WeeklySummary, start: string): WeeklySummary {
  const previousStart = addDays(start, -7);
  const logged = week.change_vs_previous_week_pct !== null;
  const noRegions = !logged || previousStart === FIXTURE_EMPTY_WEEK_START;
  return {
    ...week,
    previous_week: {
      start: previousStart,
      end: addDays(start, -1),
      logged,
      total_session_rpe_load: logged ? FIXTURE_PREVIOUS_WEEK_TOTAL : 0,
      days_logged: logged ? 3 : 0,
      sessions: logged ? 3 : 0,
      regions: noRegions
        ? []
        : WEEKLY_LOAD_FIXTURE.regions
            .filter((region) => region.total > 0)
            .map((region) => ({ region_id: region.region_id, name: region.name, total: region.total, by_load_type: { ...region.by_load_type } })),
      confidence: logged ? 0.6 : null,
      source: logged ? "reported" : null,
      unit: "AU",
      label: "Estimated",
    },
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
  if (start === FIXTURE_EMPTY_WEEK_START) return settle(withPreviousWeek(redateWeek(EMPTY_WEEKLY_LOAD_FIXTURE, start), start));
  if (start === FIXTURE_STALE_WEEK_START) {
    return settle(withPreviousWeek(withHandedness(withRegionDeltas(withoutMapped(redateWeek(STALE_WEEKLY_LOAD_FIXTURE, start)), start)), start));
  }
  const week = withPreviousWeek(withHandedness(withRegionDeltas(withoutMapped(redateWeek(WEEKLY_LOAD_FIXTURE, start)), start)), start);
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
    return settle({ id: sessionId, wearable_linked: false } as SessionDetail);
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
      validationFailure("phrase", "value_error", "Value error, phrase needs at least one letter or number"),
    );
  }
  if (RESERVED_PHRASES_FIXTURE.includes(phrase)) {
    return Promise.reject(new ApiError({ status: 422, code: "reserved_phrase", message: RESERVED_PHRASE_MESSAGE_FIXTURE }));
  }
  const activity = KB_ACTIVITIES_FIXTURE.items.find((item) => item.id === body.canonical_id);
  if (!activity) {
    return Promise.reject(new ApiError({ status: 422, code: "unknown_activity", message: "That activity isn't in the knowledge base. Pick one from the list." }));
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

// --- Rest days (2026-12-02) ------------------------------------------------------------------

/** `PUT /rest-days/{date}`: answers the marked day (the fixture weeks carry no day states). */
export const markRestDay = vi.fn((date: string): Promise<{ date: string }> => settle({ date }));

/** `DELETE /rest-days/{date}`. */
export const unmarkRestDay = vi.fn((date: string): Promise<void> => settle(date ? undefined : undefined));

// --- Wellness (Phase 3) ----------------------------------------------------------------------

let wellness = new Map<string, WellnessCheckin>();

function wellnessEntries(): WellnessCheckin[] {
  return [...wellness.values()].sort((a, b) => a.date.localeCompare(b.date));
}

/** `PUT /wellness/{date}`: upserts and compares the day with the 28 days before it. */
export const putWellness = vi.fn((date: string, body: WellnessUpsertRequest): Promise<WellnessCheckin> => {
  const others = wellnessEntries().filter((entry) => entry.date !== date);
  const entry = checkinWithUsual(date, { ...body, note: body.note ? body.note : null }, others);
  wellness.set(date, entry);
  return settle(entry);
});

/** `GET /wellness?start=&end=`: the check-ins in the range, oldest first, plus the baselines as of `end`. */
export const getWellness = vi.fn((start: string, end: string): Promise<WellnessRangeResponse> =>
  settle({
    items: wellnessEntries().filter((entry) => entry.date >= start && entry.date <= end),
    baselines: baselinesAsOf(wellnessEntries(), end),
    sleep: sleepSummaryAsOf(wellnessEntries(), end),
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

/** `POST /soreness`: stores the entry and attaches its area's guidance as of its date and as of `FIXTURE_TODAY`. */
export const createSoreness = vi.fn((body: SorenessCreateRequest): Promise<SorenessCreateResponse> => {
  const row = sorenessRow({ ...body, note: body.note ? body.note : null, id: fixtureId("sore") });
  const entry: SorenessEntry = { ...row, guidance: guidanceAsOf([...soreness, row], row, body.date) };
  soreness = [...soreness, entry];
  return settle({ ...entry, guidance_today: guidanceAsOf(soreness, row, FIXTURE_TODAY) });
});

/** `GET /soreness?start=&end=`: entries in the range, oldest first, plus the guidance per area and side as of `end`. */
export const getSoreness = vi.fn((start: string, end: string): Promise<SorenessRangeResponse> =>
  settle({
    items: soreness
      .filter((entry) => entry.date >= start && entry.date <= end)
      .sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id)),
    start,
    end,
    guidance_by_area: guidanceByArea(soreness, start, end),
    guidance_by_region: guidanceByRegion(soreness, start, end),
  }),
);

/** `GET /soreness/areas`: the fixed lists the pain log is entered from. */
export const getSorenessAreas = vi.fn((): Promise<BodyAreasResponse> => settle(BODY_AREAS_FIXTURE));

/** `GET /safety-info`: the two static notes. */
export const getSafetyInfo = vi.fn((): Promise<SafetyNotesResponse> => settle(SAFETY_NOTES_FIXTURE));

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

/**
 * `GET /sessions`: session summaries (newest first, as the API orders them); empty unless a test
 * sets them. `from` / `to` filter inclusively before paging, and `invalid_range` follows
 * docs/API.md. `wearable_linked` is also true for any session a fixture workout is linked to or
 * was added as, as the API derives it.
 */
let sessionSummaries: SessionSummary[] = [];

export function setFixtureSessions(items: SessionSummary[]): void {
  sessionSummaries = [...items].sort((a, b) => (a.session_date === b.session_date ? b.created_at.localeCompare(a.created_at) : a.session_date < b.session_date ? 1 : -1));
}

const MAX_SESSION_RANGE_DAYS = 366;

export const listSessions = vi.fn((limit: number = 20, offset: number = 0, range: SessionDateRange = {}): Promise<SessionListResponse> => {
  const { from, to } = range;
  if (from && to && (to < from || (Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000 + 1 > MAX_SESSION_RANGE_DAYS)) {
    return Promise.reject(new ApiError({ status: 422, code: "invalid_range", message: "The date range must run forwards and cover at most 366 days." }));
  }
  const linked = wearableLinkedSessionIds();
  const matching = sessionSummaries
    .filter((item) => (!from || item.session_date >= from) && (!to || item.session_date <= to))
    .map((item) => ({ ...item, wearable_linked: item.wearable_linked || linked.has(item.id) }));
  return settle({ items: matching.slice(offset, offset + limit), total: matching.length, limit, offset });
});

// --- Profile (Phase 4: dominant hand) --------------------------------------------------------

let athlete: AthleteOut = { ...ATHLETE_FIXTURE };

/** Sets the fixture athlete's dominant hand (tests of the "set your dominant hand" prompt). */
export function setFixtureHandedness(handedness: AthleteOut["handedness"]): void {
  athlete = { ...athlete, handedness };
}

/** Sets how the fixture athlete hits a backhand (unset in the fixture; the left-and-right sentence on Body needs it). */
export function setFixtureBackhand(backhand: AthleteOut["backhand"]): void {
  athlete = { ...athlete, backhand };
}

/**
 * Phase 7: the backend's `capabilities_for` as the fixture knows it (docs/API.md "Sport
 * capabilities"): tennis among the sports grants every flag, any other sport grants none.
 */
export function fixtureCapabilities(sports: readonly Sport[]): SportCapabilities {
  return sports.includes("tennis") ? ALL_CAPABILITIES : NO_CAPABILITIES;
}

/** Sets the fixture athlete's sports (and with them the capabilities `me` reports). */
export function setFixtureSports(primary: Sport, secondary: readonly Sport[] = []): void {
  athlete = { ...athlete, primary_sport: primary, secondary_sports: [...secondary], capabilities: fixtureCapabilities([primary, ...secondary]) };
}

function seededKimGrant(): GrantOut {
  const kim = seededGrants().find((grant) => grant.id === SHARING_IDS.kimGrant);
  if (!kim) throw new Error("fixture: Coach Kim's grant is missing");
  return kim;
}

/**
 * Minor with an ACTIVE guardian link to Alex, a coach grant to Coach Kim that Alex approved
 * (active) and a guardian grant to Alex (active). Call after `setFixtureMinor(true)`.
 */
export function seedFixtureApprovedByGuardian(): void {
  const [alex] = seededGuardianLinks();
  if (!alex) throw new Error("fixture: Alex's link is missing");
  guardianLinks = [
    {
      ...alex,
      status: "active",
      accepted_at: "2026-10-01T08:00:00Z",
      active_from: "2026-10-03T08:00:00Z",
    },
  ];
  const kim = seededKimGrant();
  grants = [
    {
      ...kim,
      id: "5c1f0000-0000-4000-8000-000000000031",
      role: "guardian",
      categories: ["wellness"],
      purpose: "Family",
      grantee_display_name: "Alex",
    },
    { ...kim, guardian_approved_at: "2026-10-04T09:00:00Z" },
  ];
}

/** Adds a grant row whose stored role the API does not recognise (`role: null`, listed as `revoked`). */
export function addFixtureUnknownRoleGrant(): string {
  const kim = seededKimGrant();
  const id = "5c1f0000-0000-4000-8000-000000000041";
  grants = [...grants, { ...kim, id, role: null, status: "revoked", categories: ["training"], purpose: "Old sharing", grantee_display_name: "Jo" }];
  return id;
}

/** Makes the fixture athlete 15 (born 1 Mar 2011) or the adult default again. */
export function setFixtureMinor(minor: boolean): void {
  athlete = minor ? { ...athlete, date_of_birth: "2011-03-01", is_minor: true } : { ...athlete, date_of_birth: ATHLETE_FIXTURE.date_of_birth, is_minor: false };
}

// --- Account emails (launch final) ------------------------------------------------------------

/** The fixture account's email; confirmed unless `setFixtureEmailVerified(false)`. */
export const FIXTURE_EMAIL = "sam@example.com";
let emailVerified = true;

/** Makes the fixture account unconfirmed (gated actions answer `403 email_not_verified`) or confirmed again. */
export function setFixtureEmailVerified(verified: boolean): void {
  emailVerified = verified;
}

function emailNotVerified(): ApiError {
  return new ApiError({
    status: 403,
    code: "email_not_verified",
    message: "Please confirm your email address first. You can ask for a new link in Settings.",
  });
}

/** `GET /auth/me` */
export const me = vi.fn(() => settle(authResponse(athlete, emailVerified, FIXTURE_EMAIL, primaryUse)));

/** Phase 7b: how the fixture account uses Zamor (`UserOut.primary_use`), athlete unless set. */
let primaryUse: AuthResponse["user"]["primary_use"] = "athlete";
export function setFixturePrimaryUse(use: AuthResponse["user"]["primary_use"]): void {
  primaryUse = use;
}

/** The backend's display-name filter, roughly: an `@`, a URL/domain or 7+ digits is refused. */
const CONTACT_LIKE = /@|https?:|www\.|\.(?:com|net|org|io)\b|(?:\d[\s-]?){7,}/i;

/** `PATCH /auth/profile`: stores the dominant hand and/or the display name (contact details: 422). */
export const updateProfile = vi.fn((body: ProfilePatch): Promise<AuthResponse> => {
  if (typeof body.display_name === "string" && CONTACT_LIKE.test(body.display_name)) {
    return Promise.reject(
      invalid("display_name_not_allowed", "Names can't include contact details like phone numbers, emails or social handles."),
    );
  }
  // Phase 7: the resulting pair must be consistent (the stored value stands in for an absent field).
  const primary = body.primary_sport ?? athlete.primary_sport;
  const secondary = body.secondary_sports ?? athlete.secondary_sports;
  if (secondary.includes(primary)) {
    return Promise.reject(invalid("sports_conflict", "Your main sport is already covered. Pick other sports as secondary sports."));
  }
  // Phase 7b: staff / guardian need an adult (`403 adults_only`); athlete is always allowed.
  if (body.primary_use && body.primary_use !== "athlete" && athlete.is_minor) {
    return Promise.reject(new ApiError({ status: 403, code: "adults_only", message: "This is for people aged 18 or over." }));
  }
  if (body.primary_use) primaryUse = body.primary_use;
  athlete = {
    ...athlete,
    ...(body.handedness !== undefined ? { handedness: body.handedness } : {}),
    ...(body.backhand !== undefined ? { backhand: body.backhand } : {}),
    ...(body.max_heart_rate !== undefined ? { max_heart_rate: body.max_heart_rate } : {}),
    ...(typeof body.display_name === "string" ? { display_name: body.display_name.trim() } : {}),
    primary_sport: primary,
    secondary_sports: [...secondary],
    capabilities: fixtureCapabilities([primary, ...secondary]),
  };
  return settle(authResponse(athlete, emailVerified, FIXTURE_EMAIL, primaryUse));
});

/** `POST /auth/resend-verification`: 204. */
export const resendVerification = vi.fn((): Promise<void> => settle(undefined));

/** `POST /auth/change-email`: wrong password 400, the same address 422, else 202. */
export const changeEmail = vi.fn((body: { new_email: string; password: string }): Promise<{ status: "accepted" }> => {
  if (body.password !== FIXTURE_ACCOUNT_PASSWORD) {
    return Promise.reject(new ApiError({ status: 400, code: "wrong_password", message: "Password is incorrect." }));
  }
  if (body.new_email.trim().toLowerCase() === FIXTURE_EMAIL) {
    return Promise.reject(invalid("email_unchanged", "That's already the email address on your account."));
  }
  return settle({ status: "accepted" as const });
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
export const createMatch = vi.fn((sessionId: string, body: MatchIn & Pick<MatchOut, "format" | "games_played" | "doubles">): Promise<MatchOut> => {
  const score = body.score === null || body.score === undefined ? null : normalizeScore(body.score);
  if (score !== null && !isValidScore(score)) return Promise.reject(validationFailure("score", "value_error", "Value error, score must be 1-5 sets like '6-4 7-6(5)'"));
  const ruleError = matchRuleError(score, body.result, body.retired_by ?? null);
  if (ruleError) return Promise.reject(validationFailure("result", "value_error", `Value error, ${ruleError}`));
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
    format: body.format ?? null,
    games_played: body.games_played ?? null,
    doubles: body.doubles ?? null,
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


// --- Sharing (Phase 5) -----------------------------------------------------------------------

let grants: GrantOut[] = [];
let sharedAthletes: SharedAthleteOut[] = [];
let invitations: InvitationOut[] = [];
let grantRateLimited = false;
let acceptNeedsGuardian = false;
/** The typed email of each fixture grant made in this test (the API keeps only a keyed hash). */
const grantEmails = new Map<string, string>();
let accessLog: AccessLogItem[] = [];
let guardianMinors: GuardianMinorOut[] = [];
let guardianLinks: GuardianLinkOut[] = [];

/** The API's single denial for sharing: the same 404 for every reason. */
function sharedNotFound(): ApiError {
  return new ApiError({ status: 404, code: "not_found", message: "Not found." });
}

function conflict(code: string, message: string): ApiError {
  return new ApiError({ status: 409, code, message });
}

const NOW_STAMP = "2026-10-10T12:00:00Z";

/** `GET /sharing/grants`: newest first. */
export const listGrants = vi.fn((): Promise<GrantListResponse> => settle({ items: [...grants] }));

/** "b***@example.com": the API's mask of the email the owner typed. */
function emailHint(email: string): string {
  const [local = "", domain = ""] = email.split("@");
  return `${local.slice(0, 1)}***@${domain}`;
}

function isLive(grant: GrantOut): boolean {
  return grant.status === "active" || grant.status === "pending_guardian" || grant.status === "pending_acceptance";
}

/** Test helper: the next `POST /sharing/grants` is `429 rate_limited` (or not). */
export function setFixtureGrantRateLimited(limited: boolean): void {
  grantRateLimited = limited;
}

/**
 * `POST /sharing/grants` (launch final L3): the same `201 pending_acceptance` for any email (no
 * name, a masked email); only the athlete's own email is refused. One live grant per typed email.
 */
export const createGrant = vi.fn((body: GrantCreate): Promise<GrantOut> => {
  if (!emailVerified) return Promise.reject(emailNotVerified());
  if (grantRateLimited) {
    return Promise.reject(new ApiError({ status: 429, code: "rate_limited", message: "You've sent a lot of sharing invitations today. Please try again later.", retryAfter: 3600 }));
  }
  const email = body.grantee_email.trim().toLowerCase();
  if (body.role === "guardian" && !athlete.is_minor) return Promise.reject(invalid("guardian_not_applicable", "Guardian links are for athletes under 18."));
  if (body.role === "family" && athlete.is_minor) return Promise.reject(invalid("family_not_applicable", "Family sharing is for athletes 18 or older."));
  if (email === FIXTURE_EMAIL) {
    return Promise.reject(invalid("grantee_not_eligible", "That's your own email. Enter the email of the person you want to share with."));
  }
  const existingName = ELIGIBLE_GRANTEES[email];
  if (grants.some((grant) => isLive(grant) && (grantEmails.get(grant.id) === email || (existingName !== undefined && grant.grantee_display_name === existingName)))) {
    return Promise.reject(conflict("grant_exists", "You already share with this person. Edit that sharing instead."));
  }
  nextId += 1;
  const grant: GrantOut = {
    id: `5c1f0000-0000-4000-8000-9${String(nextId).padStart(11, "0")}`,
    role: body.role,
    categories: [...body.categories],
    purpose: body.purpose,
    grantee_display_name: null,
    grantee_email_hint: emailHint(email),
    starts_at: NOW_STAMP,
    ends_at: body.ends_at,
    status: "pending_acceptance",
    digest: body.digest ?? false,
    needs_review: false,
    guardian_approved_at: null,
    revoked_at: null,
    revoked_by: null,
    ended_reason: null,
    accepted_at: null,
    declined_at: null,
    created_at: NOW_STAMP,
    updated_at: NOW_STAMP,
  };
  grantEmails.set(grant.id, email);
  grants = [grant, ...grants];
  return settle(grant);
});

/**
 * Test helper: the person accepts the athlete's invitation `id` (the name appears; a minor's
 * coach, S&C or physio grant then waits for a guardian). Returns the grant.
 */
export function acceptFixtureGrant(id: string): GrantOut {
  const current = grants.find((grant) => grant.id === id);
  if (!current || current.status !== "pending_acceptance") throw new Error("fixture: no invitation to accept");
  const name = ELIGIBLE_GRANTEES[grantEmails.get(id) ?? ""] ?? "Jo";
  const waitsForGuardian = athlete.is_minor === true && current.role !== "guardian";
  const updated: GrantOut = { ...current, grantee_display_name: name, accepted_at: NOW_STAMP, status: waitsForGuardian ? "pending_guardian" : "active", updated_at: NOW_STAMP };
  grants = grants.map((grant) => (grant.id === id ? updated : grant));
  return updated;
}

/** Test helper: the person declines the athlete's invitation `id` (terminal, still no name). */
export function declineFixtureGrant(id: string): GrantOut {
  const current = grants.find((grant) => grant.id === id);
  if (!current || current.status !== "pending_acceptance") throw new Error("fixture: no invitation to decline");
  const updated: GrantOut = { ...current, status: "declined", declined_at: NOW_STAMP, updated_at: NOW_STAMP };
  grants = grants.map((grant) => (grant.id === id ? updated : grant));
  return updated;
}

/** `PATCH /sharing/grants/{id}`: a minor's widening sends a coach grant back to pending; any PATCH clears needs_review. */
export const patchGrant = vi.fn((id: string, body: GrantPatch): Promise<GrantOut> => {
  const current = grants.find((grant) => grant.id === id);
  if (!current) return Promise.reject(sharedNotFound());
  if (current.status === "revoked" || current.status === "expired" || current.status === "declined") {
    return Promise.reject(conflict("invalid_grant_state", "This sharing can't be changed in its current state."));
  }
  const categories = body.categories ?? current.categories;
  const endsAt = body.ends_at ?? current.ends_at;
  const widens = categories.some((c) => !current.categories.includes(c)) || endsAt > current.ends_at || (body.digest === true && !current.digest);
  // L6 decision a: widening needs a confirmed email; narrowing, purpose and `{}` never do.
  if (widens && !emailVerified) return Promise.reject(emailNotVerified());
  const updated: GrantOut = {
    ...current,
    categories: [...categories],
    ends_at: endsAt,
    purpose: body.purpose ?? current.purpose,
    digest: body.digest ?? current.digest,
    needs_review: false,
    status: athlete.is_minor && current.role !== "guardian" && widens && current.status !== "pending_acceptance" ? "pending_guardian" : current.status,
    updated_at: new Date().toISOString(),
  };
  grants = grants.map((grant) => (grant.id === id ? updated : grant));
  return settle(updated);
});

/** `POST /sharing/grants/{id}/revoke`: idempotent (an unknown-role row, listed as revoked, is still revocable). */
export const revokeGrant = vi.fn((id: string): Promise<GrantOut> => {
  const current = grants.find((grant) => grant.id === id);
  if (!current) return Promise.reject(sharedNotFound());
  const updated: GrantOut =
    current.revoked_at !== null || current.status === "declined"
      ? current
      : { ...current, status: "revoked", revoked_at: NOW_STAMP, revoked_by: "athlete", updated_at: new Date().toISOString() };
  grants = grants.map((grant) => (grant.id === id ? updated : grant));
  return settle(updated);
});

/** `GET /sharing/summary`: people with at least one active grant. */
export const getSharingSummary = vi.fn((): Promise<SharingSummary> =>
  settle({
    shared_with_count: new Set(grants.filter((grant) => grant.status === "active").map((grant) => grant.grantee_display_name)).size,
    pending_guardian_count: grants.filter((grant) => grant.status === "pending_guardian").length,
    needs_review_count: grants.filter((grant) => grant.needs_review && (grant.status === "active" || grant.status === "pending_guardian")).length,
    pending_acceptance_count: grants.filter((grant) => grant.status === "pending_acceptance").length,
  }),
);

// --- Invitations (grantee side, launch final L3) -----------------------------------------------

/** Test helper: accepting makes the invitation wait for a guardian (the athlete is a minor), so nobody appears yet. */
export function setFixtureAcceptNeedsGuardian(needs: boolean): void {
  acceptNeedsGuardian = needs;
}

/** Test helper: replaces the caller's invitations. */
export function setFixtureInvitations(items: InvitationOut[]): void {
  invitations = items;
}

/** `GET /sharing/invitations` (confirmed email only). */
export const listInvitations = vi.fn((): Promise<InvitationListResponse> => {
  if (!emailVerified) return Promise.reject(emailNotVerified());
  return settle({ items: [...invitations] });
});

/** Test helper: the athlete edits an invitation after the grantee read the list (accept "as seen" then 409s). */
export function changeFixtureInvitation(id: string, change: Partial<Pick<InvitationOut, "categories" | "digest" | "ends_at">>): void {
  invitations = invitations.map((item) => (item.id === id ? { ...item, ...change } : item));
}

function answerInvitation(id: string, decision: InvitationDecision["decision"], seen?: InvitationAcceptRequest): Promise<InvitationDecision> {
  if (!emailVerified) return Promise.reject(emailNotVerified());
  const current = invitations.find((item) => item.id === id);
  if (!current) return Promise.reject(sharedNotFound());
  if (seen) {
    const sameCategories = seen.categories.length === current.categories.length && seen.categories.every((c) => current.categories.includes(c));
    if (seen.role !== current.role || !sameCategories || seen.digest !== current.digest || seen.ends_at !== current.ends_at) {
      return Promise.reject(conflict("invitation_changed", "This invitation has changed since you opened it. Please review it again."));
    }
  }
  invitations = invitations.filter((item) => item.id !== id);
  if (decision === "accepted" && !acceptNeedsGuardian && current.id === SHARING_IDS.anaInvitation) {
    sharedAthletes = [anaSharedAthlete(), ...sharedAthletes];
  }
  return settle({ id, decision });
}

/** `POST /sharing/invitations/{id}/accept`: as seen (role, categories as a set, digest, end date). */
export const acceptInvitation = vi.fn((id: string, body: InvitationAcceptRequest): Promise<InvitationDecision> => answerInvitation(id, "accepted", body));

/** `POST /sharing/invitations/{id}/decline` */
export const declineInvitation = vi.fn((id: string): Promise<InvitationDecision> => answerInvitation(id, "declined"));

/** `GET /sharing/access-log` */
export const getAccessLog = vi.fn((limit: number = 50, offset: number = 0): Promise<AccessLogResponse> =>
  settle({ items: accessLog.slice(offset, offset + limit), total: accessLog.length, limit, offset }),
);

/** Test helper: replaces the access log (e.g. 60 rows for paging). */
export function setFixtureAccessLog(items: AccessLogItem[]): void {
  accessLog = items;
}

/** `POST /sharing/guardian-invites` (minor only). */
export const createGuardianInvite = vi.fn((): Promise<GuardianInviteCreated> => {
  if (!emailVerified) return Promise.reject(emailNotVerified());
  if (!athlete.is_minor) return Promise.reject(invalid("guardian_not_applicable", "Guardian links are for athletes under 18."));
  return settle({ code: FIXTURE_INVITE_CODE, expires_at: "2026-10-17T12:00:00Z" });
});

/** `GET /sharing/guardian-links` (minor). */
export const listGuardianLinks = vi.fn((): Promise<GuardianLinkListResponse> => settle({ items: [...guardianLinks] }));

/** `POST /sharing/guardian-links/{id}/accept`: pending_acceptance -> cooling_off for 48 hours. */
export const acceptGuardianLink = vi.fn((id: string): Promise<GuardianLinkOut> => {
  if (!emailVerified) return Promise.reject(emailNotVerified());
  const current = guardianLinks.find((link) => link.id === id);
  if (!current) return Promise.reject(sharedNotFound());
  if (current.status !== "pending_acceptance") return Promise.reject(conflict("invalid_link_state", "This link can't be changed in its current state."));
  const updated: GuardianLinkOut = { ...current, status: "cooling_off", accepted_at: NOW_STAMP, active_from: "2026-10-12T12:00:00Z" };
  guardianLinks = guardianLinks.map((link) => (link.id === id ? updated : link));
  return settle(updated);
});

/** `POST /sharing/guardian-links/{id}/cancel` */
export const cancelGuardianLink = vi.fn((id: string): Promise<GuardianLinkOut> => {
  const current = guardianLinks.find((link) => link.id === id);
  if (!current) return Promise.reject(sharedNotFound());
  if (current.status === "cancelled" || current.status === "ended") return Promise.reject(conflict("invalid_link_state", "This link can't be changed in its current state."));
  const updated: GuardianLinkOut = { ...current, status: "cancelled", ended_at: NOW_STAMP, ended_reason: "cancelled_by_minor" };
  guardianLinks = guardianLinks.map((link) => (link.id === id ? updated : link));
  // docs/API.md "Guardian links": the minor's guardian grants to that guardian are revoked and every
  // non-revoked grant that guardian approved returns to `pending_guardian` (approval cleared).
  // The fixture has one guardian per minor, so "that guardian approved" is "has an approval".
  grants = grants.map((grant) => {
    if (grant.status === "revoked" || grant.status === "expired") return grant;
    if (grant.role === "guardian" && grant.grantee_display_name === current.guardian_display_name) {
      return { ...grant, status: "revoked", revoked_at: NOW_STAMP, revoked_by: "athlete", updated_at: NOW_STAMP };
    }
    if (grant.guardian_approved_at !== null) return { ...grant, status: "pending_guardian", guardian_approved_at: null, updated_at: NOW_STAMP };
    return grant;
  });
  return settle(updated);
});

function normalizeCode(code: string): string {
  return code.replace(/[\s-]/g, "").toUpperCase();
}

/** `POST /guardian/redeem`: adults only; `FIXTURE_GUARDIAN_CODE` works once, anything else is a 404. */
export const redeemGuardianCode = vi.fn((code: string): Promise<GuardianMinorOut> => {
  if (!emailVerified) return Promise.reject(emailNotVerified());
  if (athlete.is_minor) return Promise.reject(invalid("guardian_must_be_adult", "Only an adult (18 or older) with their own account can be a guardian."));
  if (normalizeCode(code) !== normalizeCode(FIXTURE_GUARDIAN_CODE)) return Promise.reject(sharedNotFound());
  if (guardianMinors.some((minor) => minor.link_id === REDEEMED_MINOR.link_id)) return Promise.reject(conflict("guardian_link_exists", "You are already linked to this athlete."));
  guardianMinors = [...guardianMinors, { ...REDEEMED_MINOR }];
  return settle({ ...REDEEMED_MINOR });
});

/** `GET /guardian/minors`: live links; grants only while active. */
export const listGuardianMinors = vi.fn((): Promise<GuardianMinorsResponse> =>
  settle({ items: guardianMinors.map((minor) => ({ ...minor, grants: minor.status === "active" ? minor.grants : [] })) }),
);

function updateGuardianGrant(id: string, change: (grant: GuardianGrantView) => GuardianGrantView | Error): Promise<GuardianGrantView> {
  for (const minor of guardianMinors) {
    const grant = minor.grants.find((item) => item.id === id);
    if (!grant || minor.status !== "active") continue;
    const updated = change(grant);
    if (updated instanceof Error) return Promise.reject(updated);
    guardianMinors = guardianMinors.map((item) =>
      item.link_id === minor.link_id ? { ...item, grants: item.grants.map((g) => (g.id === id ? updated : g)).filter((g) => g.status !== "revoked") } : item,
    );
    return settle(updated);
  }
  return Promise.reject(sharedNotFound());
}

/** Categories compared as sets (the API ignores order and duplicates). */
function sameCategories(a: readonly string[], b: readonly string[]): boolean {
  const left = new Set(a);
  const right = new Set(b);
  return left.size === right.size && [...left].every((category) => right.has(category));
}

/**
 * `POST /guardian/grants/{id}/approve` (content-bound): only a pending grant, never one to the
 * caller (`is_you`), and only when the body still matches its categories, digest and end date.
 * Every 409 leaves the grant as it was.
 */
export const approveGuardianGrant = vi.fn((id: string, body: GuardianApproveRequest): Promise<GuardianGrantView> =>
  !emailVerified ? Promise.reject(emailNotVerified()) : updateGuardianGrant(id, (grant) => {
    if (grant.status !== "pending_guardian") return conflict("invalid_grant_state", "This sharing can't be changed in its current state.");
    if (grant.is_you) return conflict("invalid_grant_state", "You can't approve sharing with yourself. Another guardian needs to approve it.");
    const matches =
      sameCategories(grant.categories, body.categories) && grant.digest === body.digest && Date.parse(grant.ends_at) === Date.parse(body.ends_at);
    if (!matches) return conflict("invalid_grant_state", "This sharing has changed since you opened it. Please review it again.");
    return { ...grant, status: "active" };
  }),
);

/** Test helper: the minor edits a linked grant after the guardian fetched the list (stays pending). */
export function changeFixtureGuardianGrant(id: string, change: Partial<Pick<GuardianGrantView, "categories" | "digest" | "ends_at">>): void {
  guardianMinors = guardianMinors.map((minor) => ({
    ...minor,
    grants: minor.grants.map((grant) => (grant.id === id ? { ...grant, ...change, status: "pending_guardian" } : grant)),
  }));
}

/** Test helper: Nora also asks to share with the caller as her coach (`is_you`); returns its id. */
export function addFixtureIsYouGrant(): string {
  const id = "5c1f0000-0000-4000-8000-000000000023";
  guardianMinors = guardianMinors.map((minor) =>
    minor.link_id === SHARING_IDS.noraLink
      ? {
          ...minor,
          grants: [
            ...minor.grants,
            {
              id,
              role: "coach",
              categories: ["training"],
              grantee_display_name: "Alex",
              status: "pending_guardian",
              digest: false,
              ends_at: "2027-01-09T23:59:00Z",
              is_you: true,
            },
          ],
        }
      : minor,
  );
  return id;
}

/** `POST /guardian/grants/{id}/revoke`: revokes or declines; the grant leaves the guardian's list. */
export const revokeGuardianGrant = vi.fn((id: string): Promise<GuardianGrantView> => updateGuardianGrant(id, (grant) => ({ ...grant, status: "revoked" })));

/** `POST /guardian/links/{id}/cancel`: the link leaves the list. */
export const cancelGuardianSideLink = vi.fn((id: string): Promise<GuardianMinorOut> => {
  const current = guardianMinors.find((minor) => minor.link_id === id);
  if (!current) return Promise.reject(sharedNotFound());
  guardianMinors = guardianMinors.filter((minor) => minor.link_id !== id);
  return settle({ ...current, status: "cancelled", grants: [] });
});

/** `GET /shared/athletes` */
export const listSharedAthletes = vi.fn((): Promise<SharedAthletesResponse> => settle({ items: [...sharedAthletes] }));

/** Test helper: stops one athlete's sharing (the next shared read is a 404). */
export function revokeFixtureSharedAthlete(athleteId: string): void {
  sharedAthletes = sharedAthletes.filter((item) => item.athlete_id !== athleteId);
}

function sharedGate(athleteId: string, category: DataCategory): Promise<void> {
  const athleteRow = sharedAthletes.find((item) => item.athlete_id === athleteId);
  return athleteRow && athleteRow.categories.includes(category) ? Promise.resolve() : Promise.reject(sharedNotFound());
}

/**
 * The fixture session as a grantee gets it (docs/API.md "Shared reads"): no notes, original text,
 * parse run or corrections; `name_raw` is the knowledge-base name or "Unrecognised activity",
 * `assumptions` are `[]`; plus one activity whose unknown id came back null and whose
 * non-allowlisted unit came back as `"count"`.
 */
function sharedSession(): SharedSessionOut {
  const { id, session_date, sport, duration_min, session_rpe, surface, overall_confidence, source, created_at, updated_at } = SESSION_DETAIL_FIXTURE;
  const activities: SharedSessionOut["activities"] = [
    ...SESSION_DETAIL_FIXTURE.activities.map((activity) => ({
      ...activity,
      name_raw: activity.canonical_id ? humanizeId(activity.canonical_id) : "Unrecognised activity",
      assumptions: [],
    })),
    {
      ...SESSION_DETAIL_FIXTURE.activities[0]!,
      id: "a0000000-0000-4000-8000-000000000004",
      position: 3,
      name_raw: "Unrecognised activity",
      canonical_id: null,
      kind: "sport_drill",
      duration_min: null,
      intensity: null,
      count: 40,
      count_unit: "count",
      confidence: 0.5,
      assumptions: [],
    },
  ];
  const activity_count = activities.length;
  return {
    id,
    session_date,
    sport,
    duration_min,
    session_rpe,
    surface,
    activity_count,
    overall_confidence,
    source,
    temperature_band: null,
    humidity_band: null,
    indoor: null,
    activities,
    created_at,
    updated_at,
  };
}

function humanizeId(id: string): string {
  const words = id.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export const getSharedSessions = vi.fn(
  async (athleteId: string, limit: number = 20, offset: number = 0): Promise<SharedSessionListResponse> => {
    await sharedGate(athleteId, "training");
    return settle({ items: [sharedSession()], total: 1, limit, offset });
  },
);

export const getSharedWeeklyLoad = vi.fn(async (athleteId: string, start: string): Promise<WeeklySummary> => {
  await sharedGate(athleteId, "load");
  const week = withPreviousWeek(withRegionDeltas(redateWeek(WEEKLY_LOAD_FIXTURE, start), start), start);
  // Which activities a session held is `training` data, not `load`: empty in the shared view.
  // Session types, hard and rest days, the strength dose and the sites are own-view only.
  return settle({
    ...week,
    sessions: week.sessions.map((item) => ({ ...item, canonical_ids: [] })),
    by_session_type: [],
    hard_days: null,
    rest_days: null,
    strength: null,
    sites: [],
  });
});

export const getSharedWellness = vi.fn(async (athleteId: string, start: string, end: string): Promise<WellnessRangeResponse> => {
  await sharedGate(athleteId, "wellness");
  const items = [...wellness.values()].filter((entry) => entry.date >= start && entry.date <= end).map((entry) => ({ ...entry, note: null }));
  return settle({ items, baselines: baselinesAsOf(wellnessEntries(), end), sleep: sleepSummaryAsOf(wellnessEntries(), end), start, end });
});

export const getSharedSoreness = vi.fn(async (athleteId: string, start: string, end: string): Promise<SorenessRangeResponse> => {
  await sharedGate(athleteId, "soreness");
  const items = soreness.filter((entry) => entry.date >= start && entry.date <= end).map((entry) => ({ ...entry, note: null }));
  return settle({ items, start, end, guidance_by_area: guidanceByArea(soreness, start, end), guidance_by_region: guidanceByRegion(soreness, start, end) });
});

export const getSharedMatches = vi.fn(
  async (athleteId: string, limit: number = 20, offset: number = 0): Promise<SharedMatchListResponse> => {
    await sharedGate(athleteId, "matches");
    const items = SEPTEMBER_MATCHES.map((item) => ({ ...item, opponent_level: null }));
    return settle({ items, total: items.length, limit, offset });
  },
);

// --- Reset -----------------------------------------------------------------------------------

/** Forgets picker choices, reseeds the Phase 3 stores and clears call history (tests call this between cases). */
// --- Planning (Phase 5) ----------------------------------------------------------------------

let plannedSessions: PlannedSessionOut[] = [];
let groupPlans: GroupPlanOut[] = [];

function planningNotFound(): ApiError {
  return new ApiError({ status: 404, code: "not_found", message: "Not found." });
}

/** `GET /planning/proposals`: open proposals from other accounts, by planned date. */
export const listProposals = vi.fn((): Promise<PlannedSessionListResponse> =>
  settle({ items: plannedSessions.filter((plan) => !plan.is_own && plan.status === "proposed").sort((a, b) => a.planned_date.localeCompare(b.planned_date)) }),
);

/** `GET /planning/plans`: everything dated in range, by planned date. */
export const listPlans = vi.fn((start: string, end: string): Promise<PlannedSessionListResponse> =>
  settle({
    items: plannedSessions
      .filter((plan) => plan.planned_date >= start && plan.planned_date <= end)
      .sort((a, b) => a.planned_date.localeCompare(b.planned_date)),
  }),
);

export const createOwnPlan = vi.fn((body: PlanCreate): Promise<PlannedSessionOut> => {
  if (body.title.trim().length === 0 || [...body.title.trim()].length > 60) return Promise.reject(validationFailure("title", "string_too_long", "String should have at most 60 characters"));
  if (/risk/i.test(body.title)) return Promise.reject(invalid("invalid_plan", "That title can't be used."));
  nextId += 1;
  const plan: PlannedSessionOut = {
    id: `91a00000-0000-4000-8000-${String(nextId).padStart(12, "0")}`,
    title: body.title.trim(),
    planned_date: body.planned_date,
    plan: { ...body.plan, notes: null, clarification: null, session_date: body.planned_date, activities: body.plan.activities.map((a) => ({ ...a, assumptions: [] })) },
    status: "proposed",
    is_own: true,
    proposed_by_display_name: null,
    accepted_session_id: null,
    decided_at: null,
    created_at: NOW_STAMP,
    updated_at: NOW_STAMP,
  };
  plannedSessions = [...plannedSessions, plan];
  return settle(plan);
});

function answer(id: string, status: "accepted" | "declined", sessionId: string | null = null): PlannedSessionOut | ApiError {
  const current = plannedSessions.find((plan) => plan.id === id);
  if (!current) return planningNotFound();
  if (current.status !== "proposed") return conflict("invalid_plan_state", "This planned session has already been answered or withdrawn.");
  const updated: PlannedSessionOut = { ...current, status, accepted_session_id: sessionId, decided_at: NOW_STAMP, updated_at: NOW_STAMP };
  plannedSessions = plannedSessions.map((plan) => (plan.id === id ? updated : plan));
  return updated;
}

/** `POST /planning/proposals/{id}/accept`: a session in the athlete's own log. */
export const acceptProposal = vi.fn((id: string, body: PlanAcceptRequest = {}): Promise<PlanAcceptResponse> => {
  nextId += 1;
  const sessionId = `5e550000-0000-4000-8000-${String(nextId).padStart(12, "0")}`;
  const result = answer(id, "accepted", sessionId);
  if (result instanceof ApiError) return Promise.reject(result);
  const session = body.adjustments ?? result.plan;
  return settle({ plan: result, session: { id: sessionId, session_date: body.session_date ?? session.session_date, wearable_linked: false } as SessionDetail });
});

export const declineProposal = vi.fn((id: string): Promise<PlannedSessionOut> => {
  const result = answer(id, "declined");
  return result instanceof ApiError ? Promise.reject(result) : settle(result);
});

/** The comparison exists for accepted plans only (and for the coach's accepted copy to Mia). */
export const getPlanComparison = vi.fn((id: string): Promise<PlannedVsActual> => {
  const plan = plannedSessions.find((item) => item.id === id);
  if ((plan && plan.status === "accepted") || id === PLANNING_IDS.miaCopy) return settle(COMPARISON_FIXTURE);
  return Promise.reject(planningNotFound());
});

export const listGroupPlans = vi.fn((): Promise<GroupPlanListResponse> => settle({ items: [...groupPlans] }));

/** `POST /planning/groups`: every athlete must share training with the caller as coach or S&C (else the one 404). */
export const createGroupPlan = vi.fn((body: GroupPlanCreate): Promise<GroupPlanOut> => {
  if (!emailVerified) return Promise.reject(emailNotVerified());
  // A title outside the fixed list is a plain validation error that never echoes the value.
  if (!(PROPOSAL_TITLES as readonly string[]).includes(body.title)) return Promise.reject(validationFailure("title", "literal_error", "Input should be one of the listed titles"));
  const recipients = body.athlete_ids.map((athleteId) => sharedAthletes.find((athlete) => athlete.athlete_id === athleteId));
  if (recipients.some((athlete) => !athlete || !["coach", "s_and_c"].includes(athlete.role) || !athlete.categories.includes("training"))) {
    return Promise.reject(planningNotFound());
  }
  nextId += 1;
  const group: GroupPlanOut = {
    id: `6a000000-0000-4000-8000-${String(nextId).padStart(12, "0")}`,
    title: body.title,
    planned_date: body.planned_date,
    plan: { ...body.plan, notes: null, clarification: null, session_date: body.planned_date },
    withdrawn_at: null,
    recipients: recipients.map((athlete, index) => ({
      planned_session_id: `91a00000-0000-4000-8000-${String(nextId * 100 + index).padStart(12, "0")}`,
      athlete_id: athlete?.athlete_id ?? "",
      display_name: athlete?.display_name ?? null,
      status: "proposed",
      decided_at: null,
    })),
    created_at: NOW_STAMP,
    updated_at: NOW_STAMP,
  };
  groupPlans = [group, ...groupPlans];
  return settle(group);
});

export const withdrawGroupPlan = vi.fn((id: string): Promise<GroupPlanOut> => {
  const current = groupPlans.find((group) => group.id === id);
  if (!current) return Promise.reject(planningNotFound());
  const updated: GroupPlanOut = {
    ...current,
    withdrawn_at: current.withdrawn_at ?? NOW_STAMP,
    updated_at: NOW_STAMP,
    recipients: current.recipients.map((r) => (r.status === "proposed" ? { ...r, status: "withdrawn", decided_at: NOW_STAMP } : r)),
  };
  groupPlans = groupPlans.map((group) => (group.id === id ? updated : group));
  return settle(updated);
});

/**
 * Athletes whose grant to the caller has the overview option on (`digest: true`). The digest
 * includes an athlete only with Load AND this option, adult or minor: Mia (Load, opted in) is
 * listed; Leo (Load only, option off) is not.
 */
const DIGEST_OPT_INS: ReadonlySet<string> = new Set([SHARING_IDS.mia]);

export const getCoachDigest = vi.fn((start: string): Promise<CoachDigestResponse> => {
  const end = addDays(start, 6);
  if (start === FIXTURE_EMPTY_WEEK_START) return settle({ start, end, threshold_pct: 30, items: [] });
  const included = new Set(sharedAthletes.filter((a) => a.categories.includes("load") && DIGEST_OPT_INS.has(a.athlete_id)).map((a) => a.athlete_id));
  const digest = digestFixture(start, end);
  return settle({ ...digest, items: digest.items.filter((item) => included.has(item.athlete_id)) });
});

/** Only Nora (active link) has proposals to show; anyone else is the one 404. */
export const listGuardianProposals = vi.fn((minorId: string): Promise<GuardianProposalListResponse> => {
  if (minorId !== SHARING_IDS.nora) return Promise.reject(planningNotFound());
  return settle({ items: seededGuardianProposals() });
});

export * from "./phase6Endpoints";
export * from "./connectionsEndpoints";
export * from "./teamsEndpoints";
export * from "./illnessEndpoints";
export * from "./healthRecordsEndpoints";

export function resetFixtureState(): void {
  resetPhase6FixtureState();
  resetConnectionsFixtureState();
  resetTeamsFixtureState();
  resetIllnessFixtureState();
  resetHealthRecordsFixtureState();
  sessionSummaries = [];
  plannedSessions = [...seededProposals(), ...seededOwnPlans()];
  groupPlans = seededGroups();
  mappedActivities.clear();
  vocabulary = [...VOCABULARY_FIXTURE.items];
  wellness = new Map(seededWellness().map((entry) => [entry.date, entry]));
  soreness = seededSoreness();
  regenerations.clear();
  nextId = 0;
  athlete = { ...ATHLETE_FIXTURE };
  emailVerified = true;
  primaryUse = "athlete";
  matches = [];
  tournaments = [OCTOBER_OPEN, SEPTEMBER_OPEN];
  equipment = seededEquipment();
  grants = seededGrants();
  sharedAthletes = seededSharedAthletes();
  invitations = seededInvitations();
  grantRateLimited = false;
  acceptNeedsGuardian = false;
  grantEmails.clear();
  accessLog = seededAccessLog();
  guardianMinors = seededGuardianMinors();
  guardianLinks = seededGuardianLinks();
  exportCount = 0;
  accountDeleted = false;
  for (const fn of [
    exportAccount,
    deleteAccount,
    logout,
    getWeeklyLoad,
    markRestDay,
    unmarkRestDay,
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
    getSorenessAreas,
    getSafetyInfo,
    getSoreness,
    deleteSoreness,
    getWeeklyReport,
    regenerateWeeklyReport,
    me,
    updateProfile,
    resendVerification,
    changeEmail,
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
    listGrants,
    createGrant,
    patchGrant,
    revokeGrant,
    getSharingSummary,
    listInvitations,
    acceptInvitation,
    declineInvitation,
    getAccessLog,
    createGuardianInvite,
    listGuardianLinks,
    acceptGuardianLink,
    cancelGuardianLink,
    redeemGuardianCode,
    listGuardianMinors,
    approveGuardianGrant,
    revokeGuardianGrant,
    cancelGuardianSideLink,
    listSharedAthletes,
    getSharedSessions,
    getSharedWeeklyLoad,
    getSharedWellness,
    getSharedSoreness,
    getSharedMatches,
    listProposals,
    listPlans,
    createOwnPlan,
    acceptProposal,
    declineProposal,
    getPlanComparison,
    listGroupPlans,
    createGroupPlan,
    withdrawGroupPlan,
    getCoachDigest,
    listGuardianProposals,
  ]) {
    fn.mockClear();
  }
}

resetFixtureState();
