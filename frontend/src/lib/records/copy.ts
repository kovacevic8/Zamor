/**
 * Every string of the Phase 7b record screens (the athlete page tabs, the record editor, the
 * versions view, the restriction-summary share dialog, "Your record"). Records are written by
 * people, never by AI (P7-D11), and are shown as written; the copy around them stays neutral and
 * follows docs/SAFETY_AND_LANGUAGE.md (no medical claims, no prediction, no advice).
 */
import { APP_NAME } from "@/lib/brand";
import type { RecordStatus, RecordType, SummaryField } from "@/lib/api/types";
import { RECORD_STATUS_LABELS, RECORD_TYPE_LABELS } from "@/lib/labels";

export function recordTypeLabel(type: RecordType): string {
  return RECORD_TYPE_LABELS[type];
}

export function recordStatusLabel(status: RecordStatus): string {
  return RECORD_STATUS_LABELS[status];
}

// --- Athlete page tabs (/shared/[athleteId]) ---------------------------------------------------

export const TABS_LABEL = "Sections";
export const TAB_OVERVIEW = "Overview";
export const TAB_TIMELINE = "Timeline";
export const TAB_HEALTH = "Health & Recovery";
export const TAB_ACCESS = "Team & Access";

export const ACCESS_INTRO =
  "Anything not listed here is not shared with you.";
export const ACCESS_PERSONAL = "Shared with you personally";
export function accessTeamLine(team: string): string {
  return `Shared with you through ${team}`;
}
export function accessUntilLine(date: string): string {
  return `Until ${date}`;
}
export const HEALTH_INTRO = "Only what the athlete chose to share with you.";
export const HEALTH_RECORDS_HEADING = "Health notes";

// --- Timeline and lists ---------------------------------------------------------------------

export const TIMELINE_HEADING = "Timeline";
export const TIMELINE_EMPTY = "No records to show.";
export const SEARCH_LABEL = "Search records";
export const SEARCH_BUTTON = "Search";
export const CLEAR_SEARCH = "Clear";
export const LOAD_MORE = "Show more";
export const RECORDS_FETCH_ERROR = "Couldn't fetch records.";
export const RECORD_FETCH_ERROR = "Couldn't fetch this record.";
export const RECORD_NOT_FOUND_TITLE = "Nothing to show";
export const RECORD_NOT_FOUND_TEXT = "This record isn't available to you.";
export const OPEN_RECORD = "Open";

export function byLine(author: string | null, team: string | null): string {
  const who = author ?? "A deleted account";
  return team ? `By ${who} · ${team}` : `By ${who}`;
}
export function versionLine(version: number): string {
  return `Version ${String(version)}`;
}
export const WRITTEN_BY_PERSON = "Written by a person, shown as written.";

// --- "Your record" (/records) ----------------------------------------------------------------

export const MY_RECORD_TITLE = "Your record";
export const MY_RECORD_INTRO = "Notes about you. You can read every approved one and delete any.";
export const MY_RECORD_LINK = "Your record";

// --- Editor -----------------------------------------------------------------------------------

export const NEW_RECORD_LABEL = "Write a note";
export const EDITOR_HEADING = "New note";
export const REVISE_HEADING = "New version";
export const TYPE_LABEL = "Kind of note";
export const SCOPE_LABEL = "Context";
export const SCOPE_PERSONAL = "Personal (no team)";
export const SCOPE_HINT = "Sets who can read it.";
export const EVENT_DATE_LABEL = "Date";
export const TEXT_LABEL = "Note";
export const TEXT_HINT = "Plain facts. Readable once approved, by people the athlete shares with.";
export const SAVE_DRAFT_LABEL = "Save draft";
export const CANCEL_LABEL = "Cancel";
export const DRAFT_SAVED = "Saved as a draft. Only you can see it until you approve it.";
export const DRAFT_NOTE = "Draft: only you can see this until you approve it.";
export const TEXT_REQUIRED = "Write the note first.";
export const RECORD_SAVE_ERROR = "Couldn't save the note. Please try again.";

export const LINES_LEGEND = "Restriction lines";
export const LINES_HINT =
  "Coaches see only these lines and the dates. For example “No overhead serving until 12 Dec”. No conditions or clinical detail.";
export function lineLabel(index: number): string {
  return `Line ${String(index + 1)}`;
}
export const ADD_LINE = "Add a line";
export const REMOVE_LINE = "Remove";
export const LINES_REQUIRED = "Write at least one line.";
export const EFFECTIVE_FROM_LABEL = "From";
export const ENDS_AT_LABEL = "Until (at most 90 days later)";
export const PERIOD_ERROR = "Choose an end date on or after the start, at most 90 days later.";
export const RECIPIENTS_LEGEND = "Who sees it";
export const RECIPIENTS_HINT = "Only staff the athlete shares restriction summaries with.";
/** A `404` creating a record or reading recipient options: neutral, never a reason (safety review). */
export const NOT_AVAILABLE_FOR_ATHLETE = "This isn't available for this athlete.";
/** The athlete page's timeline when the viewer may read nothing yet (`GET /records` answers `200` with no items). */
export const NOTHING_SHARED_YET = "Nothing shared with you yet.";
export const RECIPIENTS_EMPTY = "No one can receive a summary yet. The athlete decides who.";
export const RECIPIENTS_REQUIRED = "Choose at least one person.";

