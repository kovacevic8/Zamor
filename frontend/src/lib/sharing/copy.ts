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
export const PRIVATE_UNLESS_SHARED = "Private unless you share it. You control who sees what on Sharing.";

// --- Sharing screen (/you/sharing) -------------------------------------------------------------

export const SHARING_TITLE = "Sharing";
export const SHARING_INTRO =
  "Nothing is shared unless you add it here. You pick the person, what they can see and until when, and you can stop at any time.";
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
export const GRANTEE_EMAIL_HINT = `They'll see your invitation when they sign in to ${APP_NAME} with this email. They must be 18 or older, and nothing is shared until they accept.`;
export const ROLE_LABEL = "They are your";
export const CATEGORIES_LABEL = "What they can see";
export const CATEGORIES_HINT = "Turn on each thing you want to share. Everything else stays private.";
export const HEALTH_GROUP_HEADING = "Health-related, shared only if you turn each on";
export const PURPOSE_LABEL = "What it's for";
export const PURPOSE_HINT = "A short label just for you, for example “Autumn block”. It isn't shown to them.";
export const END_DATE_LABEL = "Ends on";
export const END_DATE_HINT = "Up to 12 months from today. Sharing stops by itself on this date.";
export const SUBMIT_GRANT_LABEL = "Send invitation";
/** After `POST /sharing/grants` (always `pending_acceptance`): the same words whoever the email belongs to. */
export const INVITATION_SENT_MESSAGE = `Saved. They'll see your invitation when they sign in to ${APP_NAME} with this email. Nothing is shared until they accept.`;
export const CANCEL_LABEL = "Cancel";
export const MINOR_APPROVAL_LINE = "Your guardian needs to approve this before it starts.";
/** A plain line under the role chips for roles whose name alone is not enough. */
export const ROLE_DESCRIPTIONS: Partial<Record<GrantRole, string>> = {
  family: "A parent or family member",
};

// The coach's weekly overview (the digest option, docs/API.md "Coach digest"): offered for the
// coach, S&C coach and physio roles only. It applies to every athlete, adult or under 18: the
// overview includes an athlete only when the grant has Load AND this option.
export const DIGEST_LABEL = "Include me in their weekly overview";
export const DIGEST_HINT =
  "If on, they see a short weekly list of notable changes in your estimated load. It only applies when Load is on. Off by default.";
export const DIGEST_MINOR_NOTE = "Turning this on needs your guardian's approval.";
export const DIGEST_ON_NOTE = "Included in the weekly overview";

/** `422 family_not_applicable` (a minor picked the family role). */
export const FAMILY_NOT_APPLICABLE_MESSAGE =
  "Family sharing is for athletes 18 or older. Under 18, you can share with a linked guardian instead.";

export const MINOR_GUARDIAN_ROLE_LINE =
  "This is for a guardian already linked to your account. They see only what you turn on here.";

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
export const CATEGORY_DESCRIPTIONS: Record<SharableCategory, string> = {
  training: "Your sessions: date, sport, duration, effort and activities. Never your notes or the words you typed.",
  load: "Your estimated load: weekly totals and body regions, with confidence.",
  matches: "Results, scores and your own rating. Never the opponent level you typed.",
  wellness: "Your daily check-in numbers. Never your notes.",
  soreness: "Soreness and pain entries by body region. Never your notes.",
};

/** The Phase 5 grantable categories (`GRANTABLE_CATEGORIES` in the API). */
export type SharableCategory = Extract<DataCategory, "training" | "load" | "wellness" | "soreness" | "matches">;
export const EVERYDAY_CATEGORIES: readonly SharableCategory[] = ["training", "load", "matches"];
/** Health-adjacent: separate opt-ins, never implied by another category. */
export const HEALTH_CATEGORIES: readonly SharableCategory[] = ["wellness", "soreness"];
export const SHARABLE_CATEGORIES: readonly SharableCategory[] = [...EVERYDAY_CATEGORIES, ...HEALTH_CATEGORIES];

export function categoryLabel(category: DataCategory): string {
  return DATA_CATEGORY_LABELS[category] ?? category;
}

/** A stored role the app does not recognise (API returns `role: null`); such a grant allows nothing. */
export const UNKNOWN_ROLE_LABEL = "Unknown role";
export const UNKNOWN_ROLE_NOTE = "This sharing is not in use and allows nothing. You can stop it to tidy it up.";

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

export const NEEDS_REVIEW_NOTE =
  "You set this up before you turned 18. Check it is still what you want: keep it, change it or stop it.";
export const KEEP_AS_IS_LABEL = "Keep as is";
export const PENDING_NOTE = "Nothing is shared until your guardian approves it.";
export const PENDING_ACCEPTANCE_NOTE = "Nothing is shared until they accept. You can change or withdraw it until then.";
export const DECLINED_NOTE = "They declined. Nothing was shared. You can invite them again.";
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

