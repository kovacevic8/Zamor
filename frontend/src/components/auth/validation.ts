import { APP_NAME } from "@/lib/brand";
/**
 * Client-side validation for the auth forms. Mirrors the limits in docs/API.md and
 * backend/app/schemas/auth.py; the server remains the source of truth (age, timezone names,
 * duplicate emails are all decided there).
 */

import type {
  Handedness,
  LoginRequest,
  PrimaryUse,
  SignupRequest,
  Sport,
  Units,
} from "@/lib/api/types";
import { SPORT_OPTIONS, UNITS_OPTIONS } from "@/lib/labels";
import { validateSports, type SportsErrors } from "@/lib/sport/sportsForm";

export { SPORT_OPTIONS, UNITS_OPTIONS };
export type { Handedness, PrimaryUse, Sport, Units };

/** "How will you use Zamor?" in the order the form shows it (Phase 7b). Athlete is the default. */
export const PRIMARY_USE_VALUES: readonly PrimaryUse[] = ["athlete", "staff", "guardian"];

export function isPrimaryUse(value: string): value is PrimaryUse {
  return (PRIMARY_USE_VALUES as readonly string[]).includes(value);
}

export const PASSWORD_MIN = 8;
export const PASSWORD_MAX = 128;
export const DISPLAY_NAME_MAX = 80;

/** The legal versions signup sends; they come from `GET /legal`, not from a form field. */
export type LegalAcceptance = Pick<SignupRequest, "accepted_terms_version" | "accepted_privacy_version">;

type SignupFields = Omit<SignupRequest, keyof LegalAcceptance>;

/**
 * What the signup form collects: the generated `SignupRequest` with every field filled in,
 * minus the accepted legal versions (added by the screen from `GET /legal` when the box is ticked).
 */
export type SignupValues = Required<Pick<SignupFields, "handedness" | "secondary_sports">> &
  Omit<SignupFields, "handedness" | "secondary_sports">;

/** Body of `POST /auth/login` (LoginRequest). */
export type LoginValues = LoginRequest;

/** Error shape the forms display; structurally compatible with `ApiError`. */
export type SubmitError = {
  code: string;
  message: string;
  /** Seconds until the next attempt is allowed (429 `rate_limited`), when known. */
  retryAfter?: number;
  /** Plain per-field messages from a 422 validation list (src/lib/api/validation.ts). */
  fieldErrors?: Readonly<Record<string, string>>;
};

export type SignupField = keyof SignupValues;
export type LoginField = keyof LoginValues;

/** The raw form: every field a string, except the other sports (one checkbox per sport). */
export type SignupFormInput = Record<Exclude<SignupField, "secondary_sports">, string> & {
  secondary_sports: readonly string[];
};
export type LoginFormInput = Record<LoginField, string>;

/** Youngest age that may create an account (docs/SAFETY_AND_LANGUAGE.md, "Minors"). */
export const MIN_SIGNUP_AGE = 13;

/** Copy from docs/API.md for `signup_under_13`; shown regardless of the server's message. */
export const UNDER_13_MESSAGE = `${APP_NAME} isn't available for athletes under 13 yet. We're building a guardian-approved way to join.`;

export type ValidationResult<Values, Field extends string> =
  | { ok: true; values: Values }
  | {
      ok: false;
      errors: Partial<Record<Field, string>>;
      /** A whole-form problem (e.g. under 13) rendered like a request error, without a request. */
      formError?: SubmitError;
    };

const UNITS = new Set<string>(UNITS_OPTIONS.map((option) => option.value));
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function normalizeEmail(raw: string): string {
  return raw.trim().toLowerCase();
}

export function validateEmail(raw: string): string | undefined {
  const email = normalizeEmail(raw);
  if (email.length === 0) return "Enter your email address.";
  if (!EMAIL.test(email)) return "Enter a valid email address, like name@example.com.";
  return undefined;
}

export function validatePassword(raw: string): string | undefined {
  if (raw.length === 0) return "Enter a password.";
  if (raw.length < PASSWORD_MIN) return `Use at least ${PASSWORD_MIN} characters.`;
  if (raw.length > PASSWORD_MAX) return `Use at most ${PASSWORD_MAX} characters.`;
  return undefined;
}

export function validateDisplayName(raw: string): string | undefined {
  const name = raw.trim();
  if (name.length === 0) return "Enter the name you'd like us to use.";
  if (name.length > DISPLAY_NAME_MAX) return `Use at most ${DISPLAY_NAME_MAX} characters.`;
  return undefined;
}

