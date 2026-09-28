/**
 * Client-side validation for the auth forms. Mirrors the limits in docs/API.md and
 * backend/app/schemas/auth.py; the server remains the source of truth (age, timezone names,
 * duplicate emails are all decided there).
 */

export const PASSWORD_MIN = 8;
export const PASSWORD_MAX = 128;
export const DISPLAY_NAME_MAX = 80;

export type Handedness = "left" | "right";
export type Units = "metric" | "imperial";
export type Sport =
  | "tennis"
  | "running"
  | "strength"
  | "soccer"
  | "basketball"
  | "swimming"
  | "baseball"
  | "golf"
  | "other";

/** Order matters: tennis first because it is the default and the first supported sport. */
export const SPORT_OPTIONS: ReadonlyArray<{ value: Sport; label: string }> = [
  { value: "tennis", label: "Tennis" },
  { value: "running", label: "Running" },
  { value: "strength", label: "Strength" },
  { value: "soccer", label: "Soccer" },
  { value: "basketball", label: "Basketball" },
  { value: "swimming", label: "Swimming" },
  { value: "baseball", label: "Baseball" },
  { value: "golf", label: "Golf" },
  { value: "other", label: "Other" },
];

export const UNITS_OPTIONS: ReadonlyArray<{ value: Units; label: string }> = [
  { value: "metric", label: "Metric (kg, km)" },
  { value: "imperial", label: "Imperial (lb, mi)" },
];

/** Body of `POST /auth/signup` (SignupRequest). */
export type SignupValues = {
  email: string;
  password: string;
  display_name: string;
  date_of_birth: string;
  primary_sport: Sport;
  handedness: Handedness | null;
  timezone: string;
  units: Units;
};

/** Body of `POST /auth/login` (LoginRequest). */
export type LoginValues = {
  email: string;
  password: string;
};

/** Error shape the forms display; structurally compatible with `ApiError`. */
export type SubmitError = {
  code: string;
  message: string;
};

export type SignupField = keyof SignupValues;
export type LoginField = keyof LoginValues;

export type SignupFormInput = Record<SignupField, string>;
export type LoginFormInput = Record<LoginField, string>;

export type ValidationResult<Values, Field extends string> =
  | { ok: true; values: Values }
  | { ok: false; errors: Partial<Record<Field, string>> };

const SPORTS = new Set<string>(SPORT_OPTIONS.map((option) => option.value));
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
  if (!SPORTS.has(input.primary_sport)) errors.primary_sport = "Choose a sport.";
  if (!UNITS.has(input.units)) errors.units = "Choose your units.";
  if (input.handedness !== "" && input.handedness !== "left" && input.handedness !== "right") {
    errors.handedness = "Choose left, right, or leave it blank.";
  }

  if (Object.keys(errors).length > 0) return { ok: false, errors };

  return {
    ok: true,
    values: {
      email: normalizeEmail(input.email),
      password: input.password,
      display_name: input.display_name.trim(),
      date_of_birth: input.date_of_birth,
      primary_sport: input.primary_sport as Sport,
      handedness: input.handedness === "" ? null : (input.handedness as Handedness),
      timezone: input.timezone.trim(),
      units: input.units as Units,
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
