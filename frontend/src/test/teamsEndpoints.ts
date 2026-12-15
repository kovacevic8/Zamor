/**
 * Stateful stand-ins for the Phase 7b teams, memberships and records endpoints, re-exported by
 * `fixtureEndpoints.ts` (so every screen test that mocks `@/lib/api/endpoints` with it gets
 * them) and reset by its `resetFixtureState()`. Behaviour follows docs/API.md "Organizations and
 * teams (Phase 7b)" and "Records (Phase 7b)":
 *
 * - Sam (the fixture athlete) is an active athlete of "Riverside U18" (Riverside Club) and has
 *   one team invitation waiting (Harbour Academy, coach). Ending Sam's own athlete membership
 *   revokes the team-scoped grant to coach Kim and answers the transition report.
 * - Records: Mia (shared with Sam as coach) has one approved practice note by Sam and one
 *   restriction summary addressed to Sam. Any other athlete's list is `200` with no items. Sam's own record has an approved staff note. Drafts
 *   are visible to their author only. Unknown ids are `404`.
 * - `setFixtureClinicalNotesEnabled(true)` turns the clinical-note editor on (default off,
 *   like production; AC7b.8): creating a clinical or psych note while off is `404`.
 */
import { vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import type { RecordListQuery } from "@/lib/api/endpoints";
import type {
  MembershipEndResponse,
  MembershipInvitationOut,
  MembershipInvitationSent,
  MembershipOut,
  OrganizationCreate,
  OrganizationOut,
  RecordApproveRequest,
  RecordCreate,
  RecordOut,
  RecordRevision,
  RestrictionSharePreview,
  RosterMemberOut,
  SeasonCreate,
  SeasonOut,
  TeamOut,
  TeamRole,
  TransitionReportOut,
} from "@/lib/api/types";
import { SHARING_IDS } from "./sharingFixtures";

export const TEAM_IDS = {
  org: "0a000000-0000-4000-8000-000000000001",
  team: "0b000000-0000-4000-8000-000000000001",
  samMembership: "0c000000-0000-4000-8000-000000000001",
  kimMembership: "0c000000-0000-4000-8000-000000000002",
  invitation: "0d000000-0000-4000-8000-000000000001",
  kimGrant: "0e000000-0000-4000-8000-000000000001",
  kimUser: "0f000000-0000-4000-8000-000000000001",
  samUser: "u7000000-0000-4000-8000-000000000001",
  samAthlete: "a7000000-0000-4000-8000-000000000001",
} as const;

export const RECORD_IDS = {
  miaNote: "1a000000-0000-4000-8000-000000000001",
  miaSummary: "1a000000-0000-4000-8000-000000000002",
  samStaffNote: "1a000000-0000-4000-8000-000000000003",
} as const;

const NOW = "2026-10-10T12:00:00Z";

function settle<T>(value: T): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(value), 0));
}
function notFound(): ApiError {
  return new ApiError({ status: 404, code: "not_found", message: "Not found." });
}
function conflict(code: string, message: string): ApiError {
  return new ApiError({ status: 409, code, message });
}

let nextId = 0;
function newId(prefix: string): string {
  nextId += 1;
  return `${prefix}000000-0000-4000-8000-${String(nextId).padStart(12, "0")}`;
}

// --- Teams --------------------------------------------------------------------------------------

function team(rest: Partial<TeamOut> = {}): TeamOut {
  return {
    id: TEAM_IDS.team,
    organization_id: TEAM_IDS.org,
    organization_name: "Riverside Club",
    name: "Riverside U18",
    my_role: "athlete",
    my_membership_id: TEAM_IDS.samMembership,
    my_status: "active",
    archived_at: null,
    created_at: "2026-09-01T10:00:00Z",
    updated_at: "2026-09-01T10:00:00Z",
    ...rest,
  };
}

let teams: TeamOut[] = [];
let roster: RosterMemberOut[] = [];
let memberInvitations: MembershipInvitationOut[] = [];
let sentInvitations: MembershipInvitationSent[] = [];
let seasons: SeasonOut[] = [];
let organizations: OrganizationOut[] = [];
let reports: TransitionReportOut[] = [];

