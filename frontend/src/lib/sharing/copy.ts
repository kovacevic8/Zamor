/**
 * Every athlete-, guardian- and grantee-facing string of the Phase 5 sharing screens, in one
 * place so the safety review and the banned-wording scan see all of it (docs/SAFETY_AND_LANGUAGE.md
 * "Privacy" and "Minors"). Plain, calm words; sharing is never pushed, and never described as
 * required or expected. Status is always printed as words (never colour alone).
 */
import type { DataCategory, GrantOut, GrantRole } from "@/lib/api/types";
import { APP_NAME } from "@/lib/brand";
import { DATA_CATEGORY_LABELS, GRANT_ROLE_LABELS } from "@/lib/labels";

// --- Shared everywhere ------------------------------------------------------------------------

/** The no-pressure line (docs/SAFETY_AND_LANGUAGE.md "Privacy"), shown with every sharing choice. */
export const NO_PRESSURE_LINE = "Sharing is always your choice. A coach can never require it.";

/** "Shared with 2 people"; only rendered when the count is above 0. */
export function sharedWithLabel(count: number): string {
  return count === 1 ? "Shared with 1 person" : `Shared with ${String(count)} people`;
}

/**
 * Invitations sent and not answered yet (`pending_acceptance_count`), shown next to the count
 * but never counted in it: nothing is shared until the person accepts.
 */
export function waitingToAcceptLabel(count: number): string {
  return `${String(count)} waiting to accept`;
}

/** Updated privacy line for the profile and the soreness sheet (replaces "Only you can see this"). */
export const PRIVATE_UNLESS_SHARED = "Private unless you share it.";

// --- Sharing screen (/you/sharing) -------------------------------------------------------------

export const SHARING_TITLE = "Sharing";
export const NOT_SHARING_MESSAGE = "You're not sharing with anyone.";
export const SHARE_WITH_SOMEONE_LABEL = "Share with someone";
export const GRANTS_HEADING = "People you share with";
export const PAST_GRANTS_HEADING = "Ended sharing";
export const ACCESS_HISTORY_LINK = "Who viewed what";
export const SHARED_WITH_ME_LINK = "Athletes who share with you";
export const GUARDIAN_SCREEN_LINK = "Guardian";

export const GRANTS_FETCH_ERROR = "Couldn't fetch your sharing. Please try again.";
export const GRANT_SAVE_ERROR = "Couldn't save this sharing. Please try again.";
export const GRANT_REVOKE_ERROR = "Couldn't stop this sharing. Please try again.";

// Grant form
export const GRANT_FORM_HEADING = "Share with someone";
export const GRANTEE_EMAIL_LABEL = "Their account email";
// Never promises a notification: an address without a confirmed account is never emailed.
export const GRANTEE_EMAIL_HINT = "They must be 18 or older. Nothing is shared until they accept.";
export const ROLE_LABEL = "They are your";
export const CATEGORIES_LABEL = "What they can see";
export const CATEGORIES_HINT = "Everything else stays private.";
export const HEALTH_GROUP_HEADING = "Health-related";
export const PURPOSE_LABEL = "What it's for";
export const PURPOSE_HINT = "Just for you. Not shown to them.";
export const END_DATE_LABEL = "Ends on";
export const END_DATE_HINT = "Up to 12 months from today.";
export const SUBMIT_GRANT_LABEL = "Send invitation";
/** After `POST /sharing/grants` (always `pending_acceptance`): the same words whoever the email belongs to. */
export const INVITATION_SENT_MESSAGE = `Saved. They'll see your invitation when they sign in to ${APP_NAME} with this email. Nothing is shared until they accept.`;
export const CANCEL_LABEL = "Cancel";
export const MINOR_APPROVAL_LINE = "Your guardian needs to approve this before it starts.";
/** A plain line under the role chips for roles whose name alone is not enough. */
export const ROLE_DESCRIPTIONS: Partial<Record<GrantRole, string>> = {
  family: "A parent or family member",
  // Phase 7b (P7-D28, safety review): a wellness grant to this role lets them write psych notes.
  sport_psychologist: "They can also write notes only you and they can read.",
};