export function grantRoleLine(role: GrantRole | null): string {
  return role ? `As your ${roleLabel(role).toLowerCase()}` : UNKNOWN_ROLE_LABEL;
}

// --- Guardian link, minor side ----------------------------------------------------------------

export const GUARDIAN_SECTION_HEADING = "Your guardian";
export const GUARDIAN_EXPLAINER =
  "A guardian is a parent or carer with their own account. They approve sharing with a coach, S&C coach or physio before it starts, and can stop it. A guardian sees nothing about you unless you share something with them here.";
export const ADD_GUARDIAN_LABEL = "Add a guardian";
export const GUARDIAN_CODE_HEADING = "Your guardian code";
export const GUARDIAN_CODE_ONCE = "This code is shown only once. Making a new one replaces it.";
export const GUARDIAN_CODE_HOW =
  "Give it to your guardian. They sign in to their own account, open Guardian and enter the code. Then you accept the link here. It becomes active 48 hours after you accept, and either of you can cancel before then.";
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
export const GUARDIAN_INTRO =
  "If a young athlete gave you a code, enter it here to link as their guardian. Linking shows you nothing by itself: you see only what they choose to share with you. You approve their sharing with a coach, S&C coach or physio before it starts, and you can stop it.";
export const REDEEM_HEADING = "Enter a code";
export const REDEEM_CODE_LABEL = "Code";
export const REDEEM_CODE_HINT = "12 letters and numbers, for example K7QM-3TXH-PWA9.";
export const REDEEM_LABEL = "Link";
export const REDEEM_EMPTY_ERROR = "Enter the code you were given.";
export const REDEEM_NOT_FOUND =
  "That code didn't work. It may have expired or been used already. Ask for a new one.";
export const REDEEM_ERROR = "Couldn't link with that code. Please try again.";
/** `409 guardian_limit`, as the API words it. */
export const GUARDIAN_LIMIT_MESSAGE =
  "This athlete already has 2 guardians linked or waiting, which is the most an account can have. The athlete can remove one before another is added.";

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
export const TRAINING_PROPOSALS_NOTE =
  "Approving Training also lets them propose planned sessions. You can see every proposal under this athlete's plans.";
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
export const HISTORY_INTRO = "Each time someone you share with opens your data, it is listed here. This list is visible only to you.";
export const HISTORY_EMPTY_TITLE = "No views yet.";
export const HISTORY_EMPTY_DESCRIPTION = "When someone you share with opens something, it shows up here.";
export const HISTORY_FETCH_ERROR = "Couldn't fetch who viewed what. Please try again.";
export const SHOW_MORE_LABEL = "Show more";
export const DELETED_VIEWER = "An account that no longer exists";
export const BACK_TO_SHARING = "Back to Sharing";

export function viewedLine(roleText: string, category: string): string {
  return `${roleText} · ${category}`;
}

// --- Shared athletes (/shared, /shared/[athleteId]) -------------------------------------------

/** Before the API's professional-help guidance on a shared soreness view: whose pain it is about. */
export const SHARED_GUIDANCE_LEAD_IN = "They logged pain that has been severe or lasted several days.";

export const SHARED_TITLE = "Shared with you";
export const SHARED_INTRO =
  "Athletes who chose to share some of their data with you. You see only what they picked, until the end date, and they can stop at any time.";
export const SHARED_EMPTY_TITLE = "No one is sharing with you right now.";
export const SHARED_EMPTY_DESCRIPTION = "When an athlete shares with you, they appear here.";
export const SHARED_FETCH_ERROR = "Couldn't fetch who shares with you. Please try again.";
export const SHARED_VIEW_ERROR = "Couldn't fetch this. Please try again.";
export const SHARED_NOT_FOUND_TITLE = "Nothing to show";
export const SHARED_NOT_FOUND_DESCRIPTION =
  "This athlete isn't sharing this with you right now. They may have stopped sharing, or the end date has passed.";
export const BACK_TO_SHARED = "Back to Shared with you";
export const SHARED_VIEW_LABEL = "What they share";
export const SHARED_SESSIONS_EMPTY = "No sessions logged yet.";
export const SHARED_MATCHES_EMPTY = "No matches recorded yet.";
export const SHARED_SORENESS_LABEL = "Soreness and pain, last 14 days";
export const SHARED_READ_ONLY_NOTE = "Read only. Notes and anything they typed in their own words are never shared.";
export const UNMATCHED_ACTIVITY = "Activity not matched";
export const PREVIOUS_WEEK_LABEL = "Previous week";
export const NEXT_WEEK_LABEL = "Next week";
export const SHARED_NO_REGIONS = "No region estimates this week.";

// Invitations (grantee side, launch final L3). Calm: an invitation is a question, never a task.
export const INVITATIONS_HEADING = "Invitations";
export const INVITATIONS_INTRO = "Athletes who would like to share with you. Nothing is shared until you accept, and you can decline.";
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
