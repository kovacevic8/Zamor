/**
 * Every string of the Phase 5 planning screens (athlete plans, the coach area, the weekly
 * overview, planned vs logged and the guardian's copy of proposals), in one place for the safety
 * review and the banned-wording scan (docs/SAFETY_AND_LANGUAGE.md, docs/LOAD_MODEL.md section 10).
 * A proposal is a planned session, never a message; a comparison describes a difference, never a
 * judgement ("missed", "failed", "exceeded" are not used); the overview describes, never warns.
 */
import type { GroupRecipientOut, PlanStatus, PlannedSessionOut, ProposalTitle } from "@/lib/api/types";
import { PLAN_STATUS_LABELS } from "@/lib/labels";
import { resolveLocale } from "@/lib/locale";

/** API limit for a plan title (characters after trimming). */
export const PLAN_TITLE_MAX = 60;

// --- Athlete: /plans -------------------------------------------------------------------------

export const PLANS_TITLE = "Plans";
export const PLANS_INTRO =
  "Sessions planned ahead: your own, and any a coach proposed to you. Nothing goes into your log until you accept it.";
export const MINOR_GUARDIAN_SEES_PROPOSALS = "Your guardian can see proposals sent to you.";
export const PROPOSALS_HEADING = "Proposed to you";
export const NO_PROPOSALS = "No open proposals.";
export const YOUR_PLANS_HEADING = "Your plans";
export const YOUR_PLANS_RANGE_NOTE = "From 30 days ago to 60 days ahead.";
export const NO_PLANS = "Nothing planned in this period.";
export const PLAN_A_SESSION = "Plan a session";
export const PLANS_FETCH_ERROR = "Couldn't fetch your plans. Please try again.";
export const PROPOSALS_FETCH_ERROR = "Couldn't fetch proposals. Please try again.";
export const PLAN_ACTION_ERROR = "Couldn't save that. Please try again.";
export const PLANS_LINK_LABEL = "Plans";

export const ACCEPT_LABEL = "Accept";
export const ACCEPT_AS_PLANNED_LABEL = "Accept as planned";
export const DECLINE_LABEL = "Decline";
export const KEEP_OPEN_LABEL = "Keep it open";
export const LOG_WITH_CHANGES_LABEL = "Log with changes";
export const LOG_AS_PLANNED_LABEL = "Log as planned";
export const DROP_PLAN_LABEL = "Drop plan";
export const KEEP_PLAN_LABEL = "Keep plan";
export const OPEN_LOGGED_SESSION = "Open the logged session";
export const LOGGED_NOTICE = "Logged. It's in your history with its estimated load.";
export const DECLINE_QUESTION = "Decline this proposal? It stays listed as declined.";
export const DROP_QUESTION = "Drop this plan? It stays listed as dropped.";

/** "3 proposed to you" on the Today link; nothing at 0. */
export function openProposalsLabel(count: number): string {
  return `${String(count)} proposed to you`;
}

export function proposedByLine(name: string | null | undefined): string {
  return name ? `Proposed by ${name}` : "Proposed by an account that no longer exists";
}

export const OWN_PLAN_LINE = "Your own plan";

/** Own plans read as plans ("Planned", "Logged", "Dropped"); proposals as answers. */
const OWN_STATUS_LABELS: Record<PlanStatus, string> = {
  proposed: "Planned",
  accepted: "Logged",
  declined: "Dropped",
  withdrawn: "Withdrawn",
};

export function planStatusText(plan: Pick<PlannedSessionOut, "status" | "is_own">): string {
  if (plan.is_own) return OWN_STATUS_LABELS[plan.status];
  if (plan.status === "withdrawn") return "Withdrawn by the coach";
  return PLAN_STATUS_LABELS[plan.status];
}

// --- Plan builder (own plans and group proposals) --------------------------------------------

