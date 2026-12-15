/**
 * Phase 4 fixtures typed against the generated schema (docs/API.md "Matches", "Tournaments and
 * brief", "Equipment"), served by `fixtureEndpoints.ts`. "Today" is `FIXTURE_TODAY`
 * (2026-10-10, as in the Phase 3 fixtures).
 *
 * - October Open (12-18 Oct, clay) starts in 2 days: its brief counts up to today.
 * - September Open (1-7 Sep, hard) is over: 4 matches, 2 won, 1 lost, 1 walkover.
 * - Equipment: a racket restrung 12 hours of tennis ago, clay shoes started 25 hours of tennis
 *   ago, a spare string set without a date yet, and a retired racket.
 */
import type {
  AthleteOut,
  AuthResponse,
  EquipmentDetail,
  EquipmentEventOut,
  MatchOut,
  TournamentBrief,
  TournamentDetail,
  TournamentOut,
} from "@/lib/api/types";
import { ALL_CAPABILITIES } from "@/lib/sport/capabilities";

export const TENNIS_FIXTURE_TODAY = "2026-10-10";

export const TOURNAMENT_IDS = {
  october: "7a1b2c3d-0000-4000-8000-00000000a001",
  september: "7a1b2c3d-0000-4000-8000-00000000a002",
} as const;

const STAMP = "2026-09-20T10:00:00Z";

export const OCTOBER_OPEN: TournamentOut = {
  id: TOURNAMENT_IDS.october,
  name: "October Open",
  start_date: "2026-10-12",
  end_date: "2026-10-18",
  surface: "clay",
  location: "Riverside Club",
  created_at: STAMP,
  updated_at: STAMP,
};

export const SEPTEMBER_OPEN: TournamentOut = {
  id: TOURNAMENT_IDS.september,
  name: "September Open",
  start_date: "2026-09-01",
  end_date: "2026-09-07",
  surface: "hard",
  location: null,
  created_at: "2026-08-20T10:00:00Z",
  updated_at: "2026-08-20T10:00:00Z",
};

function match(id: string, sessionId: string, date: string, position: number, rest: Partial<MatchOut>): MatchOut {
  return {
    id,
    session_id: sessionId,
    session_date: date,
    position,
    score: "6-4 6-3",
    result: "won",
    retired_by: null,
    opponent_level: null,
    surface: null,
    self_rating: null,
    tournament_id: null,
    format: null,
    games_played: null,
    doubles: null,
    created_at: STAMP,
    updated_at: STAMP,
    ...rest,
  };
}

/** Two matches on one day (a multi-match day) and two later ones, in session-date order. */
export const SEPTEMBER_MATCHES: MatchOut[] = [
  match("m-0001", "s-0901", "2026-09-01", 0, { score: "6-4 7-6(5)", result: "won", opponent_level: "4.5", self_rating: 7, tournament_id: TOURNAMENT_IDS.september }),
  match("m-0002", "s-0901", "2026-09-01", 1, { score: "6-2 6-1", result: "won", opponent_level: "club", tournament_id: TOURNAMENT_IDS.september }),
  match("m-0003", "s-0903", "2026-09-03", 0, { score: "w/o", result: "walkover", tournament_id: TOURNAMENT_IDS.september }),
  match("m-0004", "s-0905", "2026-09-05", 0, { score: "3-6 4-6", result: "lost", opponent_level: "UTR 9", self_rating: 6 }),
];

export const OCTOBER_BRIEF: TournamentBrief = {
  today: TENNIS_FIXTURE_TODAY,
  as_of: TENNIS_FIXTURE_TODAY,
  days_until_start: 2,
  last_7_days: {
    start: "2026-10-04",
    end: "2026-10-10",
    sessions: 4,
    sessions_with_load: 4,
    total_session_rpe_load: 1240,
    load_label: "Estimated session-RPE load (AU)",
    confidence: 0.62,
    source: "reported",
    matches: 2,
  },
  last_28_days: {
    start: "2026-09-13",
    end: "2026-10-10",
    sessions: 12,
    sessions_with_load: 11,
    total_session_rpe_load: 4810.5,
    load_label: "Estimated session-RPE load (AU)",
    confidence: 0.6,
    source: "reported",
    matches: 5,
  },
  surface_exposure_28d: { hard: 420, clay: 180 },
  matches_on_this_surface_28d: 1,
  previous_tournament: {
    id: TOURNAMENT_IDS.september,
    name: "September Open",
    start_date: "2026-09-01",
    end_date: "2026-09-07",
    matches: 4,
    result_summary: { won: 2, lost: 1, retired: 0, walkover: 1, unfinished: 0 },
  },
  stale_estimates: 0,
};

