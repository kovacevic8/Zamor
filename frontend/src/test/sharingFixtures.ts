/**
 * Phase 5 fixtures typed against the generated schema (docs/API.md "Sharing (Phase 5)",
 * "Guardian links", "Shared reads", "Access log"), served by `fixtureEndpoints.ts`. "Today" is
 * 2026-10-10 as in the other fixtures.
 *
 * - The athlete (Sam) shares training and load with Coach Kim (active, until 9 Jan 2027) and
 *   stopped sharing soreness with Physio Lee (revoked). Summary: shared with 1 person.
 * - Two athletes share with the caller: Mia (coach role, every category) and Leo (load only).
 * - The access log has three rows, one from an account that no longer exists.
 * - Guardian side: the caller is linked to Nora (active) who has one coach grant waiting for
 *   approval and one active physio grant, and to Theo (redeemed, waiting for him to accept).
 *   `changeFixtureGuardianGrant` plays the minor editing a grant after the guardian fetched it;
 *   `addFixtureIsYouGrant` adds a pending grant whose grantee is the guardian (`is_you`).
 * - Minor side (with `setFixtureMinor(true)`): one guardian link from Alex waiting for acceptance.
 * - Redeemable code: `FIXTURE_GUARDIAN_CODE` (any case, spaces or dashes); anything else is a 404.
 */
import type {
  AccessLogItem,
  GrantOut,
  GuardianLinkOut,
  GuardianMinorOut,
  SharedAthleteOut,
} from "@/lib/api/types";

export const SHARING_IDS = {
  kimGrant: "5c1f0000-0000-4000-8000-000000000001",
  leeGrant: "5c1f0000-0000-4000-8000-000000000002",
  mia: "a1a10000-0000-4000-8000-000000000001",
  leo: "a1a10000-0000-4000-8000-000000000002",
  miaGrant: "5c1f0000-0000-4000-8000-000000000011",
  leoGrant: "5c1f0000-0000-4000-8000-000000000012",
  noraLink: "11110000-0000-4000-8000-000000000001",
  theoLink: "11110000-0000-4000-8000-000000000002",
  nora: "a1a10000-0000-4000-8000-000000000003",
  theo: "a1a10000-0000-4000-8000-000000000004",
  noraCoachGrant: "5c1f0000-0000-4000-8000-000000000021",
  noraPhysioGrant: "5c1f0000-0000-4000-8000-000000000022",
  alexLink: "11110000-0000-4000-8000-000000000011",
} as const;

/** Grantee emails the fixture API knows (any other email is `grantee_not_eligible`). */
export const ELIGIBLE_GRANTEES: Readonly<Record<string, string>> = {
  "kim@example.com": "Coach Kim",
  "lee@example.com": "Physio Lee",
  "jo@example.com": "Jo",
  "alex@example.com": "Alex",
};

export const FIXTURE_GUARDIAN_CODE = "K7QM-3TXH-PWA9";
export const FIXTURE_INVITE_CODE = "B4RT-9XQZ-LMN2";

const STAMP = "2026-10-01T09:00:00Z";

export function seededGrants(): GrantOut[] {
  return [
    {
      id: SHARING_IDS.kimGrant,
      role: "coach",
      categories: ["training", "load"],
      purpose: "Autumn block",
      grantee_display_name: "Coach Kim",
      starts_at: STAMP,
      ends_at: "2027-01-09T23:59:00Z",
      status: "active",
      digest: false,
      needs_review: false,
      guardian_approved_at: null,
      revoked_at: null,
      revoked_by: null,
      created_at: STAMP,
      updated_at: STAMP,
    },
    {
      id: SHARING_IDS.leeGrant,
      role: "physio",
      categories: ["soreness"],
      purpose: "Shoulder follow-up",
      grantee_display_name: "Physio Lee",
      starts_at: "2026-09-01T09:00:00Z",
      ends_at: "2026-12-01T23:59:00Z",
      status: "revoked",
      digest: false,
      needs_review: false,
      guardian_approved_at: null,
      revoked_at: "2026-09-20T09:00:00Z",
      revoked_by: "athlete",
      created_at: "2026-09-01T09:00:00Z",
      updated_at: "2026-09-20T09:00:00Z",
    },
  ];
}

export function seededSharedAthletes(): SharedAthleteOut[] {
  return [
    {
      athlete_id: SHARING_IDS.mia,
      display_name: "Mia",
      grant_id: SHARING_IDS.miaGrant,
      role: "coach",
      categories: ["training", "load", "wellness", "soreness", "matches"],
      ends_at: "2027-03-01T23:59:00Z",
      is_minor: null,
    },
    {
      athlete_id: SHARING_IDS.leo,
      display_name: "Leo",
      grant_id: SHARING_IDS.leoGrant,
      role: "coach",
      categories: ["load"],
      ends_at: "2026-12-20T23:59:00Z",
      is_minor: null,
    },
  ];
}

export function seededAccessLog(): AccessLogItem[] {
  return [
    { id: "ac000000-0000-4000-8000-000000000003", viewer_display_name: "Coach Kim", role: "coach", category: "load", viewed_at: "2026-10-09T17:30:00Z" },
    { id: "ac000000-0000-4000-8000-000000000002", viewer_display_name: "Coach Kim", role: "coach", category: "training", viewed_at: "2026-10-08T08:15:00Z" },
    { id: "ac000000-0000-4000-8000-000000000001", viewer_display_name: null, role: "physio", category: "soreness", viewed_at: "2026-09-15T12:00:00Z" },
  ];
}

export function seededGuardianMinors(): GuardianMinorOut[] {
  return [
    {
      link_id: SHARING_IDS.noraLink,
      minor_athlete_id: SHARING_IDS.nora,
      minor_display_name: "Nora",
      status: "active",
      active_from: "2026-09-03T09:00:00Z",
      grants: [
        {
          id: SHARING_IDS.noraCoachGrant,
          role: "coach",
          categories: ["training", "load"],
          grantee_display_name: "Coach Kim",
          status: "pending_guardian",
          digest: false,
          ends_at: "2027-01-09T23:59:00Z",
          is_you: false,
        },
        {
          id: SHARING_IDS.noraPhysioGrant,
          role: "physio",
          categories: ["soreness"],
          grantee_display_name: "Physio Lee",
          status: "active",
          digest: false,
          ends_at: "2026-12-01T23:59:00Z",
          is_you: false,
        },
      ],
    },
    {
      link_id: SHARING_IDS.theoLink,
      minor_athlete_id: SHARING_IDS.theo,
      minor_display_name: "Theo",
      status: "pending_acceptance",
      active_from: null,
      grants: [],
    },
  ];
}

export function seededGuardianLinks(): GuardianLinkOut[] {
  return [
    {
      id: SHARING_IDS.alexLink,
      guardian_display_name: "Alex",
      status: "pending_acceptance",
      accepted_at: null,
      active_from: null,
      ended_at: null,
      ended_reason: null,
      created_at: "2026-10-10T08:00:00Z",
    },
  ];
}

/** The redeemed minor for `FIXTURE_GUARDIAN_CODE`. */
export const REDEEMED_MINOR: GuardianMinorOut = {
  link_id: "11110000-0000-4000-8000-000000000003",
  minor_athlete_id: "a1a10000-0000-4000-8000-000000000005",
  minor_display_name: "Ivy",
  status: "pending_acceptance",
  active_from: null,
  grants: [],
};