// The coach's weekly overview (the digest option, docs/API.md "Coach digest"): offered for the
// coach, S&C coach and physio roles only. It applies to every athlete, adult or under 18: the
// overview includes an athlete only when the grant has Load AND this option.
export const DIGEST_LABEL = "Include me in their weekly overview";
export const DIGEST_HINT = "They see a weekly list of notable changes in your load. Needs Load on.";
export const DIGEST_MINOR_NOTE = "Turning this on needs your guardian's approval.";
export const DIGEST_ON_NOTE = "Included in the weekly overview";

/** `422 family_not_applicable` (a minor picked the family role). */
export const FAMILY_NOT_APPLICABLE_MESSAGE =
  "Family sharing is for athletes 18 or older. Under 18, you can share with a linked guardian instead.";

export const MINOR_GUARDIAN_ROLE_LINE =
  "For a guardian already linked to you. They see only what you turn on.";

/**
 * `422 grantee_not_eligible` for any role but guardian (launch final L3): only the caller's own
 * email. Every other address gets the same "invitation sent" answer, so nobody learns who has
 * an account. As the API words it.
 */
export const OWN_EMAIL_MESSAGE = "That's your own email. Enter the email of the person you want to share with.";
/** `409 grant_exists` on create: a live grant or an unanswered invitation to the same email. */
export const GRANT_EXISTS_MESSAGE =
  "You already share with this person or have an invitation waiting for them. Edit that sharing instead.";
/** `429 rate_limited` on create, as the API words it. */
export const GRANT_RATE_LIMITED_MESSAGE = "You've sent a lot of sharing invitations today. Please try again later.";
export const EMAIL_ERROR = "Enter the email of their account.";
export const CATEGORY_ERROR = "Turn on at least one thing to share.";
export const PURPOSE_ERROR = "Add a short label (up to 120 characters).";
export const END_DATE_ERROR = "Choose a date from tomorrow up to 12 months from today.";

/** Plain descriptions of each shareable category: what the other person sees, and what they never see. */
export const CATEGORY_DESCRIPTIONS: Record<GrantableCategory, string> = {
  restriction_summary: "Approved summaries addressed to them. Never a clinical note.",
  clinical: "Notes by a physio, athletic trainer or clinician.",
  nutrition: "Notes by a nutritionist, physio, athletic trainer or clinician.",
  training: "Date, sport, duration, effort, activities. Never your notes. A coach can propose sessions.",
  load: "Weekly total, days logged and body-region estimates.",
  matches: "Results, scores and your rating. Never the opponent level.",
  wellness: "Check-in ratings for sleep, fatigue, stress and soreness. Never your notes.",
  soreness: "Body region, date and 0 to 10 rating. Never your notes.",
};

/** The Phase 5 grantable categories (`GRANTABLE_CATEGORIES` in the API). */
export type SharableCategory = Extract<DataCategory, "training" | "load" | "wellness" | "soreness" | "matches">;
export const EVERYDAY_CATEGORIES: readonly SharableCategory[] = ["training", "load", "matches"];
/** Health-adjacent: separate opt-ins, never implied by another category. */
export const HEALTH_CATEGORIES: readonly SharableCategory[] = ["wellness", "soreness"];
export const SHARABLE_CATEGORIES: readonly SharableCategory[] = [...EVERYDAY_CATEGORIES, ...HEALTH_CATEGORIES];

/**
 * Phase 7b: categories that open records written by staff. Adults only (`403 adults_only` for a
 * minor owner), never default, never implied by another category (P7-D3).
 */
export type RecordCategory = Extract<DataCategory, "restriction_summary" | "clinical" | "nutrition">;
export const RECORD_CATEGORIES: readonly RecordCategory[] = ["restriction_summary", "clinical", "nutrition"];
export const RECORD_GROUP_HEADING = "Staff notes (18 and over)";
/** Everything a grant can name, in screen order. */
export type GrantableCategory = SharableCategory | RecordCategory;
export const GRANTABLE_CATEGORIES: readonly GrantableCategory[] = [...SHARABLE_CATEGORIES, ...RECORD_CATEGORIES];

/** Team scope of a grant (Phase 7b `GrantCreate.team_id`). */
export const SCOPE_LABEL = "Through a team";
export const SCOPE_PERSONAL_OPTION = "Personally (no team)";
export const SCOPE_HINT = "Ends when either of you leaves the team.";
export const TEAM_MEMBERSHIP_REQUIRED_MESSAGE = "You need to be an active member of that team to share through it.";

