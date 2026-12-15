/**
 * Editable form model for `ParsedActivity` / `ParsedSession` and the friendly version of the
 * backend's cross-field rules (backend/app/schemas/parsed_session.py). Numeric inputs are kept
 * as strings while the athlete types; `formToActivity` converts once the form validates.
 * The server re-validates everything on save; this only gives earlier, kinder messages.
 */
import type {
  ActivityKind,
  ActivityOut,
  ActivityPatch,
  Intensity,
  ParsedActivity,
  ParsedSession,
  SessionDetail,
  SessionPatch,
  Side,
  Source,
  Sport,
  Surface,
} from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { DISTANCE_ERRORS, DISTANCE_MAX_KM, START_TIME_ERROR, isValidStartTime, kmToMetres, metresToKmInput, startTimeToInput } from "./context";
import { EFFORT_RANGE_MESSAGE } from "./effort";

export type ActivityForm = {
  name_raw: string;
  canonical_id: string | null;
  kind: ActivityKind;
  duration_min: string;
  sets: string;
  reps: string;
  load_kg: string;
  count: string;
  count_unit: string;
  intensity: Intensity | "";
  rpe: string;
  side: Side | "";
  /**
   * Kilometres typed by hand (`reported_distance_m` in metres on the API). Not a
   * `ParsedActivity` field: it travels beside the activity (`activity_distances` on save, the
   * activity patch afterwards), never inside it.
   */
  distance_km: string;
  confidence: number;
  source: Source;
  assumptions: string[];
};

export type ActivityFormField = keyof ActivityForm;
export type ActivityFormErrors = Partial<Record<ActivityFormField, string>>;

export type SessionForm = {
  sport: Sport;
  session_date: string;
  duration_min: string;
  session_rpe: string;
  surface: Surface | "";
  notes: string;
  /** Local time of day, `HH:MM`; "" when not entered. Entered by hand, never by the parser. */
  start_time: string;
};

export type SessionFormField = keyof SessionForm;
export type SessionFormErrors = Partial<Record<SessionFormField, string>>;

/** Limits mirrored from the backend schema; the server remains the source of truth. */
export const LIMITS = {
  name_raw: 300,
  duration_min: { max: 600 },
  sets: { min: 1, max: 50 },
  reps: { min: 1, max: 200 },
  load_kg: { min: 0, max: 600 },
  count: { min: 1, max: 5000 },
  count_unit: 40,
  rpe: { min: 0, max: 10 },
  notes: 2000,
} as const;

/** The fields an athlete can edit; confidence, source and assumptions are the parser's. */
export const EDITABLE_ACTIVITY_FIELDS = [
  "name_raw",
  "canonical_id",
  "kind",
  "duration_min",
  "sets",
  "reps",
  "load_kg",
  "count",
  "count_unit",
  "intensity",
  "rpe",
  "side",
] as const satisfies readonly (keyof ParsedActivity)[];

export type EditableActivityField = (typeof EDITABLE_ACTIVITY_FIELDS)[number];

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

export function numberToInput(value: number | null | undefined): string {
  return value === null || value === undefined ? "" : String(value);
}

type ParsedNumber = { kind: "empty" } | { kind: "invalid" } | { kind: "number"; value: number };

export function parseNumberInput(raw: string): ParsedNumber {
  const text = raw.trim().replace(",", ".");
  if (text.length === 0) return { kind: "empty" };
  const value = Number(text);
  if (!Number.isFinite(value)) return { kind: "invalid" };
  return { kind: "number", value };
}

export function activityToForm(activity: ParsedActivity & { reported_distance_m?: number | null }): ActivityForm {
  return {
    name_raw: activity.name_raw,
    canonical_id: activity.canonical_id ?? null,
    kind: activity.kind,
    duration_min: numberToInput(activity.duration_min),
    sets: numberToInput(activity.sets),
    reps: numberToInput(activity.reps),
    load_kg: numberToInput(activity.load_kg),
    count: numberToInput(activity.count),
    count_unit: activity.count_unit ?? "",
    intensity: activity.intensity ?? "",
    rpe: numberToInput(activity.rpe),
    side: activity.side ?? "",
    distance_km: metresToKmInput(activity.reported_distance_m),
    confidence: activity.confidence,
    source: activity.source,
    assumptions: activity.assumptions ?? [],
  };
}