// --- Actions ----------------------------------------------------------------------------------

export const APPROVE_LABEL = "Approve";
export const REVISE_LABEL = "Write a new version";
export const ARCHIVE_LABEL = "Archive";
export const DELETE_DRAFT_LABEL = "Delete draft";
export const DELETE_RECORD_LABEL = "Delete this record";
export const KEEP_LABEL = "Keep";
export const APPROVED_MESSAGE = "Approved.";
export const ARCHIVED_MESSAGE = "Archived. No one but you and the athlete sees it now.";
export const ARCHIVE_QUESTION = "Archive this record? Staff who could read it stop seeing it at once, and it takes no new versions.";
export const DELETE_DRAFT_QUESTION = "Delete this draft? No one else ever saw it.";
export const DELETE_RECORD_QUESTION =
  "Delete every version of this record, for everyone? The author loses access too. This can't be undone.";
/** P7-D15 / blueprint §12.4: said before the athlete confirms a deletion. */
/** Before the athlete deletes a restriction summary (safety review). */
export const SUMMARY_DELETE_NOTE = "The coaches it was shared with will stop seeing this restriction.";
export const OUTSIDE_COPIES_NOTE = `Copies the author already downloaded or keeps elsewhere are outside ${APP_NAME}.`;
export const RECORD_DELETED = "Record deleted.";
export const ACTION_ERROR = "Couldn't do that. Please try again.";
export const VERSION_CONFLICT = "A newer version exists. Open the latest version and try again.";
export const INVALID_STATE = "This record changed. Open it again to see where it stands.";
export const SUMMARY_PERIOD_PASSED = "This summary's end date has passed. Write a new version with new dates.";

// --- Versions -------------------------------------------------------------------------------

export const VERSIONS_HEADING = "Versions";
export const VERSIONS_NOTE = "Every change is a new version.";
export const LATEST_BADGE = "Latest";
export function approvedLine(by: string | null, date: string): string {
  return `Approved by ${by ?? "a deleted account"} on ${date}`;
}

// --- Restriction-summary share dialog (P7-D5, P7-D11, P7-D14) ---------------------------------

export const SHARE_DIALOG_TITLE = "Check before you share";
/** P7-D11: the author is told recipients see only these lines. */
export const COACHES_SEE_ONLY = "Coaches see only these lines.";
export const SHARE_RECIPIENTS_HEADING = "Who will see it";
export const SHARE_FIELDS_HEADING = "What they will see";
export const SHARE_LINES_HEADING = "The lines";
export function sharePeriodLine(from: string, until: string): string {
  return `From ${from} until ${until}.`;
}
export const NO_CLINICAL_NOTE_LINE = "They never see a clinical note.";
export const NOT_ELIGIBLE_MESSAGE =
  "Someone named here no longer receives restriction summaries from this athlete. Write a new version with the people who still do.";
export const CONFIRM_SHARE_LABEL = "Approve and share";
export const SUMMARY_CHANGED = "Something changed since you opened this. Check it again before you share.";
export const PREVIEW_FETCH_ERROR = "Couldn't fetch who will see it.";

/** One plain line per field in `fields_shown`, in the API's order (the dialog lists exactly these). */
export const FIELD_LABELS: Record<SummaryField, string> = {
  id: "The record's reference number",
  lineage_id: "The reference number shared by its versions",
  version: "The version number",
  is_latest: "Whether this is the latest version",
  record_type: "That it is a restriction summary",
  category: "Its category, restriction summaries",
  status: "Its status",
  athlete_id: "The athlete's reference number",
  athlete_display_name: "The athlete's name",
  team_id: "The team's reference number",
  team_name: "The team's name",
  event_at: "The date it is about",
  author_display_name: "Your name",
  is_author: "That they did not write it",
  approved_by_display_name: "Who approved it",
  approved_at: "When it was approved",
  archived_at: "When it was archived, if it is",
  source: "Its source (written by a person)",
  confidence: "Its confidence value",
  created_at: "When it was written",
  updated_at: "When it last changed",
  lines: "The restriction lines",
  effective_from: "The start date",
  ends_at: "The end date",
};

export const SUMMARIES_RECEIVED_HEADING = "Restriction summaries for you";
export function summaryForLine(athlete: string, from: string, until: string): string {
  return `${athlete} · from ${from} until ${until}`;
}