export const PLAN_FORM_HEADING = "Plan a session";
export const GROUP_FORM_HEADING = "Propose a group session";
export const PLAN_TITLE_LABEL = "Title";
/**
 * The title hint's example. Phase 7 (AC7.2): "Serve block" is a tennis example, shown only with
 * the `serve_counts` capability; everyone else reads a sport-neutral one.
 */
export function planTitleHint(serveCounts: boolean): string {
  return `Up to 60 characters, for example “${serveCounts ? "Serve block" : "Tuesday intervals"}”.`;
}
/** The hint outside the signed-in shell (every capability on, the pre-Phase 7 wording). */
export const PLAN_TITLE_HINT = planTitleHint(true);
export const PROPOSAL_TITLE_LABEL = "Title";
export const GROUP_TITLE_HINT = "Pick the one that fits best. Proposals use these titles only, so no other text is sent with the plan.";
export const PROPOSAL_TITLE_ERROR = "Choose a title.";

/**
 * The fixed proposal titles (`GroupPlanCreate.title`, OpenAPI enum `ProposalTitle`), in the
 * API's order. `satisfies` makes a backend change (a title added or removed) a type error.
 */
const PROPOSAL_TITLE_KEYS = {
  "Match preparation": true,
  "Technique session": true,
  "Serve practice": true,
  "Footwork and movement": true,
  "Fitness session": true,
  "Strength session": true,
  "Recovery session": true,
  "Mixed session": true,
  "Practice match": true,
  "Tournament week": true,
} as const satisfies Record<ProposalTitle, true>;

export const PROPOSAL_TITLES: readonly ProposalTitle[] = Object.keys(PROPOSAL_TITLE_KEYS) as ProposalTitle[];

export function isProposalTitle(value: string): value is ProposalTitle {
  return Object.hasOwn(PROPOSAL_TITLE_KEYS, value);
}
export const PLAN_DATE_LABEL = "Planned date";
export const PLAN_DESCRIBE_LABEL = "Describe the session";
export const PLAN_DESCRIBE_HINT =
  "In your own words, like a log. You check the activities next. Only the activities, durations and efforts are kept with the plan, not these words.";
export const BUILD_PLAN_LABEL = "Build the plan";
export const PLAN_REVIEW_TITLE = "Check the plan";
export const PLAN_REVIEW_INTRO =
  "Edit anything. Notes and the parser's assumptions are not kept with a plan; activity names become the matched activity's name.";
export const SAVE_PLAN_LABEL = "Save plan";
export const BACK_TO_PLAN_DETAILS = "Back to the title and description";
export const TITLE_REQUIRED_ERROR = "Add a title (up to 60 characters).";
export const PLAN_DATE_ERROR = "Choose the planned date.";
export const DESCRIBE_ERROR = "Describe the session so it can be turned into activities.";
export const PLAN_SAVED_NOTICE = "Plan saved.";
/**
 * `422 invalid_plan`: the title did not pass the wording check. Phase 7: the example is a tennis
 * one only with the `serve_counts` capability.
 */
export function invalidPlanMessage(serveCounts: boolean): string {
  return `That title can't be used. Name the session in plain, neutral words, for example “${serveCounts ? "Tuesday serve block" : "Tuesday intervals"}”.`;
}
/** The message outside the signed-in shell (every capability on, the pre-Phase 7 wording). */
export const INVALID_PLAN_MESSAGE = invalidPlanMessage(true);
export const PLAN_SAVE_ERROR = "Couldn't save the plan. Please try again.";
export const PLAN_PARSE_ERROR = "We couldn't turn that into activities. Add a little more detail (what, for how long) and try again.";

export function titleCounter(length: number): string {
  return `${String(length)}/${String(PLAN_TITLE_MAX)}`;
}

/** Characters as the API counts them (code points, after trimming). */
export function titleLength(title: string): number {
  return [...title.trim()].length;
}

export function validatePlanTitle(title: string): string | undefined {
  const length = titleLength(title);
  return length === 0 || length > PLAN_TITLE_MAX ? TITLE_REQUIRED_ERROR : undefined;
}

