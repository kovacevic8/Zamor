/**
 * Every string of the athlete's two private record types on `/records` (2026-12-04,
 * docs/research/medical-biomechanics-review.md section 4.8; docs/API.md "Health problems",
 * "Measurements"). Rules (docs/SAFETY_AND_LANGUAGE.md "Other health-log rules"):
 * - A health problem has no field for a cause or a condition name, and no copy here invites one.
 * - A measurement is shown as entered: no threshold, band, colour, verdict or side comparison.
 * - Both are owner-only; the copy says so in one line.
 */
import { APP_NAME } from "@/lib/brand";
import type { DaysMissedBand } from "@/lib/api/types";
import { parseIsoDate } from "@/lib/format";
import { resolveLocale } from "@/lib/locale";

/** `2026-11-02` -> `2 Nov 2026`. Falls back to the raw string. */
export function recordDate(iso: string, locale?: string): string {
  const date = parseIsoDate(iso);
  if (!date) return iso;
  return new Intl.DateTimeFormat(resolveLocale(locale), { day: "numeric", month: "short", year: "numeric" }).format(date);
}

// --- Shared by both sections ------------------------------------------------------------------

export const SAVE_LABEL = "Save";
export const CANCEL_LABEL = "Cancel";
export const EDIT_LABEL = "Edit";
export const DELETE_LABEL = "Delete";
export const KEEP_LABEL = "Keep";
export const NOTE_LABEL = "Private note";
export const NOT_SAID = "Not said";
export const SAVED_MESSAGE = "Saved.";
export const DELETED_MESSAGE = "Deleted.";
export const SAVE_ERROR = "Couldn't save. Please try again.";
export const DELETE_ERROR = "Couldn't delete. Please try again.";
export const DATE_REQUIRED = "Enter a date.";
export const DATE_IN_FUTURE = "The date can't be after today.";
export const NOTE_TOO_LONG = "Keep the note to 500 characters.";

/** Shown to an athlete under 18 in place of the staff-notes timeline on `/records`. */
export const STAFF_NOTES_ADULTS_ONLY = "Notes written by coaches and staff are for people aged 18 or over.";

// --- Health problems ---------------------------------------------------------------------------

export const PROBLEMS_HEADING = "Health problems";
/** The one line under the heading: private, and no cause or name is recorded here. */
export const PROBLEMS_PRIVATE_NOTE = `Only you see these. ${APP_NAME} records what you noticed, not what caused it; that belongs in a clinician's own note.`;
export const PROBLEMS_EMPTY = "Nothing recorded.";
export const PROBLEMS_FETCH_ERROR = "Couldn't fetch your health problems.";
export const ADD_PROBLEM_LABEL = "Add a health problem";
export const NEW_PROBLEM_HEADING = "New health problem";
export const EDIT_PROBLEM_HEADING = "Edit health problem";
export const DELETE_PROBLEM_QUESTION = "Delete this record?";

export const ONSET_LABEL = "When it started";
export const AREA_LABEL = "Body area";
export const AREA_PLACEHOLDER = "Choose an area";
export const AREA_REQUIRED = "Choose a body area.";
export const SIDE_LABEL = "Side";
export const SUDDEN_LABEL = "Did it start with a specific moment?";
export const SUDDEN_YES = "Yes";
export const SUDDEN_NO = "No";
export const DAYS_MISSED_LABEL = "Days of training or competition missed";
export const DAYS_MISSED_ERROR = "Enter a whole number from 0 to 3650.";
export const END_DATE_LABEL = "When it ended";
export const END_DATE_HINT = "Leave empty while it is still going.";
export const END_BEFORE_START = "The end date can't be before the start.";
export const STILL_GOING = "Still going";

/** The standard bands for days missed, in words. */
export const DAYS_MISSED_BAND_WORDS: Record<DaysMissedBand, string> = {
  none: "none",
  "1-7": "1 to 7 days",
  "8-28": "8 to 28 days",
  "over-28": "more than 28 days",
};

/** "5 days missed (1 to 7 days)", "1 day missed (1 to 7 days)", "No days missed". */
export function daysMissedLine(days: number, band: DaysMissedBand): string {
  if (band === "none") return "No days missed";
  return `${String(days)} ${days === 1 ? "day" : "days"} missed (${DAYS_MISSED_BAND_WORDS[band]})`;
}