function seededRoster(): RosterMemberOut[] {
  return [
    { membership_id: TEAM_IDS.kimMembership, display_name: "Kim", email_hint: null, role: "coach", status: "active", valid_from: "2026-09-01T10:00:00Z", valid_to: null, is_you: false },
    { membership_id: TEAM_IDS.samMembership, display_name: "Sam", email_hint: null, role: "athlete", status: "active", valid_from: "2026-09-02T10:00:00Z", valid_to: null, is_you: true },
  ];
}

/** Sam as the team's manager instead (sees the full roster, invites, seasons, pauses members). */
export function setFixtureTeamRole(role: TeamRole): void {
  teams = teams.map((item) => ({ ...item, my_role: role }));
  roster = roster.map((member) => (member.is_you ? { ...member, role } : member));
}

export const TRANSITION_REPORT_FIXTURE: TransitionReportOut = {
  membership_id: TEAM_IDS.samMembership,
  organization_name: "Riverside Club",
  team_name: "Riverside U18",
  member_display_name: "Sam",
  you_left: true,
  ended_at: NOW,
  grants_ended: [
    {
      grant_id: TEAM_IDS.kimGrant,
      grantee_display_name: "Kim",
      role: "coach",
      categories: ["training", "restriction_summary"],
      was_until: "2027-01-31T23:59:00Z",
      ended_at: NOW,
    },
  ],
  summaries_no_longer_visible: [{ record_id: "1a000000-0000-4000-8000-0000000000ff", recipient_display_name: "Kim", ends_at: "2026-10-24" }],
  records_note:
    "Records written in this team's context stay part of your record. This team's staff can no longer see them through this team, but anyone who wrote a record keeps access to what they wrote. You can delete any record about you.",
};

export const listTeams = vi.fn(() => settle({ items: [...teams] }));
export const listOrganizations = vi.fn(() => settle({ items: [...organizations] }));
export const getTeam = vi.fn((id: string): Promise<TeamOut> => {
  const found = teams.find((item) => item.id === id);
  return found ? settle(found) : Promise.reject(notFound());
});
export const listTeamMembers = vi.fn((id: string) => (teams.some((item) => item.id === id) ? settle({ items: [...roster] }) : Promise.reject(notFound())));
export const listSeasons = vi.fn((id: string) => (teams.some((item) => item.id === id) ? settle({ items: [...seasons] }) : Promise.reject(notFound())));
export const createSeason = vi.fn((teamId: string, body: SeasonCreate): Promise<SeasonOut> => {
  const season: SeasonOut = { id: newId("2a"), team_id: teamId, ...body, created_at: NOW, updated_at: NOW };
  seasons = [season, ...seasons];
  return settle(season);
});
export const listTeamInvitations = vi.fn((id: string) => {
  const current = teams.find((item) => item.id === id);
  if (!current || current.my_role === "athlete") return Promise.reject(notFound());
  return settle({ items: [...sentInvitations] });
});
export const inviteToTeam = vi.fn((teamId: string, body: { email: string; role: TeamRole }): Promise<MembershipInvitationSent> => {
  const [user = "", domain = ""] = body.email.split("@");
  const sent: MembershipInvitationSent = {
    id: newId("2b"),
    team_id: teamId,
    role: body.role,
    email_hint: `${user.charAt(0)}***@${domain}`,
    status: "invited",
    expires_at: "2026-10-24T12:00:00Z",
    created_at: NOW,
  };
  sentInvitations = [sent, ...sentInvitations];
  return settle(sent);
});
export const withdrawTeamInvitation = vi.fn((_teamId: string, id: string): Promise<MembershipInvitationSent> => {
  const found = sentInvitations.find((item) => item.id === id);
  if (!found) return Promise.reject(notFound());
  sentInvitations = sentInvitations.filter((item) => item.id !== id);
  return settle({ ...found, status: "ended" });
});
export const listMembershipInvitations = vi.fn(() => settle({ items: [...memberInvitations] }));