// --- Accepting with adjustments --------------------------------------------------------------

export const ACCEPT_REVIEW_TITLE = "Accept this plan";
export const LOG_PLAN_REVIEW_TITLE = "Log this plan";
export const ACCEPT_REVIEW_INTRO =
  "Adjust anything to match what you did. It is saved to your own log as your session, with its estimated load.";
export const ACCEPT_AND_LOG_LABEL = "Accept and log";
export const LOG_PLAN_LABEL = "Log session";
export const BACK_TO_PLANS = "Back to plans";
/** `409 invalid_plan_state`, as the API words it. */
export const PLAN_ALREADY_ANSWERED = "This planned session has already been answered or withdrawn.";
/** 404 on answer: the plan is gone or the proposer no longer has access. */
export const PLAN_GONE = "This plan is no longer available. It may have been withdrawn, or the coach no longer has access.";

// --- Planned vs logged (docs/LOAD_MODEL.md section 10.2) -------------------------------------

export const PVA_HEADING = "Planned vs logged";
export const PVA_INTRO = "Both sides are estimates from the same model. This describes the difference; it is not a score.";
export const PVA_PLANNED_LABEL = "Planned session load";
export const PVA_LOGGED_LABEL = "Logged session load";
export const PVA_REGIONS_HEADING = "Top regions, planned and logged";
export const PVA_PLANNED_WORD = "Planned";
export const PVA_LOGGED_WORD = "Logged";
export const PVA_NO_SESSION_LOAD =
  "No session-load comparison: the plan or the logged session has no duration and session RPE.";
export const PVA_NO_REGIONS = "No region estimates on either side.";
export const PVA_STALE_NOTE =
  "The logged estimate uses an older model version, so the two sides are not yet like for like. Recomputing the session's estimate updates it.";
export const PVA_NOT_IN_PLAN = "Not in the plan";
export const PVA_NONE_LOGGED = "No estimated exposure logged";
export const PVA_FETCH_ERROR = "Couldn't fetch the comparison. Please try again.";
export const PVA_NOT_AVAILABLE =
  "Nothing to show. The athlete may have stopped sharing Load with you, or the session was deleted.";
export const PVA_SHOW_MORE = "Show all regions";
export const PVA_SHOW_FEWER = "Show fewer regions";

function roundedTo5(pct: number): string {
  const rounded = Math.round(Math.abs(pct) / 5) * 5;
  return new Intl.NumberFormat(resolveLocale(undefined), { maximumFractionDigits: 0 }).format(rounded);
}

/**
 * "estimated about 20% more than planned" (rounded to 5 so the wording claims no false
 * precision), "about the same as planned" under 5%, null when there is nothing to compare.
 */
export function describePlanChange(pct: number | null | undefined): string | null {
  if (pct === null || pct === undefined || !Number.isFinite(pct)) return null;
  if (Math.abs(pct) < 5) return "Estimated about the same as planned";
  return `Estimated about ${roundedTo5(pct)}% ${pct > 0 ? "more" : "less"} than planned`;
}

/** A region's line: the change, or why there is none. */
export function describeRegionChange(region: { planned: number; actual: number; change_pct?: number | null }): string {
  if (region.planned === 0) return PVA_NOT_IN_PLAN;
  if (region.actual === 0) return PVA_NONE_LOGGED;
  return describePlanChange(region.change_pct) ?? PVA_NOT_IN_PLAN;
}

// --- Coach area: /coach ----------------------------------------------------------------------

export const COACH_TITLE = "Coach";
export const COACH_INTRO =
  "Propose planned sessions to athletes who share their training with you, and read a weekly overview of changes in estimated load. Each athlete decides whether to accept. There are no messages.";
export const COACH_LINK_LABEL = "Coach: proposals and weekly overview";
export const CHOOSE_ATHLETES_LABEL = "Athletes";
export const CHOOSE_ATHLETES_HINT =
  "Only athletes who share Training with you as their coach or S&C coach are listed. Each one sees only their own copy.";
