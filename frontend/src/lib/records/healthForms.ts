/**
 * Form state, validation and request bodies for the athlete's two private record types
 * (docs/API.md "Health problems", "Measurements"). Pure, so the rules are unit-tested without
 * rendering. The limits mirror `backend/app/schemas/health_records.py`; the API decides.
 *
 * Nothing here compares a left value with a right one or reads a value against any number: a
 * measurement is stored and shown as entered.
 */
import type { HealthProblemIn, HealthProblemOut, HealthProblemSide, MeasurementIn, MeasurementKind, MeasurementKindOut, MeasurementOut } from "@/lib/api/types";
import { isIsoDate } from "@/lib/load/week";
import {
  AREA_REQUIRED,
  DATE_IN_FUTURE,
  DATE_REQUIRED,
  DAYS_MISSED_ERROR,
  END_BEFORE_START,
  MEASURED_BY_TOO_LONG,
  NOTE_TOO_LONG,
  UNIT_REQUIRED,
  VALUE_INVALID,
  VALUE_REQUIRED,
} from "./healthCopy";

export const MAX_DAYS_MISSED = 3650;
export const NOTE_MAX = 500;
export const MEASURED_BY_MAX = 80;
export const UNIT_MAX = 16;
export const VALUE_MIN = -1000;
export const VALUE_MAX = 100000;

// --- Health problems ---------------------------------------------------------------------------

/** "yes" / "no" / "unknown" (not said) for `sudden_onset` true / false / null. */
export type SuddenChoice = "yes" | "no" | "unknown";

export type ProblemForm = {
  onsetDate: string;
  area: string;
  /** "" = not said. */
  side: HealthProblemSide | "";
  sudden: SuddenChoice;
  daysMissed: string;
  /** "" = still going. */
  endDate: string;
  note: string;
};

export type ProblemFormErrors = Partial<Record<"onsetDate" | "area" | "daysMissed" | "endDate" | "note", string>>;

export const PROBLEM_FIELD_ORDER = ["onsetDate", "area", "daysMissed", "endDate", "note"] as const;

export function emptyProblemForm(today: string): ProblemForm {
  return { onsetDate: today, area: "", side: "", sudden: "unknown", daysMissed: "0", endDate: "", note: "" };
}

export function problemFormFrom(item: HealthProblemOut): ProblemForm {
  return {
    onsetDate: item.onset_date,
    area: item.area,
    side: item.side ?? "",
    sudden: item.sudden_onset === null ? "unknown" : item.sudden_onset ? "yes" : "no",
    daysMissed: String(item.days_missed),
    endDate: item.end_date ?? "",
    note: item.note ?? "",
  };
}

/** A whole number 0..3650; an empty field counts as 0 (the API's default). Null when invalid. */
export function parseDaysMissed(raw: string): number | null {
  const text = raw.trim();
  if (text === "") return 0;
  if (!/^\d{1,4}$/.test(text)) return null;
  const days = Number(text);
  return days <= MAX_DAYS_MISSED ? days : null;
}

/** `today` is the device's date; "" (not hydrated yet) skips the not-after-today checks. */
export function validateProblemForm(form: ProblemForm, today: string): ProblemFormErrors {
  const errors: ProblemFormErrors = {};
  if (!isIsoDate(form.onsetDate)) errors.onsetDate = DATE_REQUIRED;
  else if (today && form.onsetDate > today) errors.onsetDate = DATE_IN_FUTURE;
  if (form.area === "") errors.area = AREA_REQUIRED;
  if (parseDaysMissed(form.daysMissed) === null) errors.daysMissed = DAYS_MISSED_ERROR;
  if (form.endDate !== "") {
    if (!isIsoDate(form.endDate)) errors.endDate = DATE_REQUIRED;
    else if (today && form.endDate > today) errors.endDate = DATE_IN_FUTURE;
    else if (isIsoDate(form.onsetDate) && form.endDate < form.onsetDate) errors.endDate = END_BEFORE_START;
  }
  if (form.note.trim().length > NOTE_MAX) errors.note = NOTE_TOO_LONG;
  return errors;
}

/** Exactly the keys of `HealthProblemIn` (the API rejects unknown keys). */
export function toHealthProblemIn(form: ProblemForm): HealthProblemIn {
  return {
    onset_date: form.onsetDate,
    area: form.area,
    side: form.side === "" ? null : form.side,
    sudden_onset: form.sudden === "unknown" ? null : form.sudden === "yes",
    days_missed: parseDaysMissed(form.daysMissed) ?? 0,
    end_date: form.endDate === "" ? null : form.endDate,
    note: form.note.trim() === "" ? null : form.note.trim(),
  };
}

// --- Measurements ------------------------------------------------------------------------------

export type MeasurementForm = {
  date: string;
  measuredBy: string;
  kind: MeasurementKind;
  left: string;
  right: string;
  unit: string;
  note: string;
};

