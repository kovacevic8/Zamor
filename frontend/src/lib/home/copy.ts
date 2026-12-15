/** Copy of the supporter home (`/home`, Phase 7b ROADMAP item 7). */
export const HOME_TITLE = "Home";
export function homeGreeting(name: string): string {
  return `Hi, ${name}`;
}
export const HOME_INTRO = "You see only what each athlete chooses to share.";
export const MY_ATHLETES_HEADING = "Your athletes";
export const MY_ATHLETES_EMPTY = "No one shares with you yet.";
/** Added for a parent / guardian account with no athletes yet: the link comes before any sharing. */
export const GUARDIAN_FIRST_STEP = "Under 18? Link as their guardian first, under “Your linked athletes”.";
export const MY_TEAMS_LINK = "All teams";
export const HOME_TEAMS_HEADING = "Your teams";
export const HOME_TEAMS_EMPTY = "No teams yet.";
export const HOME_INVITATIONS_HEADING = "Waiting for you";
export function teamInvitationsWaiting(count: number): string {
  return count === 1 ? "1 team invitation waiting" : `${String(count)} team invitations waiting`;
}
export const WEEKLY_OVERVIEW_HEADING = "Weekly overview";
export const WEEKLY_OVERVIEW_LINK = "Open the weekly overview";
export const GUARDIAN_LINK = "Your linked athletes";
export const OWN_LOG_HEADING = "Your own training";
export const OWN_LOG_LINK = "Open your log";
export const SUMMARIES_FOR_YOU = "Restriction summaries for you";