export function categoryLabel(category: DataCategory): string {
  return DATA_CATEGORY_LABELS[category] ?? category;
}

/** A stored role the app does not recognise (API returns `role: null`); such a grant allows nothing. */
export const UNKNOWN_ROLE_LABEL = "Unknown role";
export const UNKNOWN_ROLE_NOTE = "Not in use. It allows nothing.";

export function roleLabel(role: GrantRole | null | undefined): string {
  return role ? (GRANT_ROLE_LABELS[role] ?? role) : UNKNOWN_ROLE_LABEL;
}

// Grant card
export type GrantDisplayStatus =
  | "active"
  | "pending_guardian"
  | "pending_acceptance"
  | "declined"
  | "needs_review"
  | "expired"
  | "revoked";

export const GRANT_STATUS_LABELS: Record<GrantDisplayStatus, string> = {
  active: "Active",
  pending_guardian: "Waiting for guardian approval",
  pending_acceptance: "Waiting for them to accept",
  declined: "Declined",
  needs_review: "Needs review",
  expired: "Expired",
  revoked: "Revoked",
};

/** What a card says: a live grant made before 18 and not reviewed since reads "Needs review". */
export function grantDisplayStatus(grant: Pick<GrantOut, "status" | "needs_review">): GrantDisplayStatus {
  if ((grant.status === "active" || grant.status === "pending_guardian") && grant.needs_review) return "needs_review";
  return grant.status;
}

export const GRANT_ENDED_TURNED_18 = "Ended when you turned 18";

export function grantStatusText(grant: Pick<GrantOut, "status" | "needs_review" | "revoked_by"> & Partial<Pick<GrantOut, "ended_reason">>): string {
  const status = grantDisplayStatus(grant);
  if (status === "revoked" && grant.revoked_by === "guardian") return "Revoked by your guardian";
  if (status === "expired" && grant.ended_reason === "turned_18") return GRANT_ENDED_TURNED_18;
  return GRANT_STATUS_LABELS[status];
}

export const NEEDS_REVIEW_NOTE = "Set up before you turned 18. Keep, change or stop it.";
export const KEEP_AS_IS_LABEL = "Keep as is";
export const PENDING_NOTE = "Nothing is shared until your guardian approves it.";
export const PENDING_ACCEPTANCE_NOTE = "Nothing is shared until they accept.";
export const DECLINED_NOTE = "Nothing was shared. You can invite them again.";
/** A grant with neither a name (shown only once accepted) nor an email hint (grants made before launch final). */
export const UNNAMED_GRANTEE = "Someone you invited";

/**
 * Who a grant is with, as the owner sees it: the person's display name once they accepted,
 * before that the masked email the owner typed ("b***@example.com"), never whether it has an account.
 */
export function granteeLabel(grant: Pick<GrantOut, "grantee_display_name" | "grantee_email_hint">): string {
  return grant.grantee_display_name ?? grant.grantee_email_hint ?? UNNAMED_GRANTEE;
}

export const WITHDRAW_INVITATION_LABEL = "Withdraw invitation";
export const WITHDRAW_LABEL = "Withdraw";
export const KEEP_INVITATION_LABEL = "Keep invitation";

export function withdrawInvitationQuestion(label: string): string {
  return `Withdraw the invitation to ${label}? Nothing has been shared.`;
}
export const EDIT_GRANT_LABEL = "Edit";
export const SAVE_GRANT_LABEL = "Save changes";
export const MINOR_WIDEN_NOTE = "Adding something or a later end date needs your guardian's approval again.";
export const STOP_SHARING_LABEL = "Stop sharing";
export const KEEP_SHARING_LABEL = "Keep sharing";

export function stopSharingQuestion(name: string): string {
  return `Stop sharing with ${name}? They can't see anything from the next time they look.`;
}

export function endsOnText(formattedDate: string, ended: boolean): string {
  return ended ? `Ended ${formattedDate}` : `Until ${formattedDate}`;
}

/**
 * When the other person could first see what an active grant shares: the later of their
 * acceptance and (for an athlete under 18) the guardian's approval; the grant's start for a grant
 * that has neither date. Null while nothing is shared (waiting, declined, ended).
 */