function membershipOut(rest: Partial<MembershipOut>): MembershipOut {
  return {
    id: TEAM_IDS.samMembership,
    organization_id: TEAM_IDS.org,
    organization_name: "Riverside Club",
    team_id: TEAM_IDS.team,
    team_name: "Riverside U18",
    role: "athlete",
    status: "active",
    valid_from: "2026-09-02T10:00:00Z",
    valid_to: null,
    ended_reason: null,
    created_at: NOW,
    updated_at: NOW,
    ...rest,
  };
}

export const acceptMembershipInvitation = vi.fn((id: string): Promise<MembershipOut> => {
  const found = memberInvitations.find((item) => item.id === id);
  if (!found) return Promise.reject(notFound());
  memberInvitations = memberInvitations.filter((item) => item.id !== id);
  const joined = team({ id: newId("0b"), name: found.team_name, organization_name: found.organization_name, my_role: found.role, my_membership_id: id });
  teams = [...teams, joined];
  return settle(membershipOut({ id, team_id: joined.id, team_name: found.team_name, organization_name: found.organization_name, role: found.role }));
});
export const declineMembershipInvitation = vi.fn((id: string) => {
  if (!memberInvitations.some((item) => item.id === id)) return Promise.reject(notFound());
  memberInvitations = memberInvitations.filter((item) => item.id !== id);
  return settle({ id, decision: "declined" as const });
});
export const listMemberships = vi.fn(() => settle({ items: teams.map((item) => membershipOut({ id: item.my_membership_id ?? "", team_id: item.id, team_name: item.name, role: item.my_role ?? "athlete" })) }));

function changeStatus(id: string, status: RosterMemberOut["status"]): Promise<MembershipOut> {
  const found = roster.find((member) => member.membership_id === id);
  if (!found || found.is_you) return Promise.reject(notFound());
  roster = roster.map((member) => (member.membership_id === id ? { ...member, status } : member));
  return settle(membershipOut({ id, role: found.role, status }));
}
export const suspendMembership = vi.fn((id: string) => changeStatus(id, "suspended"));
export const reinstateMembership = vi.fn((id: string) => changeStatus(id, "active"));
export const endMembership = vi.fn((id: string): Promise<MembershipEndResponse> => {
  const found = roster.find((member) => member.membership_id === id);
  if (!found) return Promise.reject(notFound());
  if (found.status === "ended") return Promise.reject(conflict("invalid_membership_state", "Not active."));
  roster = roster.map((member) => (member.membership_id === id ? { ...member, status: "ended", valid_to: NOW } : member));
  const own = found.is_you;
  if (own) {
    teams = teams.filter((item) => item.my_membership_id !== id);
    reports = [TRANSITION_REPORT_FIXTURE, ...reports];
  }
  return settle({
    membership: membershipOut({ id, role: found.role, status: "ended", valid_to: NOW, ended_reason: own ? "left" : "removed" }),
    grants_ended_count: own ? 1 : 0,
    transition_report: own && found.role === "athlete" ? TRANSITION_REPORT_FIXTURE : null,
  });
});
export const listTransitionReports = vi.fn(() => settle({ items: [...reports] }));
export const getTransitionReport = vi.fn((id: string): Promise<TransitionReportOut> => {
  const found = reports.find((item) => item.membership_id === id);
  return found ? settle(found) : Promise.reject(notFound());
});
export const createOrganization = vi.fn((body: OrganizationCreate): Promise<OrganizationOut> => {
  if (/@|https?:/.test(body.name)) return Promise.reject(new ApiError({ status: 422, code: "name_not_allowed", message: "Not allowed." }));
  const orgId = newId("0a");
  const created: TeamOut[] = body.first_team_name
    ? [team({ id: newId("0b"), organization_id: orgId, organization_name: body.name, name: body.first_team_name, my_role: "org_admin", my_membership_id: newId("0c") })]
    : [];
  const org: OrganizationOut = { id: orgId, name: body.name, is_admin: true, teams: created, created_at: NOW, updated_at: NOW };
  organizations = [...organizations, org];
  teams = [...teams, ...created];
  return settle(org);
});
export const createTeam = vi.fn((orgId: string, body: { name: string }): Promise<TeamOut> => {
  const org = organizations.find((item) => item.id === orgId && item.is_admin);
  if (!org) return Promise.reject(notFound());
  const created = team({ id: newId("0b"), organization_id: orgId, organization_name: org.name, name: body.name, my_role: "org_admin", my_membership_id: newId("0c") });
  teams = [...teams, created];
  return settle(created);
});