function checkNumber(
  raw: string,
  options: { min?: number; max?: number; integer?: boolean; exclusiveMin?: boolean },
  messages: { invalid: string; range: string },
): { error?: string; value: number | null } {
  const parsed = parseNumberInput(raw);
  if (parsed.kind === "empty") return { value: null };
  if (parsed.kind === "invalid") return { error: messages.invalid, value: null };
  const { value } = parsed;
  if (options.integer && !Number.isInteger(value)) return { error: messages.range, value: null };
  if (options.min !== undefined) {
    const belowMin = options.exclusiveMin ? value <= options.min : value < options.min;
    if (belowMin) return { error: messages.range, value: null };
  }
  if (options.max !== undefined && value > options.max) return { error: messages.range, value: null };
  return { value };
}

const DURATION_MESSAGES = {
  invalid: "Enter the minutes as a number.",
  range: "Enter a duration between 1 and 600 minutes.",
};
const RPE_MESSAGES = {
  invalid: "Enter RPE as a number.",
  range: EFFORT_RANGE_MESSAGE,
};

export function validateActivityForm(form: ActivityForm): ActivityFormErrors {
  const errors: ActivityFormErrors = {};

  const name = form.name_raw.trim();
  if (name.length === 0) errors.name_raw = "Give this activity a name.";
  else if (name.length > LIMITS.name_raw) errors.name_raw = `Keep the name under ${String(LIMITS.name_raw)} characters.`;

  const duration = checkNumber(
    form.duration_min,
    { min: 0, exclusiveMin: true, max: LIMITS.duration_min.max },
    DURATION_MESSAGES,
  );
  if (duration.error) errors.duration_min = duration.error;

  const sets = checkNumber(form.sets, { ...LIMITS.sets, integer: true }, {
    invalid: "Enter sets as a whole number.",
    range: "Sets go from 1 to 50.",
  });
  if (sets.error) errors.sets = sets.error;
  const reps = checkNumber(form.reps, { ...LIMITS.reps, integer: true }, {
    invalid: "Enter reps as a whole number.",
    range: "Reps go from 1 to 200.",
  });
  if (reps.error) errors.reps = reps.error;
  const load = checkNumber(form.load_kg, LIMITS.load_kg, {
    invalid: "Enter the weight as a number.",
    range: "Enter a weight between 0 and 600 kg.",
  });
  if (load.error) errors.load_kg = load.error;
  const count = checkNumber(form.count, { ...LIMITS.count, integer: true }, {
    invalid: "Enter the count as a whole number.",
    range: "Count goes from 1 to 5000.",
  });
  if (count.error) errors.count = count.error;
  const rpe = checkNumber(form.rpe, LIMITS.rpe, RPE_MESSAGES);
  if (rpe.error) errors.rpe = rpe.error;
  const distance = checkNumber(form.distance_km, { min: 0, exclusiveMin: true, max: DISTANCE_MAX_KM }, DISTANCE_ERRORS);
  if (distance.error) errors.distance_km = distance.error;

  const unit = form.count_unit.trim();
  if (unit.length > LIMITS.count_unit) errors.count_unit = `Keep the unit under ${String(LIMITS.count_unit)} characters.`;

  // Cross-field rules, phrased as "what to add", only when the single fields are fine.
  const hasSets = sets.value !== null;
  const hasReps = reps.value !== null;
  if (hasSets && !hasReps && !errors.reps) errors.reps = "Add reps to go with the sets.";
  if (hasReps && !hasSets && !errors.sets) errors.sets = "Add sets to go with the reps.";
  if (load.value !== null && !(hasSets && hasReps) && !errors.load_kg) {
    errors.load_kg = "Weight needs sets and reps.";
  }
  const hasCount = count.value !== null;
  const hasUnit = unit.length > 0;
  if (hasCount && !hasUnit && !errors.count_unit) errors.count_unit = "Say what was counted, e.g. serves, throws or jumps.";
  if (hasUnit && !hasCount && !errors.count) errors.count = "Enter how many.";
  if (form.kind === "strength" && !(hasSets && hasReps) && duration.value === null && !errors.sets) {
    errors.sets = "Strength activities need sets and reps, or a duration.";
  }

  return errors;
}

function toNumberOrNull(raw: string): number | null {
  const parsed = parseNumberInput(raw);
  return parsed.kind === "number" ? parsed.value : null;
}

/** The distance of a validated form in whole metres; null when the field is empty. */
export function formDistanceM(form: Pick<ActivityForm, "distance_km">): number | null {
  const km = toNumberOrNull(form.distance_km);
  return km === null ? null : kmToMetres(km);
}

/**
 * `SessionCreateRequest.activity_distances` for the forms being saved: one entry per activity
 * with a distance, by position; null when none has one, so the request is unchanged.
 */
