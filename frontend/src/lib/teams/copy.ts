/**
 * Every string of the Phase 7b team screens (`/teams`, `/teams/[id]`, the team switcher, the
 * transition report) in one place, so the safety review and the banned-wording scan see all of
 * it (docs/SAFETY_AND_LANGUAGE.md). Membership is not consent: the copy never suggests that
 * joining a team shares anything.
 */
import type { MembershipEndedReason, TeamRole } from "@/lib/api/types";
import { MEMBERSHIP_STATUS_LABELS, TEAM_ROLE_LABELS } from "@/lib/labels";

export const TEAMS_TITLE = "Teams";
export const TEAMS_INTRO =
  "Joining a team shows your name and role, nothing else.";
export const TEAM_SWITCHER_LABEL = "Switch team";
export const TEAM_SWITCHER_ALL = "All teams";
export const TEAM_SWITCHER_NONE = "Teams";

export const MY_TEAMS_HEADING = "Your teams";
export const MY_TEAMS_EMPTY = "You are not in a team yet.";
export const TEAM_INVITATIONS_HEADING = "Team invitations";
export const TEAM_INVITATIONS_EMPTY = "No team invitations waiting.";
export const ACCEPT_TEAM_LABEL = "Join team";
export const DECLINE_TEAM_LABEL = "Decline";
export const TEAM_ACCEPTED = "You joined the team. It sees your name and role, nothing else.";
export const TEAM_DECLINED = "Invitation declined.";
export const TEAM_INVITATION_GONE = "That invitation is no longer open.";
export const TEAM_ALREADY_MEMBER = "You are already in this team.";

export function teamInvitationText(role: TeamRole, team: string, organization: string, from: string | null): string {
  const by = from ? `${from} invited you` : "You were invited";
  return `${by} to join ${team} (${organization}) as ${roleWithArticle(role)}.`;
}

export const CREATE_ORG_HEADING = "Create an organization";
export const CREATE_ORG_INTRO = "For a club, school or academy. You become its admin.";
export const ORG_NAME_LABEL = "Organization name";
export const FIRST_TEAM_LABEL = "First team name (optional)";
export const CREATE_ORG_LABEL = "Create organization";
export const ORG_CREATED = "Organization created.";
export const NAME_NOT_ALLOWED = "Names can't include contact details like phone numbers, emails or social handles.";
export const CREATE_TEAM_HEADING = "Add a team";
export const TEAM_NAME_LABEL = "Team name";
export const CREATE_TEAM_LABEL = "Add team";
export const TEAM_CREATED = "Team added.";
export const NAME_REQUIRED = "Enter a name.";

export const TRANSITIONS_HEADING = "When a membership ended";
export const TRANSITIONS_INTRO = "What stopped being shared when someone left a team.";
export const TRANSITIONS_EMPTY = "Nothing to show yet.";
export const VIEW_REPORT_LABEL = "See what changed";

// --- One team (/teams/[id]) -----------------------------------------------------------------

export const BACK_TO_TEAMS = "Teams";
export const TEAM_NOT_FOUND_TITLE = "Nothing to show";
export const TEAM_NOT_FOUND_TEXT = "This team isn't available to you.";
export const ROSTER_HEADING = "People";
export const STAFF_HEADING = "Staff";
export const ATHLETES_HEADING = "Athletes";
export const ROSTER_NOTE = "Names, roles and statuses only.";
export const ATHLETE_ROSTER_NOTE = "You see the staff and yourself.";
export const ROSTER_EMPTY = "No one here yet.";
export const PENDING_NAME = "Invitation waiting";
/** An ended member whose account was deleted: the roster keeps the row without a name. */
export const DELETED_MEMBER_NAME = "A deleted account";
export const YOU_SUFFIX = "(you)";

