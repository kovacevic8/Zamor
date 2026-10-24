/**
 * Friendly wording for FastAPI request validation errors (422 with `detail` as a list of
 * `{loc, msg, type}`, docs/API.md "Errors"). The Pydantic `msg` is developer wording ("String
 * should have at least 8 characters", "Input should be a valid date or datetime, ...") and is
 * never shown: each entry becomes a plain sentence chosen from its `type` and the field name in
 * `loc`. Only a number may be read out of `msg` (a length or bound), never any other text.
 *
 * This is the single place that turns a validation list into copy; `toApiError` (client.ts)
 * uses it for `ApiError.message` and `ApiError.fieldErrors`.
 */

/** Shown when the list is empty, too long, or holds an entry this helper has no wording for. */
export const VALIDATION_FALLBACK_MESSAGE = "Something in this form isn't right. Check the highlighted fields.";

/** Per-field wording when the field is known but the problem type is not. */
const GENERIC_FIELD_PROBLEM = "isn't quite right. Check it and try again.";

/** Athlete-facing names for request fields (the last string in `loc`). */
const FIELD_LABELS: Readonly<Record<string, string>> = {
  text: "The description",
  raw_text: "The description",
  email: "Email",
  new_email: "New email",
  password: "Password",
  current_password: "Current password",
  new_password: "New password",
  display_name: "Name",
  date_of_birth: "Date of birth",
  primary_sport: "Main sport",
  secondary_sports: "Other sports",
  handedness: "Dominant hand",
  timezone: "Timezone",
  units: "Units",
  session_date: "Date",
  local_date: "Date",
  date: "Date",
  start_date: "Start date",
  end_date: "End date",
  ends_at: "End date",
  duration_min: "Duration",
  duration_minutes: "Duration",
  session_rpe: "Session effort (RPE)",
  rpe: "Effort (RPE)",
  sets: "Sets",
  reps: "Reps",
  phrase: "The phrase",
  title: "Title",
  name: "Name",
  notes: "Notes",
  note: "Note",
  score: "Score",
  question: "Your question",
  severity: "Rating",
  region_id: "Body region",
  canonical_id: "Activity",
  code: "Code",
  role: "Role",
  categories: "What to share",
  age_confirmed: "Age confirmation",
  sleep_hours: "Sleep",
  sleep_quality: "Sleep quality",
  fatigue: "Tiredness",
  stress: "Stress",
  mood: "Mood",
  soreness: "Soreness",
  surface: "Surface",
  token: "The link",
};

type Entry = { loc: readonly unknown[]; type: string; msg: string };

export type FriendlyValidation = {
  /** One sentence for the whole form (a single field's message, or the fallback). */
  message: string;
  /** Plain message per field name (the last string in `loc`), for highlighting inputs. */
  fieldErrors: Readonly<Record<string, string>>;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function toEntry(value: unknown): Entry | null {
  if (!isRecord(value)) return null;
  const loc = Array.isArray(value.loc) ? (value.loc as unknown[]) : [];
  return {
    loc,
    type: typeof value.type === "string" ? value.type : "",
    msg: typeof value.msg === "string" ? value.msg : "",
  };
}

/** The field an entry is about: the last string in `loc` that is not the request part. */
export function validationField(loc: readonly unknown[]): string | null {
  for (let i = loc.length - 1; i >= 0; i -= 1) {
    const part = loc[i];
    if (typeof part === "string" && !["body", "query", "path", "header", "cookie"].includes(part)) return part;
  }
  return null;
}

/** An athlete-facing label for a request field; unknown names are humanized. */
export function fieldLabel(field: string): string {
  const known = FIELD_LABELS[field];
  if (known) return known;
  const words = field.replace(/_(min|minutes)$/, "").replace(/[_-]+/g, " ").trim();
  if (words.length === 0) return "This field";
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** The first whole number in the Pydantic message (a length or bound), or null. */
function numberIn(msg: string): string | null {
  const match = /-?\d+(?:\.\d+)?/.exec(msg);
  return match ? match[0] : null;
}

/**
 * Plain wording for one entry, or null when the type is unknown (the caller then uses the
 * generic per-field sentence and the form-level fallback).
 */
function describe(entry: Entry, label: string, field: string | null): string | null {
  const n = numberIn(entry.msg);
  const characters = n === "1" ? "character" : "characters";
  const items = n === "1" ? "item" : "items";
  switch (entry.type) {
    case "missing":
      return `${label} is required.`;
    case "string_too_short":
      if (n === null || n === "1") return `${label} can't be empty.`;
      return `${label} needs at least ${n} ${characters}.`;
    case "string_too_long":
      return n === null ? `${label} is too long.` : `${label} can be at most ${n} ${characters}.`;
    case "too_short":
      return n === null ? `${label} needs more entries.` : `${label} needs at least ${n} ${items}.`;
    case "too_long":
      return n === null ? `${label} has too many entries.` : `${label} can have at most ${n} ${items}.`;
    case "greater_than_equal":
      return n === null ? `${label} is too small.` : `${label} must be ${n} or more.`;
    case "greater_than":
      return n === null ? `${label} is too small.` : `${label} must be more than ${n}.`;
    case "less_than_equal":
      return n === null ? `${label} is too large.` : `${label} must be ${n} or less.`;
    case "less_than":
      return n === null ? `${label} is too large.` : `${label} must be less than ${n}.`;
    case "int_parsing":
    case "int_type":
    case "int_from_float":
    case "float_parsing":
    case "float_type":
    case "decimal_parsing":
    case "finite_number":
      return `${label} must be a number.`;
    case "date_parsing":
    case "date_type":
    case "date_from_datetime_parsing":
    case "date_from_datetime_inexact":
    case "datetime_parsing":
    case "datetime_type":
    case "datetime_from_date_parsing":
      return `${label} must be a valid date.`;
    case "bool_parsing":
    case "bool_type":
      return `${label} must be yes or no.`;
    case "enum":
    case "literal_error":
      return `Choose one of the options for ${label.toLowerCase()}.`;
    case "string_type":
    case "string_pattern_mismatch":
      return `${label} isn't in the expected format.`;
    case "uuid_parsing":
    case "uuid_type":
      return `${label} isn't valid.`;
    case "value_error":
      if (field !== null && /email/.test(field)) return "Enter a valid email address.";
      return null;
    case "json_invalid":
      return null;
    default:
      return null;
  }
}

/**
 * Maps a FastAPI validation list to plain messages. Never returns any Pydantic wording: an entry
 * of an unknown type gets a generic sentence for its field, and the form-level message falls
 * back to {@link VALIDATION_FALLBACK_MESSAGE} unless exactly one field has a known problem.
 */
export function friendlyValidation(details: unknown): FriendlyValidation {
  const entries = Array.isArray(details) ? details.map(toEntry).filter((e): e is Entry => e !== null) : [];
  const fieldErrors: Record<string, string> = {};
  let allKnown = entries.length > 0;
  for (const entry of entries) {
    const field = validationField(entry.loc);
    const label = field === null ? "This field" : fieldLabel(field);
    const text = describe(entry, label, field);
    if (text === null) allKnown = false;
    if (field === null) {
      allKnown = false;
      continue;
    }
    // The first problem per field is enough to fix it.
    fieldErrors[field] ??= text ?? `${label} ${GENERIC_FIELD_PROBLEM}`;
  }
  const fields = Object.keys(fieldErrors);
  const message =
    allKnown && fields.length === 1 ? (fieldErrors[fields[0]!] ?? VALIDATION_FALLBACK_MESSAGE) : VALIDATION_FALLBACK_MESSAGE;
  return { message, fieldErrors };
}