// --- Records -------------------------------------------------------------------------------------

let clinicalEnabled = false;
let records: RecordOut[] = [];

export function setFixtureClinicalNotesEnabled(enabled: boolean): void {
  clinicalEnabled = enabled;
}

function base(rest: Partial<RecordOut>): Omit<RecordOut, "record_type" | "payload" | "category"> {
  return {
    id: newId("1b"),
    lineage_id: newId("1c"),
    version: 1,
    is_latest: true,
    status: "approved",
    athlete_id: SHARING_IDS.mia,
    athlete_display_name: "Mia",
    team_id: null,
    team_name: null,
    event_at: "2026-10-08T12:00:00Z",
    author_display_name: "Sam",
    is_author: true,
    approved_by_display_name: "Sam",
    approved_at: "2026-10-08T13:00:00Z",
    archived_at: null,
    source: "reported",
    confidence: 1,
    created_at: "2026-10-08T12:00:00Z",
    updated_at: "2026-10-08T13:00:00Z",
    ...rest,
  } as Omit<RecordOut, "record_type" | "payload" | "category">;
}

function seededRecords(): RecordOut[] {
  return [
    { ...base({ id: RECORD_IDS.miaNote, lineage_id: "1c000000-0000-4000-8000-0000000000a1" }), record_type: "practice_note", category: "training", payload: { text: "Footwork ladder, good rhythm.", related_session_id: null } },
    {
      ...base({ id: RECORD_IDS.miaSummary, lineage_id: "1c000000-0000-4000-8000-0000000000a2", author_display_name: "Dr Lee", is_author: false, approved_by_display_name: "Dr Lee" }),
      record_type: "restriction_summary",
      category: "restriction_summary",
      payload: { lines: ["No overhead serving"], effective_from: "2026-10-08", ends_at: "2026-10-22", recipients: null },
    },
    {
      ...base({ id: RECORD_IDS.samStaffNote, lineage_id: "1c000000-0000-4000-8000-0000000000a3", athlete_id: TEAM_IDS.samAthlete, athlete_display_name: "Sam", author_display_name: "Kim", is_author: false, approved_by_display_name: "Kim", team_id: TEAM_IDS.team, team_name: "Riverside U18" }),
      record_type: "practice_note",
      category: "training",
      payload: { text: "Worked on second serve toss.", related_session_id: null },
    },
  ];
}

const CATEGORY_OF: Record<RecordOut["record_type"], RecordOut["category"]> = {
  practice_note: "training",
  clinical_note: "clinical",
  restriction_summary: "restriction_summary",
  nutrition_note: "nutrition",
  psych_note: "mental_health",
};

export const getRecordCapabilities = vi.fn(() => settle({ clinical_notes_enabled: clinicalEnabled }));

/** Who may read a lineage at all: Mia's records are readable through Sam's coach grant; Sam's own. */
const READABLE_ATHLETES: ReadonlySet<string> = new Set([SHARING_IDS.mia, TEAM_IDS.samAthlete]);

function latestPerLineage(items: readonly RecordOut[]): RecordOut[] {
  const byLineage = new Map<string, RecordOut>();
  for (const record of items) {
    const current = byLineage.get(record.lineage_id);
    if (!current || record.version > current.version) byLineage.set(record.lineage_id, record);
  }
  return [...byLineage.values()];
}

