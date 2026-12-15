/**
 * Copy for the illness notes on the Recovery screen (docs/API.md "Illness notes"). A note is the
 * symptoms the athlete ticked on one day, whether they trained, and an optional private note:
 * symptoms only, never a cause. The symptom and training labels and the guidance sentence with
 * its reasons come from the API and are rendered as sent; nothing here words them. Owner-only:
 * no grant shows a note to anyone else.
 */
import { dayMonthShort, dayShort } from "@/lib/load/week";

export const ILLNESS_HEADING = "Illness notes";
export const ILLNESS_PRIVATE_LINE = "Only you can see these.";
export const ADD_ILLNESS_LABEL = "Add an illness note";

/** How far back the list and the marks on the 28-day lines go (the recovery window). */
export const ILLNESS_DAYS = 28;
export const NO_ILLNESS_NOTES = "No illness notes in the last 28 days.";
export const ILLNESS_LIST_LABEL = "Illness notes, last 28 days";

export const ILLNESS_SHEET_TITLE = "Illness note";
export const ILLNESS_DATE_LABEL = "Date";
export const ILLNESS_SYMPTOMS_LABEL = "Symptoms";
export const ILLNESS_SYMPTOMS_HINT = "Tick all that apply.";
export const ILLNESS_TRAINED_LABEL = "Did you train?";
export const ILLNESS_NOTE_LABEL = "Note";
export const ILLNESS_NOTE_MAX_CHARS = 500;
export const ILLNESS_SAVE_LABEL = "Save";
export const ILLNESS_INCOMPLETE_MESSAGE = "Tick at least one symptom and say whether you trained.";
export const ILLNESS_DATE_MESSAGE = "Choose a date up to today.";

export const EDIT_ILLNESS_LABEL = "Edit";
export const DELETE_ILLNESS_LABEL = "Delete";
/** Accessible names of a row's buttons: "Edit illness note for Mon 5 Oct". */
export function editIllnessLabel(date: string): string {
  return `Edit illness note for ${dayShort(date)}`;
}
export function deleteIllnessLabel(date: string): string {
  return `Delete illness note for ${dayShort(date)}`;
}

export const ILLNESS_SAVED = "Illness note saved.";
export const ILLNESS_DELETED = "Illness note deleted.";

export const ILLNESS_FETCH_ERROR = "Couldn't fetch your illness notes. Please try again.";
export const ILLNESS_OPTIONS_ERROR = "Couldn't fetch the illness note form. Please try again.";
export const ILLNESS_SAVE_ERROR = "Couldn't save that note. Please try again.";
export const ILLNESS_DELETE_ERROR = "Couldn't delete that note. Please try again.";

/** Dates are listed one by one up to this many; past it the line gives the first and last day. */
const LISTED_DAYS = 5;

/**
 * The text beside the marks on a 28-day line, so the marks are never the only cue:
 * "Illness note on 1 day: 5 Oct", "Illness note on 2 days: 5 Oct, 6 Oct",
 * "Illness note on 9 days between 1 Oct and 11 Oct". Null without dates. `dates` oldest first.
 */
export function illnessDaysLine(dates: readonly string[]): string | null {
  const first = dates[0];
  const last = dates[dates.length - 1];
  if (first === undefined || last === undefined) return null;
  const count = `Illness note on ${String(dates.length)} ${dates.length === 1 ? "day" : "days"}`;
  if (dates.length > LISTED_DAYS) return `${count} between ${dayMonthShort(first)} and ${dayMonthShort(last)}`;
  return `${count}: ${dates.map((date) => dayMonthShort(date)).join(", ")}`;
}