/** A brief with nothing logged before the tournament (first tournament, empty log). */
export const EMPTY_BRIEF: TournamentBrief = {
  today: TENNIS_FIXTURE_TODAY,
  as_of: "2026-08-31",
  days_until_start: -39,
  last_7_days: { start: "2026-08-25", end: "2026-08-31", sessions: 0, sessions_with_load: 0, total_session_rpe_load: 0, load_label: "Estimated session-RPE load (AU)", confidence: null, source: null, matches: 0 },
  last_28_days: { start: "2026-08-04", end: "2026-08-31", sessions: 0, sessions_with_load: 0, total_session_rpe_load: 0, load_label: "Estimated session-RPE load (AU)", confidence: null, source: null, matches: 0 },
  surface_exposure_28d: {},
  matches_on_this_surface_28d: 0,
  previous_tournament: null,
  stale_estimates: 0,
};

export const OCTOBER_DETAIL: TournamentDetail = { ...OCTOBER_OPEN, matches: [], sessions: [], brief: OCTOBER_BRIEF };

export const SEPTEMBER_DETAIL: TournamentDetail = {
  ...SEPTEMBER_OPEN,
  matches: SEPTEMBER_MATCHES,
  sessions: [
    { id: "s-0901", session_date: "2026-09-01", sport: "tennis", duration_min: 150, session_rpe: 7, surface: "hard", match_count: 2 },
    { id: "s-0903", session_date: "2026-09-03", sport: "tennis", duration_min: 30, session_rpe: 3, surface: "hard", match_count: 1 },
    { id: "s-0905", session_date: "2026-09-05", sport: "tennis", duration_min: 95, session_rpe: 8, surface: null, match_count: 1 },
  ],
  brief: EMPTY_BRIEF,
};

// --- Equipment -------------------------------------------------------------------------------

function event(id: string, equipmentId: string, kind: EquipmentEventOut["kind"], date: string, note: string | null = null): EquipmentEventOut {
  return { id, equipment_id: equipmentId, kind, date, note, created_at: `${date}T18:00:00Z` };
}

export const EQUIPMENT_IDS = {
  racket: "e0000000-0000-4000-8000-00000000e001",
  shoes: "e0000000-0000-4000-8000-00000000e002",
  strings: "e0000000-0000-4000-8000-00000000e003",
  oldRacket: "e0000000-0000-4000-8000-00000000e004",
} as const;

export function seededEquipment(): EquipmentDetail[] {
  const restrung = event("ev-0001", EQUIPMENT_IDS.racket, "restrung", "2026-10-01", "Same tension as before");
  const started = event("ev-0002", EQUIPMENT_IDS.shoes, "started_using", "2026-09-12");
  const retired = event("ev-0003", EQUIPMENT_IDS.oldRacket, "retired", "2026-09-30");
  return [
    {
      id: EQUIPMENT_IDS.racket,
      kind: "racket",
      name: "Blade 98",
      details: { model: "Blade 98 v9", string_type: "RPM Blast", tension: 24, tension_unit: "kg" },
      active: true,
      created_at: "2026-08-01T10:00:00Z",
      updated_at: "2026-10-01T18:00:00Z",
      last_event: restrung,
      usage_minutes_since_last_event: 720,
      events: [restrung],
    },
    {
      id: EQUIPMENT_IDS.strings,
      kind: "strings",
      name: "Spare set",
      details: { string_type: "Hyper-G" },
      active: true,
      created_at: "2026-08-02T10:00:00Z",
      updated_at: "2026-08-02T10:00:00Z",
      last_event: null,
      usage_minutes_since_last_event: null,
      events: [],
    },
    {
      id: EQUIPMENT_IDS.shoes,
      kind: "shoes",
      name: "Clay shoes",
      details: { model: "Gel clay", size: "42" },
      active: true,
      created_at: "2026-09-12T10:00:00Z",
      updated_at: "2026-09-12T10:00:00Z",
      last_event: started,
      usage_minutes_since_last_event: 1500,
      events: [started],
    },
    {
      id: EQUIPMENT_IDS.oldRacket,
      kind: "racket",
      name: "Old racket",
      details: null,
      active: false,
      created_at: "2025-03-01T10:00:00Z",
      updated_at: "2026-09-30T18:00:00Z",
      last_event: retired,
      usage_minutes_since_last_event: null,
      events: [retired],
    },
  ];
}

// --- The signed-in athlete (`GET /auth/me`) --------------------------------------------------

export const ATHLETE_FIXTURE: AthleteOut = {
  id: "a7000000-0000-4000-8000-000000000001",
  display_name: "Sam",
  date_of_birth: "2000-05-01",
  is_minor: false,
  primary_sport: "tennis",
  secondary_sports: [],
  handedness: "right",
  timezone: "Europe/London",
  units: "metric",
  capabilities: ALL_CAPABILITIES,
};

export function authResponse(
  athlete: AthleteOut,
  emailVerified = true,
  email = "sam@example.com",
  primaryUse: AuthResponse["user"]["primary_use"] = "athlete",
): AuthResponse {
  return {
    user: { id: "u7000000-0000-4000-8000-000000000001", email, created_at: "2026-08-01T10:00:00Z", email_verified: emailVerified, primary_use: primaryUse },
    athlete,
  };
}