/** Today as YYYY-MM-DD in the browser's local time (used for the date input's `max`). */
export function todayIso(now: Date = new Date()): string {
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function validateDateOfBirth(raw: string, today: string = todayIso()): string | undefined {
  if (raw.length === 0) return "Enter your date of birth.";
  if (!ISO_DATE.test(raw) || Number.isNaN(Date.parse(raw))) return "Enter a valid date.";
  if (raw > today) return "Date of birth can't be in the future.";
  return undefined;
}

type YearMonthDay = [year: number, month: number, day: number];

function isoDateParts(value: string): YearMonthDay | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return null;
  return [Number(match[1]), Number(match[2]), Number(match[3])];
}

/**
 * Whole years between two `YYYY-MM-DD` dates; a birthday counts from the day itself
 * (the 13th birthday is 13). Null when either date cannot be read.
 */
export function ageOn(dateOfBirth: string, today: string): number | null {
  const born = isoDateParts(dateOfBirth);
  const now = isoDateParts(today);
  if (!born || !now) return null;
  const [birthYear, birthMonth, birthDay] = born;
  const [year, month, day] = now;
  const beforeBirthday = month < birthMonth || (month === birthMonth && day < birthDay);
  return year - birthYear - (beforeBirthday ? 1 : 0);
}

/**
 * Client-side pre-check of the server's under-13 rule, against the device date. Undefined
 * when the athlete is old enough or the age cannot be told; the server remains authoritative.
 */
export function under13Error(dateOfBirth: string, today: string = todayIso()): SubmitError | undefined {
  const age = ageOn(dateOfBirth, today);
  if (age === null || age >= MIN_SIGNUP_AGE) return undefined;
  return { code: "signup_under_13", message: UNDER_13_MESSAGE };
}

export function validateTimezone(raw: string): string | undefined {
  const tz = raw.trim();
  if (tz.length === 0) return "Enter your timezone, like Europe/Zagreb.";
  return undefined;
}

/** Browser timezone as an IANA name; "UTC" when the environment cannot tell us. */
export function detectTimezone(): string {
  try {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    return tz && tz.length > 0 ? tz : "UTC";
  } catch {
    return "UTC";
  }
}

export function validateSignup(
  input: SignupFormInput,
  today: string = todayIso(),
): ValidationResult<SignupValues, SignupField> {
  const errors: Partial<Record<SignupField, string>> = {};

  const email = validateEmail(input.email);
  if (email) errors.email = email;
  const password = validatePassword(input.password);
  if (password) errors.password = password;
  const displayName = validateDisplayName(input.display_name);
  if (displayName) errors.display_name = displayName;
  const dob = validateDateOfBirth(input.date_of_birth, today);
  if (dob) errors.date_of_birth = dob;
  const timezone = validateTimezone(input.timezone);
  if (timezone) errors.timezone = timezone;
  const sports = validateSports(input.primary_sport, input.secondary_sports);
  if (!sports.ok) Object.assign(errors, sports.errors satisfies SportsErrors);
  if (!UNITS.has(input.units)) errors.units = "Choose your units.";
  if (input.handedness !== "" && input.handedness !== "left" && input.handedness !== "right") {
    errors.handedness = "Choose left, right, or leave it blank.";
  }
  // An empty choice is the API's default (athlete); anything else must be one of the three.
  const primaryUse = input.primary_use === "" ? "athlete" : input.primary_use;
  if (!isPrimaryUse(primaryUse)) errors.primary_use = "Choose how you will use the app.";

  // Never send an under-13 child's email or password to the server: block here first.
  const formError = dob ? undefined : under13Error(input.date_of_birth, today);

  if (formError) return { ok: false, errors, formError };
  if (Object.keys(errors).length > 0 || !sports.ok) return { ok: false, errors };

  return {
    ok: true,
    values: {
      email: normalizeEmail(input.email),
      password: input.password,
      display_name: input.display_name.trim(),
      date_of_birth: input.date_of_birth,
      primary_sport: sports.values.primary_sport,
      secondary_sports: sports.values.secondary_sports,
      handedness: input.handedness === "" ? null : (input.handedness as Handedness),
      timezone: input.timezone.trim(),
      units: input.units as Units,
      primary_use: primaryUse as PrimaryUse,
    },
  };
}

export function validateLogin(input: LoginFormInput): ValidationResult<LoginValues, LoginField> {
  const errors: Partial<Record<LoginField, string>> = {};

  const email = validateEmail(input.email);
  if (email) errors.email = email;
  if (input.password.length === 0) errors.password = "Enter your password.";
  else if (input.password.length > PASSWORD_MAX) errors.password = `Use at most ${PASSWORD_MAX} characters.`;

  if (Object.keys(errors).length > 0) return { ok: false, errors };
  return { ok: true, values: { email: normalizeEmail(input.email), password: input.password } };
}