export function sharingSince(
  grant: Pick<GrantOut, "status" | "starts_at" | "accepted_at" | "guardian_approved_at">,
): string | null {
  if (grant.status !== "active") return null;
  const dates = [grant.accepted_at, grant.guardian_approved_at].filter((value): value is string => typeof value === "string");
  if (dates.length === 0) return grant.starts_at;
  return dates.reduce((latest, value) => (new Date(value).getTime() > new Date(latest).getTime() ? value : latest));
}

/** "Sharing since 3 Oct 2026", beside "Until …". */
export function sharingSinceText(formattedDate: string): string {
  return `Sharing since ${formattedDate}`;
}

export function grantRoleLine(role: GrantRole | null): string {
  return role ? `As your ${roleLabel(role).toLowerCase()}` : UNKNOWN_ROLE_LABEL;
}

// --- Guardian link, minor side ----------------------------------------------------------------

export const GUARDIAN_SECTION_HEADING = "Your guardian";
export const GUARDIAN_EXPLAINER = "A guardian approves your sharing. They see only what you share with them.";
export const ADD_GUARDIAN_LABEL = "Add a guardian";
export const GUARDIAN_CODE_HEADING = "Your guardian code";
export const GUARDIAN_CODE_ONCE = "The code is shown only once.";
/** Three steps under a new code (a numbered list; was one paragraph before the trim of 2026-12-03). */
export const GUARDIAN_CODE_STEPS: readonly string[] = [
  "Give the code to your guardian.",
  "They enter it under Guardian in their own account.",
  "Accept the link here. It is active 48 hours after you accept.",
];
export const NO_GUARDIAN_MESSAGE = "No guardian linked yet.";
export const ACCEPT_LINK_LABEL = "Accept";
export const CANCEL_LINK_LABEL = "Cancel link";
export const KEEP_LINK_LABEL = "Keep link";
export const GUARDIAN_LINKS_FETCH_ERROR = "Couldn't fetch your guardian links. Please try again.";
export const GUARDIAN_LINK_ERROR = "Couldn't update this link. Please try again.";
export const GUARDIAN_INVITE_ERROR = "Couldn't make a code. Please try again.";

export function codeValidUntil(formattedDateTime: string): string {
  return `Valid until ${formattedDateTime}.`;
}

export function wantsToLinkText(name: string): string {
  return `${name} entered your code. Accept if this is your guardian.`;
}

export function activeFromText(formattedDateTime: string): string {
  return `Active from ${formattedDateTime}`;
}

export const COOLING_OFF_NOTE = "Either of you can cancel before then.";

/** The minor's cancel confirmation: grants that guardian approved go back to waiting for approval. */
export const GUARDIAN_CANCEL_PAUSES_NOTE =
  "Sharing they approved with a coach, S&C coach or physio pauses until a guardian approves it again.";

export function cancelLinkQuestion(name: string): string {
  return `Cancel the link with ${name}? Anything you share with them stops too. ${GUARDIAN_CANCEL_PAUSES_NOTE}`;
}

export function linkEndedText(reason: string | null): string {
  if (reason === "turned_18") return "Ended when you turned 18";
  if (reason === "cancelled_by_guardian") return "Cancelled by your guardian";
  if (reason === "cancelled_by_minor") return "Cancelled by you";
  return "Ended";
}

// --- Guardian screen (/guardian) --------------------------------------------------------------

export const GUARDIAN_TITLE = "Guardian";
export const GUARDIAN_INTRO = "Link with a young athlete's code. Linking alone shows you nothing.";
export const REDEEM_HEADING = "Enter a code";
export const REDEEM_CODE_LABEL = "Code";
export const REDEEM_CODE_HINT = "For example K7QM-3TXH-PWA9.";
export const REDEEM_LABEL = "Link";
export const REDEEM_EMPTY_ERROR = "Enter the code you were given.";
export const REDEEM_NOT_FOUND =
  "That code didn't work. It may have expired or been used already. Ask for a new one.";
export const REDEEM_ERROR = "Couldn't link with that code. Please try again.";
/** `409 guardian_limit`, as the API words it. */
export const GUARDIAN_LIMIT_MESSAGE =
  "This athlete already has 2 guardians linked or waiting, the most an account can have.";