export type MeasurementFormErrors = Partial<Record<"date" | "measuredBy" | "left" | "right" | "unit" | "note", string>>;

export const MEASUREMENT_FIELD_ORDER = ["date", "measuredBy", "left", "right", "unit", "note"] as const;

function defaultUnit(kinds: readonly MeasurementKindOut[], kind: string): string {
  return kinds.find((option) => option.id === kind)?.default_unit ?? "";
}

/** A new measurement of the first kind the server lists, with that kind's usual unit. */
export function emptyMeasurementForm(today: string, kinds: readonly MeasurementKindOut[]): MeasurementForm {
  const kind = (kinds[0]?.id ?? "other") as MeasurementKind;
  return { date: today, measuredBy: "", kind, left: "", right: "", unit: defaultUnit(kinds, kind), note: "" };
}

export function measurementFormFrom(item: MeasurementOut): MeasurementForm {
  return {
    date: item.date,
    measuredBy: item.measured_by ?? "",
    kind: item.kind,
    left: item.left_value === null ? "" : String(item.left_value),
    right: item.right_value === null ? "" : String(item.right_value),
    unit: item.unit,
    note: item.note ?? "",
  };
}

/**
 * Choosing a kind pre-fills its usual unit. A unit the athlete typed themselves (anything other
 * than the previous kind's suggestion) is kept when the new kind has no suggestion.
 */
export function withKind(form: MeasurementForm, kind: MeasurementKind, kinds: readonly MeasurementKindOut[]): MeasurementForm {
  const suggested = defaultUnit(kinds, kind);
  const previous = defaultUnit(kinds, form.kind);
  const unit = suggested !== "" ? suggested : form.unit === previous ? "" : form.unit;
  return { ...form, kind, unit };
}

/** "62", "62.5" or "62,5" -> a number within the API's range; null when empty; NaN when invalid. */
export function parseMeasuredValue(raw: string): number | null {
  const text = raw.trim();
  if (text === "") return null;
  if (!/^-?\d+(?:[.,]\d+)?$/.test(text)) return Number.NaN;
  const value = Number(text.replace(",", "."));
  return value >= VALUE_MIN && value <= VALUE_MAX ? value : Number.NaN;
}

export function validateMeasurementForm(form: MeasurementForm, today: string): MeasurementFormErrors {
  const errors: MeasurementFormErrors = {};
  if (!isIsoDate(form.date)) errors.date = DATE_REQUIRED;
  else if (today && form.date > today) errors.date = DATE_IN_FUTURE;
  if (form.measuredBy.trim().length > MEASURED_BY_MAX) errors.measuredBy = MEASURED_BY_TOO_LONG;
  const left = parseMeasuredValue(form.left);
  const right = parseMeasuredValue(form.right);
  if (Number.isNaN(left)) errors.left = VALUE_INVALID;
  if (Number.isNaN(right)) errors.right = VALUE_INVALID;
  if (left === null && right === null) errors.left = VALUE_REQUIRED;
  const unit = form.unit.trim();
  if (unit.length === 0 || unit.length > UNIT_MAX) errors.unit = UNIT_REQUIRED;
  if (form.note.trim().length > NOTE_MAX) errors.note = NOTE_TOO_LONG;
  return errors;
}

/** Exactly the keys of `MeasurementIn`. Call only after `validateMeasurementForm` found nothing. */
export function toMeasurementIn(form: MeasurementForm): MeasurementIn {
  return {
    date: form.date,
    measured_by: form.measuredBy.trim() === "" ? null : form.measuredBy.trim(),
    kind: form.kind,
    left_value: parseMeasuredValue(form.left),
    right_value: parseMeasuredValue(form.right),
    unit: form.unit.trim(),
    note: form.note.trim() === "" ? null : form.note.trim(),
  };
}

export type MeasurementGroup = { kind: MeasurementKind; label: string; items: MeasurementOut[] };

/**
 * One group per kind that has entries, in the server's kind order (kinds the list does not name
 * go last, in first-seen order); inside a group the entries keep the API's order, oldest first,
 * so each group reads as the athlete's own values over time.
 */
export function groupMeasurements(items: readonly MeasurementOut[], kinds: readonly MeasurementKindOut[]): MeasurementGroup[] {
  const groups = new Map<MeasurementKind, MeasurementGroup>();
  for (const item of items) {
    const group = groups.get(item.kind);
    if (group) group.items.push(item);
    else groups.set(item.kind, { kind: item.kind, label: item.kind_label, items: [item] });
  }
  const order = kinds.map((kind) => kind.id);
  const rank = (kind: string) => {
    const index = order.indexOf(kind);
    return index === -1 ? order.length : index;
  };
  return [...groups.values()].sort((a, b) => rank(a.kind) - rank(b.kind));
}