export const INVITE_HEADING = "Invite someone";
export const INVITE_EMAIL_LABEL = "Their email";
export const INVITE_EMAIL_HINT = "They must be 18 or older.";
export const INVITE_ROLE_LABEL = "Role";
export const SEND_INVITE_LABEL = "Send invitation";
export const INVITE_SENT = "Invitation saved. They'll see it when they sign in with this email.";
export const INVITE_EXISTS = "This person is already in the team or has an invitation waiting.";
export const INVITE_EMAIL_ERROR = "Enter their email address.";
export const INVITE_RATE_LIMITED = "You've sent a lot of invitations. Please try again later.";

export const SENT_INVITATIONS_HEADING = "Invitations waiting";
export const SENT_INVITATIONS_EMPTY = "No invitations waiting.";
export const WITHDRAW_LABEL = "Withdraw";
export const WITHDRAWN = "Invitation withdrawn.";

export function expiresLine(date: string): string {
  return `Open until ${date}`;
}

export const SEASONS_HEADING = "Seasons";
export const SEASONS_EMPTY = "No seasons yet.";
export const SEASON_NAME_LABEL = "Season name";
export const SEASON_STARTS_LABEL = "Starts on";
export const SEASON_ENDS_LABEL = "Ends on";
export const ADD_SEASON_LABEL = "Add season";
export const SEASON_ADDED = "Season added.";
export const SEASON_DATES_ERROR = "Choose an end date on or after the start, at most a year later.";

export const SUSPEND_LABEL = "Pause";
export const REINSTATE_LABEL = "Resume";
export const REMOVE_LABEL = "Remove from team";
export const LEAVE_LABEL = "Leave team";
export const KEEP_LABEL = "Keep";
export const MEMBERSHIP_ACTION_ERROR = "Couldn't change that membership. Please try again.";
export const LAST_ADMIN_MESSAGE = "An organization needs at least one admin, so this membership can't end.";

export function removeQuestion(name: string): string {
  return `Remove ${name} from the team? Anything shared through this team stops at once.`;
}
export const LEAVE_QUESTION =
  "Leave this team? Anything you shared through this team stops at once. Your own records stay with you.";

export function endedSharingLine(count: number): string {
  if (count === 0) return "Nothing was shared through this team.";
  return count === 1 ? "1 sharing through this team ended." : `${String(count)} sharings through this team ended.`;
}

// --- Transition report ----------------------------------------------------------------------

export const REPORT_TITLE = "What changed";
export function reportIntro(team: string, organization: string, youLeft: boolean, member: string | null): string {
  const who = youLeft ? "You left" : `${member ?? "A member"} left`;
  return `${who} ${team} (${organization}).`;
}
export const GRANTS_ENDED_HEADING = "Sharing that ended";
export const GRANTS_ENDED_EMPTY = "No sharing ended.";
export const SUMMARIES_HEADING = "Restriction summaries no longer visible";
export const SUMMARIES_EMPTY = "No restriction summaries were affected.";
export const UNKNOWN_PERSON = "A deleted account";

export function grantEndedLine(until: string, ended: string): string {
  return `Was shared until ${until}. Ended ${ended}.`;
}
export function summaryEndedLine(until: string): string {
  return `Was visible until ${until}.`;
}

export function roleLabel(role: TeamRole): string {
  return TEAM_ROLE_LABELS[role];
}

function roleWithArticle(role: TeamRole): string {
  const label = TEAM_ROLE_LABELS[role].toLowerCase();
  return /^[aeiou]/.test(label) ? `an ${label}` : `a ${label}`;
}

export const ENDED_REASON_LABELS: Record<MembershipEndedReason, string> = {
  declined: "Declined",
  withdrawn: "Withdrawn",
  expired: "Expired",
  left: "Left",
  removed: "Removed",
};

export { MEMBERSHIP_STATUS_LABELS };

export const TEAMS_FETCH_ERROR = "Couldn't fetch your teams.";
export const TEAM_FETCH_ERROR = "Couldn't fetch this team.";
export const REPORT_FETCH_ERROR = "Couldn't fetch this report.";
export const ADULTS_ONLY_TEAMS = "Teams are for people aged 18 or over.";