/** `429 rate_limited` on redeem, with the wait from `Retry-After` when the server sent one. */
export function redeemRateLimitedMessage(retryAfterSeconds: number | undefined): string {
  if (retryAfterSeconds === undefined || retryAfterSeconds <= 0) return "Too many attempts. Please try again later.";
  const minutes = Math.max(1, Math.ceil(retryAfterSeconds / 60));
  return minutes === 1
    ? "Too many attempts. Please try again in about 1 minute."
    : `Too many attempts. Please try again in about ${String(minutes)} minutes.`;
}

export const REDEEM_MINOR_NOTE = "Guardian links are for adults (18 or older) with their own account.";
export const LINKED_ATHLETES_HEADING = "Athletes linked to you";
export const NO_LINKED_ATHLETES = "No athletes linked to you yet.";
export const GUARDIAN_MINORS_FETCH_ERROR = "Couldn't fetch your links. Please try again.";
export const GUARDIAN_ACTION_ERROR = "Couldn't save that. Please try again.";
export const APPROVE_LABEL = "Approve";
export const DECLINE_LABEL = "Decline";
export const REVOKE_LABEL = "Stop this sharing";
export const NEEDS_APPROVAL_HEADING = "Waiting for your approval";
export const ACTIVE_SHARING_HEADING = "Active sharing";
export const NO_SHARING_TO_REVIEW = "Nothing to approve right now.";
export const GUARDIAN_DIGEST_NOTE = "Includes the coach's summary of changes";
/** `is_you`: the guardian is also the grantee (for example a parent who coaches); never approvable by them. */
export const IS_YOU_NOTE = "You can't approve sharing with yourself. Another guardian needs to approve it.";
/** A pending coach or S&C grant with Training: approving it also allows planning proposals. */
export const TRAINING_PROPOSALS_NOTE = "Approving Training also lets them propose planned sessions.";
/** `409 invalid_grant_state` when the minor changed the grant after the guardian opened it (the API's words). */
export const GRANT_CHANGED_MESSAGE = "This sharing has changed since you opened it. Please review it again.";
export const SEE_SHARED_WITH_YOU = "See what they share with you";

export function waitingForAcceptText(name: string): string {
  return `Waiting for ${name} to accept.`;
}

/** A grantee the guardian can't name (no display name yet). */
export const GUARDIAN_UNNAMED_GRANTEE = "Someone they invited";

export function guardianGrantLine(granteeName: string, role: GrantRole): string {
  return `${granteeName || GUARDIAN_UNNAMED_GRANTEE}, ${roleLabel(role).toLowerCase()}`;
}

export function declineQuestion(granteeName: string): string {
  return `Decline? ${granteeName} won't see anything.`;
}

export function revokeQuestion(granteeName: string): string {
  return `Stop this sharing? ${granteeName} can't see anything from the next time they look.`;
}

export function guardianCancelQuestion(minorName: string): string {
  return `Cancel your link with ${minorName}? You will no longer approve their sharing, and anything they share with you stops.`;
}

// --- Access history (/you/sharing/history) ----------------------------------------------------

export const HISTORY_TITLE = "Who viewed what";
export const HISTORY_INTRO = "Visible only to you.";
export const HISTORY_EMPTY_TITLE = "No views yet.";
export const HISTORY_FETCH_ERROR = "Couldn't fetch who viewed what. Please try again.";
export const SHOW_MORE_LABEL = "Show more";
export const DELETED_VIEWER = "An account that no longer exists";
export const BACK_TO_SHARING = "Back to Sharing";

export function viewedLine(roleText: string, category: string): string {
  return `${roleText} · ${category}`;
}

// --- Shared athletes (/shared, /shared/[athleteId]) -------------------------------------------

/**
 * Before the API's guidance on a shared soreness view: whose entries it is about. It carries no
 * severity; each box under it lists the API's reasons, in the athlete's own terms.
 */
export const SHARED_GUIDANCE_LEAD_IN = "From their own entries, with the reason for each.";

export const SHARED_TITLE = "Shared with you";
export const SHARED_EMPTY_TITLE = "No one is sharing with you right now.";
/**
 * For someone nobody shares with yet (the supporter home and "Shared with you"): who starts
 * sharing, in one line, then three steps. Access can't be requested: sharing is the athlete's
 * choice. The caller's own email is the one the athlete has to type, so it is printed.
 */
