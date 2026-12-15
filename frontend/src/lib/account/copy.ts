/**
 * Every string of the Phase 6 "Your data" screens (`/you/data`, `/you/data/delete`) and the
 * landing notice after a deletion, in one place so the safety review and the banned-wording
 * scan see all of it (docs/SAFETY_AND_LANGUAGE.md "Privacy" and "Minors"). Short sentences a
 * 13-year-old can read; deleting is described plainly and never pushed; what is deleted matches
 * docs/API.md "Account (Phase 6)".
 */
import type { ExportFormat } from "@/lib/api/types";

// --- /you entry --------------------------------------------------------------------------------

export const YOUR_DATA_HEADING = "Your data";
/** No "load" substring: /you is checked by the e2e no-load-wording rule ("Download" would trip it). */
export const YOUR_DATA_LINK = "Get a copy of your data or delete your account";

/** The Apple Health line shared by the export and deletion lists (Phase 6 safety review). */
export const IMPORTED_DATA_LINE =
  "Imported from Apple Health, WHOOP or Garmin: workouts, resting heart rate, heart rate variability and sleep.";

// --- /you/data ---------------------------------------------------------------------------------

export const DATA_TITLE = "Your data";
export const BACK_TO_YOU = "Back to You";

export const EXPORT_HEADING = "Download a copy";
export const EXPORT_PRIVACY_LINE = "Zamor keeps no copy of the file. Store it somewhere safe.";
/** The disclosure that holds the full list (trim of 2026-12-03: the list is one tap away, not on the screen). */
export const EXPORT_INCLUDES_LABEL = "What's included";
/**
 * The first line of both lists: what the athlete logged. Phase 7 (AC7.2): matches, tournaments
 * and equipment are tennis records, named only for an athlete whose sports have them
 * (`matches` / `tournaments` / `equipment` capability). The export and the deletion still cover
 * them for everyone (the API never gates on capability).
 */
export function loggedDataLine(capabilities: { matches: boolean; tournaments: boolean; equipment: boolean }): string {
  const parts = [
    "sessions",
    "check-ins",
    "soreness and pain entries",
    capabilities.matches ? "matches" : null,
    capabilities.tournaments ? "tournaments" : null,
    capabilities.equipment ? "equipment" : null,
  ].filter((part): part is string => part !== null);
  return `Everything you've logged: ${parts.join(", ")} and saved phrases.`;
}

/** What the export holds, in plain words (docs/API.md "Account (Phase 6)", GET /account/export). */
export function exportIncludes(capabilities: { matches: boolean; tournaments: boolean; equipment: boolean }): readonly string[] {
  return [loggedDataLine(capabilities), ...EXPORT_INCLUDES.slice(1)];
}

/** The list with every capability on (outside the signed-in shell; the pre-Phase 7 wording). */
export const EXPORT_INCLUDES: readonly string[] = [
  "Everything you've logged: sessions, check-ins, soreness and pain entries, matches, tournaments, equipment and saved phrases.",
  "With each session: your words, notes, corrections and its stored load estimate. Rest days and planned sessions too.",
  IMPORTED_DATA_LINE,
  "Sharing in both directions: who, which categories and until when. Guardian links. Who viewed what.",
  "Team memberships, and records about you or written by you.",
  "Your Ask Zamor setting and when you used it. Never your questions or answers: Zamor doesn't store them.",
  "Not included: your password. Other people appear by display name only.",
];
export const EXPORT_OPTIONS_LABEL = "Choose a format";

export type ExportOption = { format: ExportFormat; title: string; description: string };

/** In the order shown. CSV arrives as a zip with one spreadsheet file per kind of data. */
export const EXPORT_OPTIONS: readonly ExportOption[] = [
  { format: "json", title: "JSON", description: "Complete record, one file" },
  { format: "csv", title: "CSV", description: "Complete record, spreadsheets in a .zip" },
  { format: "pdf", title: "PDF", description: "Summary of the last 12 weeks, not the complete record" },
];

export function exportOption(format: ExportFormat): ExportOption {
  return EXPORT_OPTIONS.find((option) => option.format === format) ?? { format, title: format.toUpperCase(), description: "" };
}

export function exportPreparing(format: ExportFormat): string {
  return `Preparing your ${exportOption(format).title} file…`;
}

export function exportDone(filename: string): string {
  return `Downloaded ${filename}.`;
}

export const EXPORT_ERROR = "Couldn't prepare your download. Please try again.";