export const listRecords = vi.fn((query: RecordListQuery = {}) => {
  const athleteId = query.athleteId ?? TEAM_IDS.samAthlete;
  // The API answers 200 with no items when the caller may read nothing about the athlete (safety review).
  if (!READABLE_ATHLETES.has(athleteId)) return settle({ items: [] as RecordOut[], total: 0, limit: query.limit ?? 20, offset: query.offset ?? 0 });
  let items = latestPerLineage(records.filter((record) => record.athlete_id === athleteId && (record.is_author || record.status !== "draft")));
  if (query.q) {
    const needle = query.q.toLowerCase();
    items = items.filter((record) => (record.record_type === "restriction_summary" ? record.payload.lines.join(" ") : record.payload.text).toLowerCase().includes(needle));
  }
  items.sort((a, b) => b.event_at.localeCompare(a.event_at));
  return settle({ items, total: items.length, limit: query.limit ?? 20, offset: query.offset ?? 0 });
});

export const createRecord = vi.fn((body: RecordCreate): Promise<RecordOut> => {
  if ((body.record_type === "clinical_note" || body.record_type === "psych_note") && !clinicalEnabled) return Promise.reject(notFound());
  const athleteId = body.athlete_id ?? TEAM_IDS.samAthlete;
  const own = athleteId === TEAM_IDS.samAthlete;
  const common = base({ athlete_id: athleteId, athlete_display_name: own ? "Sam" : "Mia", status: "draft", approved_at: null, approved_by_display_name: null, team_id: body.team_id ?? null, team_name: body.team_id ? "Riverside U18" : null, event_at: body.event_at });
  const record =
    body.record_type === "restriction_summary"
      ? ({
          ...common,
          record_type: "restriction_summary",
          category: "restriction_summary",
          payload: {
            lines: body.payload.lines,
            effective_from: body.payload.effective_from,
            ends_at: body.payload.ends_at,
            recipients: body.payload.recipient_user_ids.map((id) => ({ user_id: id, display_name: id === TEAM_IDS.kimUser ? "Kim" : null, role: "coach" as const })),
          },
        } as RecordOut)
      : ({ ...common, record_type: body.record_type, category: CATEGORY_OF[body.record_type], payload: body.payload } as RecordOut);
  records = [...records, record];
  return settle(record);
});

export const getRecord = vi.fn((id: string): Promise<RecordOut> => {
  const found = records.find((record) => record.id === id && (record.is_author || record.status !== "draft"));
  return found ? settle(found) : Promise.reject(notFound());
});

export const listRecordVersions = vi.fn((id: string) => {
  const found = records.find((record) => record.id === id);
  if (!found) return Promise.reject(notFound());
  const items = records.filter((record) => record.lineage_id === found.lineage_id).sort((a, b) => b.version - a.version);
  return settle({ items });
});

export const reviseRecord = vi.fn((id: string, body: RecordRevision): Promise<RecordOut> => {
  const found = records.find((record) => record.id === id);
  if (!found?.is_author) return Promise.reject(notFound());
  const latest = latestPerLineage(records.filter((record) => record.lineage_id === found.lineage_id))[0]!;
  if (body.base_version !== latest.version) return Promise.reject(conflict("record_version_conflict", "A newer version exists."));
  records = records.map((record) => (record.lineage_id === found.lineage_id ? { ...record, is_latest: false, status: record.status === "draft" ? "superseded" : record.status } : record));
  const payload =
    body.record_type === "restriction_summary"
      ? { lines: body.payload.lines, effective_from: body.payload.effective_from, ends_at: body.payload.ends_at, recipients: body.payload.recipient_user_ids.map((user) => ({ user_id: user, display_name: "Kim", role: "coach" as const })) }
      : body.payload;
  const next = { ...found, id: newId("1b"), version: latest.version + 1, is_latest: true, status: "draft", approved_at: null, approved_by_display_name: null, event_at: body.event_at, payload } as RecordOut;
  records = [...records, next];
  return settle(next);
});

export const getSharePreview = vi.fn((id: string): Promise<RestrictionSharePreview> => {
  const found = records.find((record) => record.id === id);
  if (found?.record_type !== "restriction_summary") return Promise.reject(notFound());
  if (found.status !== "draft") return Promise.reject(conflict("invalid_record_state", "Not a draft."));
  return settle({
    record_id: id,
    version: found.version,
    athlete_display_name: found.athlete_display_name,
    team_name: found.team_name,
    recipients: found.payload.recipients ?? [],
    all_recipients_eligible: true,
    fields_shown: ["id", "record_type", "athlete_display_name", "team_name", "author_display_name", "approved_at", "lines", "effective_from", "ends_at"],
    lines: found.payload.lines,
    effective_from: found.payload.effective_from,
    ends_at: found.payload.ends_at,
  });
});