/** "since 2 Nov 2026" while it is going; "2 Nov 2026 to 20 Nov 2026" once it has an end date. */
export function problemPeriod(onset: string, end: string | null): string {
  return end ? `${recordDate(onset)} to ${recordDate(end)}` : `since ${recordDate(onset)}`;
}

export function suddenOnsetWords(sudden: boolean | null): string | null {
  if (sudden === null) return null;
  return sudden ? "started with a specific moment" : "no specific moment";
}

/**
 * One plain-text row: "Knee · left · since 2 Nov 2026 · Still going · 5 days missed (1 to 7 days)".
 * `sideLabel` is the server's label for the side ("Left", "Both sides"), or null when not said.
 */
export function problemLine(item: {
  area_name: string;
  onset_date: string;
  end_date: string | null;
  sudden_onset: boolean | null;
  days_missed: number;
  days_missed_band: DaysMissedBand;
}, sideLabel: string | null): string {
  return [
    item.area_name,
    sideLabel ? sideLabel.toLowerCase() : null,
    problemPeriod(item.onset_date, item.end_date),
    item.end_date ? null : STILL_GOING,
    suddenOnsetWords(item.sudden_onset),
    daysMissedLine(item.days_missed, item.days_missed_band),
  ]
    .filter((part): part is string => part !== null)
    .join(" · ");
}

export function editProblemName(areaName: string, onset: string): string {
  return `${EDIT_LABEL}: ${areaName}, ${recordDate(onset)}`;
}
export function deleteProblemName(areaName: string, onset: string): string {
  return `${DELETE_LABEL}: ${areaName}, ${recordDate(onset)}`;
}

// --- Measurements ------------------------------------------------------------------------------

export const MEASUREMENTS_HEADING = "Measurements";
export const MEASUREMENTS_NOTE = "Taken by a professional, shown as you entered them. Only you see these.";
export const MEASUREMENTS_EMPTY = "Nothing recorded.";
export const MEASUREMENTS_FETCH_ERROR = "Couldn't fetch your measurements.";
export const ADD_MEASUREMENT_LABEL = "Add a measurement";
export const NEW_MEASUREMENT_HEADING = "New measurement";
export const EDIT_MEASUREMENT_HEADING = "Edit measurement";
export const DELETE_MEASUREMENT_QUESTION = "Delete this measurement?";

export const MEASURED_ON_LABEL = "Date";
export const MEASURED_BY_LABEL = "Measured by";
export const KIND_LABEL = "Kind";
export const LEFT_LABEL = "Left";
export const RIGHT_LABEL = "Right";
export const VALUES_LEGEND = "Values";
export const VALUES_HINT = "Enter one side or both.";
export const UNIT_LABEL = "Unit";
export const VALUE_REQUIRED = "Enter a left or a right value.";
export const VALUE_INVALID = "Enter a number.";
export const UNIT_REQUIRED = "Enter the unit, up to 16 characters.";
export const MEASURED_BY_TOO_LONG = "Keep this to 80 characters.";
export const SIDE_NOT_ENTERED = "not entered";

/** A value as entered: 62 -> "62", 62.5 -> "62.5". */
export function plainValue(value: number): string {
  return String(value);
}

/** "Left 62 deg · Right 48 deg"; a side without a value reads "not entered". */
export function sidesLine(left: number | null, right: number | null, unit: string): string {
  const side = (label: string, value: number | null) => `${label} ${value === null ? SIDE_NOT_ENTERED : `${plainValue(value)} ${unit}`}`;
  return `${side(LEFT_LABEL, left)} · ${side(RIGHT_LABEL, right)}`;
}

/** "2 Oct 2026 · Club physio", or the date alone. */
export function measuredLine(date: string, measuredBy: string | null): string {
  return measuredBy ? `${recordDate(date)} · ${measuredBy}` : recordDate(date);
}

export function editMeasurementName(kindLabel: string, date: string): string {
  return `${EDIT_LABEL}: ${kindLabel}, ${recordDate(date)}`;
}
export function deleteMeasurementName(kindLabel: string, date: string): string {
  return `${DELETE_LABEL}: ${kindLabel}, ${recordDate(date)}`;
}