/** "about 45 minutes", "about a minute", "a few seconds" for a `Retry-After` in seconds. */
export function waitText(seconds: number): string {
  if (seconds < 60) return "less than a minute";
  const minutes = Math.ceil(seconds / 60);
  if (minutes === 1) return "about a minute";
  if (minutes < 60) return `about ${String(minutes)} minutes`;
  const hours = Math.round(minutes / 60);
  return hours === 1 ? "about an hour" : `about ${String(hours)} hours`;
}

export function exportRateLimited(retryAfter: number | undefined): string {
  const when = retryAfter === undefined ? "Please try again later." : `You can download again in ${waitText(retryAfter)}.`;
  return `You've downloaded several copies in the last hour. ${when}`;
}

export const DELETE_SECTION_HEADING = "Delete your account";
/** Deletion in the app is immediate; backup copies age out on their own schedule (docs/API.md "Account (Phase 6)"). */
export const DELETE_BACKUPS_LINE = "Backup copies are removed within 14 days.";
export const DELETE_SECTION_TEXT = `Deletes your account and everything in it, straight away. It can't be undone. ${DELETE_BACKUPS_LINE}`;
export const DELETE_SECTION_LINK = "Delete my account";

// --- /you/data/delete --------------------------------------------------------------------------

export const DELETE_TITLE = "Delete your account";
export const BACK_TO_DATA = "Back to Your data";
export const DELETE_INTRO = "Deleted straight away and can't be undone:";

/**
 * What is deleted, in plain words (docs/API.md "Account (Phase 6)", POST /account/delete).
 * Deletion is irreversible and covers every record, so this list always names matches, tournaments
 * and equipment: an athlete who used to play tennis still has those rows (safety review, Phase 7).
 */
export function deleteWhatGoes(_capabilities: { matches: boolean; tournaments: boolean; equipment: boolean }): readonly string[] {
  return DELETE_WHAT_GOES;
}

/** The list with every capability on (outside the signed-in shell; the pre-Phase 7 wording). */
export const DELETE_WHAT_GOES: readonly string[] = [
  "Everything you've logged: sessions, check-ins, soreness and pain entries, matches, tournaments, equipment and saved phrases.",
  IMPORTED_DATA_LINE,
  "Your Ask Zamor setting and when you used it.",
  "Sharing in both directions. Everyone loses access straight away.",
  "Guardian links, in both directions.",
  "WHOOP and Garmin connections. Zamor asks each to end its access.",
  "Records about you, every version, whoever wrote them. Drafts you wrote about others.",
  "Team memberships.",
  "Plans you sent that are not answered yet.",
];

export const DELETE_WHAT_STAYS =
  "Stays, without your name: plans already accepted or declined, approved notes you wrote on other athletes' records, and organizations and teams you created. Sharing you approved as a guardian waits for a new approval.";

export const EXPORT_FIRST_LINK = "Download your data first";

export const MINOR_LINE = "If you're under 18, you might want to talk to a parent or guardian first.";

export const PASSWORD_LABEL = "Your password";
export const PASSWORD_REQUIRED = "Enter your password.";
export const PASSWORD_INCORRECT = "Password is incorrect.";

/** The exact word the API expects in `confirm` (case-sensitive). */
export const CONFIRM_WORD = "DELETE";
export const CONFIRM_LABEL = `Type ${CONFIRM_WORD} to confirm`;

export const CONTINUE_LABEL = "Continue";

export const FINAL_HEADING = "Delete your account now?";
export const FINAL_TEXT = `Everything is deleted straight away. You can't get it back. ${DELETE_BACKUPS_LINE}`;
export const FINAL_CONFIRM_LABEL = "Yes, delete my account";
export const FINAL_BACK_LABEL = "No, go back";

export const DELETING_STATUS = "Deleting your account…";
export const DELETE_ERROR = "Couldn't delete your account. Nothing was deleted. Please try again.";
export const DELETE_CHECK_DETAILS = "Some of the details need a second look. Nothing was deleted.";

export function deleteRateLimited(retryAfter: number | undefined): string {
  const when = retryAfter === undefined ? "Please try again later." : `You can try again in ${waitText(retryAfter)}.`;
  return `Too many password tries. Nothing was deleted. ${when}`;
}

// --- Landing page after a deletion -------------------------------------------------------------

/** The query flag the delete flow adds to `/`. */
export const ACCOUNT_DELETED_PARAM = "account";
export const ACCOUNT_DELETED_VALUE = "deleted";
export const ACCOUNT_DELETED_PATH = `/?${ACCOUNT_DELETED_PARAM}=${ACCOUNT_DELETED_VALUE}`;
export const ACCOUNT_DELETED_MESSAGE = "Your account has been deleted.";