export function buildActivityDistances(forms: readonly Pick<ActivityForm, "distance_km">[]): { position: number; reported_distance_m: number }[] | null {
  const distances = forms.flatMap((form, position) => {
    const metres = formDistanceM(form);
    return metres === null ? [] : [{ position, reported_distance_m: metres }];
  });
  return distances.length > 0 ? distances : null;
}

/**
 * Converts a validated form back to the API shape. Empty inputs become null. The distance is
 * left out on purpose: `ParsedActivity` has no such field (see `formDistanceM`).
 */
export function formToActivity(form: ActivityForm): ParsedActivity {
  const unit = form.count_unit.trim();
  return {
    name_raw: form.name_raw.trim(),
    canonical_id: form.canonical_id,
    kind: form.kind,
    duration_min: toNumberOrNull(form.duration_min),
    sets: toNumberOrNull(form.sets),
    reps: toNumberOrNull(form.reps),
    load_kg: toNumberOrNull(form.load_kg),
    count: toNumberOrNull(form.count),
    count_unit: unit.length === 0 ? null : unit,
    intensity: form.intensity === "" ? null : form.intensity,
    rpe: toNumberOrNull(form.rpe),
    side: form.side === "" ? null : form.side,
    confidence: form.confidence,
    source: form.source,
    assumptions: form.assumptions,
  };
}

export function sessionToForm(
  session: Pick<ParsedSession, "sport" | "session_date" | "duration_min" | "session_rpe" | "surface" | "notes"> & { start_time?: string | null },
): SessionForm {
  return {
    sport: session.sport,
    session_date: session.session_date ?? "",
    duration_min: numberToInput(session.duration_min),
    session_rpe: numberToInput(session.session_rpe),
    surface: session.surface ?? "",
    notes: session.notes ?? "",
    start_time: startTimeToInput(session.start_time),
  };
}

/** The form's start time as the API takes it (`HH:MM`), or null when empty. */
export function formStartTime(form: Pick<SessionForm, "start_time">): string | null {
  const value = startTimeToInput(form.start_time);
  return value === "" ? null : value;
}

export function validateSessionForm(form: SessionForm): SessionFormErrors {
  const errors: SessionFormErrors = {};
  if (!ISO_DATE.test(form.session_date) || Number.isNaN(Date.parse(form.session_date))) {
    errors.session_date = "Enter the date of the session.";
  }
  const duration = checkNumber(
    form.duration_min,
    { min: 0, exclusiveMin: true, max: LIMITS.duration_min.max },
    DURATION_MESSAGES,
  );
  if (duration.error) errors.duration_min = duration.error;
  const rpe = checkNumber(form.session_rpe, LIMITS.rpe, RPE_MESSAGES);
  if (rpe.error) errors.session_rpe = rpe.error;
  if (form.notes.length > LIMITS.notes) errors.notes = `Keep notes under ${String(LIMITS.notes)} characters.`;
  if (!isValidStartTime(form.start_time)) errors.start_time = START_TIME_ERROR;
  return errors;
}

/** Assembles the `ParsedSession` to save from the validated header form and activities. */
export function buildParsedSession(
  form: SessionForm,
  activities: ParsedActivity[],
  overallConfidence: number,
): ParsedSession {
  return {
    sport: form.sport,
    session_date: form.session_date,
    duration_min: toNumberOrNull(form.duration_min),
    session_rpe: toNumberOrNull(form.session_rpe),
    surface: form.surface === "" ? null : form.surface,
    activities,
    clarification: null,
    overall_confidence: overallConfidence,
    notes: form.notes.trim().length === 0 ? null : form.notes.trim(),
  };
}

function sameValue(a: unknown, b: unknown): boolean {
  const left = a === undefined ? null : a;
  const right = b === undefined ? null : b;
  return left === right;
}

/**
 * The `ActivityPatch` that turns `before` into `after`: only editable fields that changed, with
 * an explicit null when a value was cleared. Empty object when nothing changed. `distanceM`
 * (the form's distance in metres, null when cleared) is compared with the stored
 * `reported_distance_m` when given; left out, the distance is not touched.
 */
export function activityDiff(
  before: ParsedActivity | ActivityOut,
  after: ParsedActivity,
  distanceM?: number | null,
): ActivityPatch {
  const patch: ActivityPatch = {};
  for (const field of EDITABLE_ACTIVITY_FIELDS) {
    if (!sameValue(before[field], after[field])) {
      const value = after[field];
      // `kind` is required on ParsedActivity, so the null branch only applies to optional fields.
      (patch as Record<EditableActivityField, unknown>)[field] = value === undefined ? null : value;
    }
  }
  if (distanceM !== undefined) {
    const stored = "reported_distance_m" in before ? (before.reported_distance_m ?? null) : null;
    if (stored !== distanceM) patch.reported_distance_m = distanceM;
  }
  return patch;
}