export const HOW_SHARING_STARTS = "Sharing starts with the athlete.";
export function sharingStartSteps(email: string | null | undefined): readonly string[] {
  return [
    "The athlete opens Sharing in their account.",
    email ? `They enter your email (${email}) and choose what you see.` : "They enter your account email and choose what you see.",
    "You accept their invitation here.",
  ];
}
export const SHARED_FETCH_ERROR = "Couldn't fetch who shares with you. Please try again.";
export const SHARED_VIEW_ERROR = "Couldn't fetch this. Please try again.";
export const SHARED_NOT_FOUND_TITLE = "Nothing to show";
export const SHARED_NOT_FOUND_DESCRIPTION =
  "This athlete isn't sharing this with you right now.";
export const BACK_TO_SHARED = "Back to Shared with you";
export const SHARED_VIEW_LABEL = "What they share";
export const SHARED_SESSIONS_EMPTY = "No sessions logged yet.";
export const SHARED_MATCHES_EMPTY = "No matches recorded yet.";
export const SHARED_SORENESS_LABEL = "Soreness and pain, last 14 days";
export const SHARED_READ_ONLY_NOTE = "Read only. Their notes are never shared.";
export const UNMATCHED_ACTIVITY = "Activity not matched";
export const PREVIOUS_WEEK_LABEL = "Previous week";
export const NEXT_WEEK_LABEL = "Next week";
export const SHARED_NO_REGIONS = "No region estimates this week.";

// Invitations (grantee side, launch final L3). Calm: an invitation is a question, never a task.
export const INVITATIONS_HEADING = "Invitations";
export const INVITATIONS_INTRO = "Nothing is shared until you accept.";
export const INVITATIONS_FETCH_ERROR = "Couldn't fetch your invitations. Please try again.";
export const ACCEPT_INVITATION_LABEL = "Accept";
export const DECLINE_INVITATION_LABEL = "Decline";
export const KEEP_DECIDING_LABEL = "Not now";
export const INVITATION_ACTION_ERROR = "Couldn't save your answer. Please try again.";
/** `409 invalid_grant_state` on accept when the athlete changed it after the list was read (the API's words). */
export const INVITATION_CHANGED_MESSAGE = "This invitation has changed since you opened it. Please review it again.";
/** `404` or `409 invalid_grant_state`: withdrawn, expired or already answered. */
export const INVITATION_GONE_MESSAGE = "This invitation is no longer waiting for an answer.";
/** `409 grant_exists` on accept, as the API words it. */
export const INVITATION_DUPLICATE_MESSAGE =
  "This athlete already shares with you. You can decline this one; they can edit the sharing you already have.";
/** After accepting. Never says whether a guardian's approval follows (that would tell an adult the athlete is under 18). */
export const INVITATION_ACCEPTED_MESSAGE = "Accepted. It will appear here once it's active.";
export const INVITATION_DECLINED_MESSAGE = "Declined. Nothing is shared.";
export const INVITATION_DIGEST_NOTE = "They would also appear in your weekly overview.";

/** "Sam wants to share some of their data with you as their coach: Training, Load. Until Mon, 1 Mar 2027." */
export function invitationText(name: string, role: GrantRole, categories: readonly DataCategory[] = [], until = ""): string {
  const what = categories.map(categoryLabel).join(", ");
  return `${name} wants to share some of their data with you as their ${roleLabel(role).toLowerCase()}: ${what}. Until ${until}.`;
}

export function declineInvitationQuestion(name: string): string {
  return `Decline ${name}'s invitation? Nothing is shared, and they will see that you declined.`;
}

export function sharedBanner(name: string): string {
  return `${name} shared this with you. Views are recorded and visible to them.`;
}

export function sharedAsLine(role: GrantRole, until: string): string {
  return `As their ${roleLabel(role).toLowerCase()} · until ${until}`;
}

export function selfRatingText(rating: number): string {
  return `Self-rating ${String(rating)}/10`;
}

/** A team-scoped grant (Phase 7b): it ends by itself when either person leaves the team. */
export const TEAM_SCOPED_NOTE = "Through a team. Ends when either of you leaves it.";