export const approveRecord = vi.fn((id: string, body: RecordApproveRequest): Promise<RecordOut> => {
  const found = records.find((record) => record.id === id);
  if (!found?.is_author) return Promise.reject(notFound());
  if (found.status !== "draft") return Promise.reject(conflict("invalid_record_state", "Not a draft."));
  if (found.record_type === "restriction_summary" && !body.share) {
    return Promise.reject(new ApiError({ status: 422, code: "share_confirmation_required", message: "Confirm the share." }));
  }
  records = records.map((record) =>
    record.lineage_id === found.lineage_id && record.status === "approved" ? { ...record, status: "superseded" } : record,
  );
  const approved = { ...found, status: "approved", approved_at: NOW, approved_by_display_name: "Sam" } as RecordOut;
  records = records.map((record) => (record.id === id ? approved : record));
  return settle(approved);
});

export const archiveRecord = vi.fn((id: string): Promise<RecordOut> => {
  const found = records.find((record) => record.id === id);
  if (!found?.is_author) return Promise.reject(notFound());
  if (found.status !== "approved") return Promise.reject(conflict("invalid_record_state", "Nothing approved."));
  const archived = { ...found, status: "archived", archived_at: NOW } as RecordOut;
  records = records.map((record) => (record.id === id ? archived : record));
  return settle(archived);
});

export const deleteRecordDraft = vi.fn((id: string): Promise<void> => {
  const found = records.find((record) => record.id === id);
  if (!found?.is_author) return Promise.reject(notFound());
  if (found.status !== "draft") return Promise.reject(conflict("invalid_record_state", "Not a draft."));
  records = records.filter((record) => record.id !== id);
  return settle(undefined);
});

export const deleteRecordLineage = vi.fn((id: string): Promise<void> => {
  const found = records.find((record) => record.id === id);
  if (found?.athlete_id !== TEAM_IDS.samAthlete) return Promise.reject(notFound());
  records = records.filter((record) => record.lineage_id !== found.lineage_id);
  return settle(undefined);
});

export const listReceivedSummaries = vi.fn(() =>
  settle({ items: records.filter((record): record is Extract<RecordOut, { record_type: "restriction_summary" }> => record.record_type === "restriction_summary" && record.status === "approved" && !record.is_author) }),
);

export const listRecipientOptions = vi.fn((athleteId: string) =>
  athleteId === SHARING_IDS.mia ? settle({ items: [{ user_id: TEAM_IDS.kimUser, display_name: "Kim", role: "coach" as const }] }) : Promise.reject(notFound()),
);

export function resetTeamsFixtureState(): void {
  nextId = 0;
  teams = [team()];
  roster = seededRoster();
  memberInvitations = [
    { id: TEAM_IDS.invitation, organization_name: "Harbour Academy", team_name: "Harbour Seniors", role: "coach", invited_by_display_name: "Jo", expires_at: "2026-10-20T12:00:00Z", created_at: NOW },
  ];
  sentInvitations = [];
  seasons = [];
  organizations = [];
  reports = [];
  clinicalEnabled = false;
  records = seededRecords();
  for (const fn of [
    listTeams, listOrganizations, getTeam, listTeamMembers, listSeasons, createSeason, listTeamInvitations, inviteToTeam,
    withdrawTeamInvitation, listMembershipInvitations, acceptMembershipInvitation, declineMembershipInvitation, listMemberships,
    suspendMembership, reinstateMembership, endMembership, listTransitionReports, getTransitionReport, createOrganization, createTeam,
    getRecordCapabilities, listRecords, createRecord, getRecord, listRecordVersions, reviseRecord, getSharePreview, approveRecord,
    archiveRecord, deleteRecordDraft, deleteRecordLineage, listReceivedSummaries, listRecipientOptions,
  ]) {
    fn.mockClear();
  }
}

resetTeamsFixtureState();