/**
 * The session-level fields the "Edit session" form patches (docs/API.md); sport and date are not
 * patchable. The Phase 4 weather context (`temperature_band`, `humidity_band`, `indoor`) is
 * patched on its own by the weather chips, not through this form.
 */
export const PATCHABLE_SESSION_FIELDS = [
  "session_rpe",
  "duration_min",
  "surface",
  "notes",
  "start_time",
] as const satisfies readonly (keyof SessionPatch)[];

/**
 * The `SessionPatch` that turns the stored session into the validated form: only patchable
 * fields that changed, with an explicit null when a value was cleared. Empty object when
 * nothing changed. Notes are compared trimmed, so whitespace-only edits send nothing.
 */
export function sessionDiff(
  before: Pick<SessionDetail, "session_rpe" | "duration_min" | "surface" | "notes"> & { start_time?: string | null },
  form: SessionForm,
): SessionPatch {
  const notes = form.notes.trim();
  const after: Required<Pick<SessionPatch, (typeof PATCHABLE_SESSION_FIELDS)[number]>> = {
    session_rpe: toNumberOrNull(form.session_rpe),
    duration_min: toNumberOrNull(form.duration_min),
    surface: form.surface === "" ? null : form.surface,
    notes: notes.length === 0 ? null : notes,
    start_time: formStartTime(form),
  };
  // The API returns `HH:MM:SS`; the form holds `HH:MM`. Compared to the minute, as stored.
  const stored = { ...before, start_time: startTimeToInput(before.start_time) || null };
  const patch: SessionPatch = {};
  for (const field of PATCHABLE_SESSION_FIELDS) {
    if (!sameValue(stored[field], after[field])) {
      (patch as Record<(typeof PATCHABLE_SESSION_FIELDS)[number], unknown>)[field] = after[field];
    }
  }
  return patch;
}

/**
 * The quantities of an activity on one line, for the Decode session card header
 * (docs/DESIGN.md section 7): "120 min · RPE 8 · 80 serves", "4 × 5 · 100 kg", "Hard".
 * Empty string when nothing is set.
 */
export function summarizeActivityForm(form: ActivityForm, intensityLabel?: string): string {
  const parts: string[] = [];
  const duration = parseNumberInput(form.duration_min);
  if (duration.kind === "number") parts.push(`${String(duration.value)} min`);
  const rpe = parseNumberInput(form.rpe);
  if (rpe.kind === "number") parts.push(`RPE ${String(rpe.value)}`);
  const sets = parseNumberInput(form.sets);
  const reps = parseNumberInput(form.reps);
  if (sets.kind === "number" && reps.kind === "number") {
    parts.push(`${String(sets.value)} \u00d7 ${String(reps.value)}`);
  } else if (sets.kind === "number") {
    parts.push(`${String(sets.value)} sets`);
  } else if (reps.kind === "number") {
    parts.push(`${String(reps.value)} reps`);
  }
  const load = parseNumberInput(form.load_kg);
  if (load.kind === "number") parts.push(`${String(load.value)} kg`);
  const distance = parseNumberInput(form.distance_km);
  if (distance.kind === "number") parts.push(`${String(distance.value)} km`);
  const count = parseNumberInput(form.count);
  if (count.kind === "number") {
    const unit = form.count_unit.trim();
    parts.push(formatCount(count.value, unit));
  }
  if (intensityLabel) parts.push(intensityLabel);
  return parts.join(" \u00b7 ");
}

/**
 * Which field an assumption is about, from its wording, so "Tap to change" can land on it:
 * intensity words -> the intensity chips, time words -> duration, counts -> count, sets/reps
 * -> sets, weight -> load_kg; anything else -> the activity name.
 */
export function fieldForAssumption(assumption: string): ActivityFormField {
  const text = assumption.toLowerCase();
  if (/intensit|rpe|\bhard\b|\beasy\b|effort|moderate/.test(text)) return "intensity";
  if (/minute|duration|\bmin\b|hour|\bh\b/.test(text)) return "duration_min";
  if (/\bkg\b|weight|\blb/.test(text)) return "load_kg";
  if (/\bsets?\b|\breps?\b/.test(text)) return "sets";
  if (/count|serve|shot|throw|jump|sprint/.test(text)) return "count";
  return "name_raw";
}

export function hasErrors(errors: Record<string, string | undefined>): boolean {
  return Object.values(errors).some((message) => Boolean(message));
}
