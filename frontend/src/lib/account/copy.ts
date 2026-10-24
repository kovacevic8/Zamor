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
export const IMPORTED_DATA_LINE = "Data you imported from Apple Health: workouts, heart rate, heart rate variability and sleep.";

// --- /you/data ---------------------------------------------------------------------------------

export const DATA_TITLE = "Your data";
export const BACK_TO_YOU = "Back to You";
export const DATA_INTRO = "Download a copy of everything you've logged, or delete your account.";

export const EXPORT_HEADING = "Download a copy";
export const EXPORT_PRIVACY_LINE = "Your export includes everything you've logged. Keep the file somewhere safe.";
export const EXPORT_INCLUDES_LABEL = "What's in your export";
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
  IMPORTED_DATA_LINE,
  "Your Ask Zamor setting, and when you used it. Never your questions or answers, because Zamor doesn't store them.",
];
export const EXPORT_OPTIONS_LABEL = "Choose a format";

export type ExportOption = { format: ExportFormat; title: string; description: string };

/** In the order shown. CSV arrives as a zip with one spreadsheet file per kind of data. */
export const EXPORT_OPTIONS: readonly ExportOption[] = [
  { format: "json", title: "JSON", description: "Everything, for other apps" },
  { format: "csv", title: "CSV", description: "Spreadsheets" },
  { format: "pdf", title: "PDF", description: "A readable summary" },
];

export const EXPORT_CSV_NOTE = "CSV comes as a .zip file with one spreadsheet for each kind of data.";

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
export const DELETE_SECTION_TEXT = `This deletes your account and everything you've logged, straight away. It can't be undone. ${DELETE_BACKUPS_LINE}`;
export const DELETE_SECTION_LINK = "Delete my account";

// --- /you/data/delete --------------------------------------------------------------------------

export const DELETE_TITLE = "Delete your account";
export const BACK_TO_DATA = "Back to Your data";
export const DELETE_INTRO = "Deleting your account happens straight away and can't be undone. This is what goes:";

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
  "Your Ask Zamor setting and the record of when you used it.",
  "Your sharing. Anyone who could see your data loses access straight away, and sharing other people set up with you ends.",
  "Guardian links, both ones with your guardian and ones where you are a guardian.",
  "Plans you sent to other athletes that they haven't answered yet.",
];

export const DELETE_WHAT_STAYS =
  "Plans someone already accepted or declined stay with them, without your name. If you approved sharing as a guardian, that sharing waits for a new approval.";

export const EXPORT_FIRST_TEXT = "Want a copy first? Download your data before you delete anything.";
export const EXPORT_FIRST_LINK = "Download your data first";

export const MINOR_LINE = "If you're under 18, you might want to talk to a parent or guardian first.";

export const PASSWORD_LABEL = "Your password";
export const PASSWORD_HINT = "We ask so we know it's really you.";
export const PASSWORD_REQUIRED = "Enter your password.";
export const PASSWORD_INCORRECT = "Password is incorrect.";

/** The exact word the API expects in `confirm` (case-sensitive). */
export const CONFIRM_WORD = "DELETE";
export const CONFIRM_LABEL = `Type ${CONFIRM_WORD} to confirm`;
export const CONFIRM_HINT = `In capital letters, exactly as shown: ${CONFIRM_WORD}`;

export const CONTINUE_LABEL = "Continue";

export const FINAL_HEADING = "Delete your account now?";
export const FINAL_TEXT = `Your account and everything in it will be deleted straight away. You can't get it back. ${DELETE_BACKUPS_LINE}`;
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
