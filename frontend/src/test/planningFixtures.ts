/**
 * Phase 5 planning fixtures typed against the generated schema (docs/API.md "Planning
 * (Phase 5)", "Coach digest", guardian proposals), served by `fixtureEndpoints.ts`. "Today" is
 * 2026-10-10 as in the other fixtures.
 *
 * Athlete side: Coach Kim proposed "Serve practice" for 2026-10-12 (open); the athlete planned
 * "Easy hit" for 2026-10-14 (own, open); Coach Kim's "Footwork and movement" of 2026-10-08 was
 * accepted into session `PLANNING_IDS.acceptedSession`, whose comparison is `COMPARISON_FIXTURE`.
 * Coach side: one group ("Technique session") to Mia (accepted) and an athlete who no longer
 * shares training (null name and status). The weekly overview lists Mia with two observations.
 * Guardian side: Coach Kim proposed one session to Nora.
 */
import type {
  CoachDigestResponse,
  GroupPlanOut,
  GuardianProposalOut,
  ParsedSession,
  PlannedSessionOut,
  PlannedVsActual,
} from "@/lib/api/types";
import { SHARING_IDS } from "./sharingFixtures";

export const PLANNING_IDS = {
  kimProposal: "91a00000-0000-4000-8000-000000000001",
  ownPlan: "91a00000-0000-4000-8000-000000000002",
  acceptedPlan: "91a00000-0000-4000-8000-000000000003",
  acceptedSession: "5e550000-0000-4000-8000-0000000000aa",
  group: "6a000000-0000-4000-8000-000000000001",
  miaCopy: "91a00000-0000-4000-8000-000000000011",
  goneCopy: "91a00000-0000-4000-8000-000000000012",
  goneAthlete: "a1a10000-0000-4000-8000-0000000000ff",
  noraProposal: "91a00000-0000-4000-8000-000000000021",
} as const;

const STAMP = "2026-10-05T09:00:00Z";

export function planFixture(date: string, overrides: Partial<ParsedSession> = {}): ParsedSession {
  return {
    sport: "tennis",
    session_date: date,
    duration_min: 60,
    session_rpe: 6,
    surface: "hard",
    activities: [
      {
        name_raw: "Groundstroke rally",
        canonical_id: "tennis_groundstroke_rally",
        kind: "sport_drill",
        duration_min: 40,
        intensity: "moderate",
        confidence: 0.9,
        source: "reported",
        assumptions: [],
      },
      {
        name_raw: "Activity",
        canonical_id: null,
        kind: "sport_drill",
        duration_min: 20,
        confidence: 0.6,
        source: "reported",
        assumptions: [],
      },
    ],
    clarification: null,
    overall_confidence: 0.85,
    notes: null,
    ...overrides,
  };
}

export function seededProposals(): PlannedSessionOut[] {
  return [
    {
      id: PLANNING_IDS.kimProposal,
      title: "Serve practice",
      planned_date: "2026-10-12",
      plan: planFixture("2026-10-12"),
      status: "proposed",
      is_own: false,
      proposed_by_display_name: "Coach Kim",
      accepted_session_id: null,
      decided_at: null,
      created_at: STAMP,
      updated_at: STAMP,
    },
  ];
}

export function seededOwnPlans(): PlannedSessionOut[] {
  return [
    {
      id: PLANNING_IDS.acceptedPlan,
      title: "Footwork and movement",
      planned_date: "2026-10-08",
      plan: planFixture("2026-10-08", { duration_min: 45 }),
      status: "accepted",
      is_own: false,
      proposed_by_display_name: "Coach Kim",
      accepted_session_id: PLANNING_IDS.acceptedSession,
      decided_at: "2026-10-08T18:00:00Z",
      created_at: STAMP,
      updated_at: "2026-10-08T18:00:00Z",
    },
    {
      id: PLANNING_IDS.ownPlan,
      title: "Easy hit",
      planned_date: "2026-10-14",
      plan: planFixture("2026-10-14", { session_rpe: 4 }),
      status: "proposed",
      is_own: true,
      proposed_by_display_name: null,
      accepted_session_id: null,
      decided_at: null,
      created_at: STAMP,
      updated_at: STAMP,
    },
  ];
}

export const COMPARISON_FIXTURE: PlannedVsActual = {
  planned_session_rpe_load: 270,
  actual_session_rpe_load: 324,
  session_rpe_load_difference: 54,
  session_rpe_load_change_pct: 20,
  planned_session_rpe_confidence: 0.85,
  actual_session_rpe_confidence: 0.9,
  planned_confidence: 0.8,
  actual_confidence: 0.82,
  planned_source: "reported",
  actual_source: "reported",
  regions: [
    { region_id: "shoulder", name: "Shoulder", planned: 120, actual: 140, difference: 20, change_pct: 16.7, planned_confidence: 0.8, actual_confidence: 0.85 },
    { region_id: "knee", name: "Knee", planned: 90, actual: 0, difference: -90, change_pct: -100, planned_confidence: 0.75, actual_confidence: null },
    { region_id: "elbow", name: "Elbow", planned: 0, actual: 40, difference: 40, change_pct: null, planned_confidence: null, actual_confidence: 0.7 },
    { region_id: "hip", name: "Hip", planned: 30, actual: 31, difference: 1, change_pct: 3.3, planned_confidence: 0.7, actual_confidence: 0.7 },
  ],
  planned_regional: {
    kb_version: "0.3.0",
    exposures: [],
    region_totals: { shoulder: 120, knee: 90, hip: 30 },
    unmapped: [],
    serve_count: 0,
    unit: "AU",
    label: "Estimated",
  },
  actual_stale: false,
  kb_version: "0.3.0",
  engine_version: "0.3.2",
  unit: "AU",
  label: "Estimated",
};

export function seededGroups(): GroupPlanOut[] {
  return [
    {
      id: PLANNING_IDS.group,
      title: "Technique session",
      planned_date: "2026-10-06",
      plan: planFixture("2026-10-06"),
      withdrawn_at: null,
      recipients: [
        { planned_session_id: PLANNING_IDS.miaCopy, athlete_id: SHARING_IDS.mia, display_name: "Mia", status: "accepted", decided_at: "2026-10-06T19:00:00Z" },
        { planned_session_id: PLANNING_IDS.goneCopy, athlete_id: PLANNING_IDS.goneAthlete, display_name: null, status: null, decided_at: null },
      ],
      created_at: STAMP,
      updated_at: STAMP,
    },
  ];
}

export function digestFixture(start: string, end: string): CoachDigestResponse {
  return {
    start,
    end,
    threshold_pct: 30,
    items: [
      {
        athlete_id: SHARING_IDS.mia,
        display_name: "Mia",
        entry: {
          athlete_ref: SHARING_IDS.mia,
          start,
          end,
          observations: [
            { code: "total_above_4_week_average", pct: 41.2, text: "Estimated weekly total about 41% above their average of the last 4 weeks" },
            { code: "few_days_logged", count: 2, text: "2 of 7 days logged this week" },
          ],
          threshold_pct: 30,
          confidence: 0.8,
          source: "reported",
          kb_version: "0.3.0",
          engine_version: "0.3.2",
          unit: "AU",
          label: "Estimated",
        },
      },
    ],
  };
}

export function seededGuardianProposals(): GuardianProposalOut[] {
  return [
    {
      id: PLANNING_IDS.noraProposal,
      proposed_by_display_name: "Coach Kim",
      title: "Match preparation",
      planned_date: "2026-10-13",
      plan: planFixture("2026-10-13"),
      status: "proposed",
      created_at: STAMP,
    },
  ];
}