export const NO_ELIGIBLE_ATHLETES = "No athlete shares Training with you as their coach or S&C coach right now.";
export const ATHLETES_ERROR = "Choose at least one athlete.";
export const MINOR_PROPOSAL_NOTE = "A proposal to an athlete under 18 is also visible to their guardian.";
export const GROUPS_HEADING = "Your proposals";
export const NO_GROUPS = "No proposals yet.";
export const GROUPS_FETCH_ERROR = "Couldn't fetch your proposals. Please try again.";
export const NO_LONGER_SHARED = "No longer shared";
export const WITHDRAW_LABEL = "Withdraw";
export const KEEP_PROPOSAL_LABEL = "Keep it";
export const WITHDRAW_QUESTION =
  "Withdraw this proposal? Unanswered copies close; sessions athletes already accepted stay in their logs.";
export const WITHDRAWN_NOTE = "Withdrawn";
export const PROPOSAL_SENT_NOTICE = "Proposed. Each athlete decides whether to accept.";
export const COMPARE_LABEL = "Planned vs logged";
export const HIDE_COMPARE_LABEL = "Hide planned vs logged";
export const ELIGIBLE_ATHLETES_ERROR = "Couldn't fetch the athletes who share with you. Please try again.";
/** A 404 on propose: one of the athletes no longer shares training with the caller as coach. */
export const PROPOSE_NOT_FOUND =
  "One of these athletes no longer shares Training with you as their coach, so nothing was proposed. Refresh the list and try again.";

export function proposeLabel(count: number): string {
  return count === 1 ? "Propose to 1 athlete" : `Propose to ${String(count)} athletes`;
}

const RECIPIENT_STATUS_LABELS: Record<PlanStatus, string> = {
  proposed: "Not answered yet",
  accepted: "Accepted",
  declined: "Declined",
  withdrawn: "Withdrawn",
};

/** A recipient's status in words; null (no longer shared) has no status to show. */
export function recipientStatusText(recipient: Pick<GroupRecipientOut, "status">): string {
  return recipient.status ? RECIPIENT_STATUS_LABELS[recipient.status] : NO_LONGER_SHARED;
}

// --- Weekly overview: /coach/digest (docs/LOAD_MODEL.md section 10.3) -------------------------

export const DIGEST_TITLE = "Weekly overview";
export const DIGEST_INTRO =
  "Changes in estimated load for athletes who chose to be included in this overview and share Load with you, each compared with their own history. For athletes under 18, their guardian approved it too.";
export const DIGEST_NOT_WARNINGS = "These are descriptions to review, not warnings.";
export const DIGEST_ORDER_NOTE = "Listed in a fixed order, not ranked.";
export const DIGEST_EMPTY_TITLE = "Nothing to list for this week.";
export const DIGEST_EMPTY_DESCRIPTION =
  "No included athlete had a change beyond the cut-off this week, or no athlete has chosen to be included.";
export const DIGEST_FETCH_ERROR = "Couldn't fetch the weekly overview. Please try again.";
export const DIGEST_LINK_LABEL = "Weekly overview";
export const BACK_TO_COACH = "Back to Coach";

export function digestThresholdNote(threshold: number): string {
  return `Lists changes larger than ${String(Math.round(threshold))}% against each athlete's own history. The cut-off only keeps the list short.`;
}

// --- Guardian: proposals sent to a linked minor ----------------------------------------------

export function proposalsSentTo(name: string): string {
  return `Proposals sent to ${name}`;
}

export const GUARDIAN_PROPOSALS_INTRO = "Every planned session proposed to them, copied to you. Read only.";
export const NO_GUARDIAN_PROPOSALS = "No proposals sent yet.";
export const GUARDIAN_PROPOSALS_ERROR = "Couldn't fetch the proposals. Please try again.";
