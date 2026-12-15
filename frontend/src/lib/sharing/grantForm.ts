/**
 * The "Share with someone" form: state, validation and the `GrantCreate` / `GrantPatch` bodies.
 * Pure functions, so the rules are unit-tested without rendering. Dates are local calendar dates
 * (`YYYY-MM-DD`); a grant ends at the end of the chosen day, capped at the API's limit of 365
 * days from now (docs/API.md `POST /sharing/grants`).
 */
import { validateEmail } from "@/components/auth/validation";
import type { DataCategory, GrantCreate, GrantOut, GrantPatch, GrantRole } from "@/lib/api/types";
import { parseIsoDate } from "@/lib/format";
import { addDays, isIsoDate, toIsoDate } from "@/lib/load/week";
import { CATEGORY_ERROR, EMAIL_ERROR, END_DATE_ERROR, GRANTABLE_CATEGORIES, PURPOSE_ERROR, type GrantableCategory } from "./copy";

/** The API's limit (decision 1: at most 12 months). */
export const MAX_GRANT_DAYS = 365;
export const DEFAULT_GRANT_MONTHS = 3;
export const PURPOSE_MAX_LENGTH = 120;

export type GrantForm = {
  email: string;
  role: GrantRole;
  categories: GrantableCategory[];
  /** Phase 7b: share through this team (null or absent: personally). */
  teamId?: string | null;
  purpose: string;
  endDate: string;
  /** The coach's weekly overview; sent only for the digest roles. */
  digest: boolean;
};

export type GrantFormErrors = Partial<Record<"email" | "categories" | "purpose" | "endDate", string>>;

/** `today` plus `months` calendar months (clamped to the month's last day: 30 Nov + 3 -> 28/29 Feb). */
export function addMonths(iso: string, months: number): string {
  const date = parseIsoDate(iso);
  if (!date) return iso;
  const day = date.getDate();
  date.setDate(1);
  date.setMonth(date.getMonth() + months);
  const lastDay = new Date(date.getFullYear(), date.getMonth() + 1, 0).getDate();
  date.setDate(Math.min(day, lastDay));
  return toIsoDate(date);
}

/** The first and last day the date input offers. */
export function endDateBounds(today: string): { min: string; max: string } {
  return { min: addDays(today, 1), max: addDays(today, MAX_GRANT_DAYS) };
}

/**
 * Roles an athlete can pick: guardian only while under 18 (the API's `guardian_not_applicable`),
 * family only from 18 (`family_not_applicable`).
 */
export function roleOptions(isMinor: boolean): GrantRole[] {
  // Phase 7b roles are adults-only grant roles (`ADULTS_ONLY_GRANT_ROLES`): never offered under 18.
  return isMinor
    ? ["coach", "s_and_c", "physio", "guardian"]
    : ["coach", "s_and_c", "physio", "athletic_trainer", "clinician", "nutritionist", "sport_psychologist", "family"];
}

const PRE_7B_ROLES: readonly GrantRole[] = ["coach", "s_and_c", "physio", "guardian", "family", "clinician"];
const HEALTH_STAFF: readonly GrantRole[] = ["physio", "athletic_trainer", "clinician"];

/**
 * Which grant roles may hold each category (mirrors `ROLES_FOR_CATEGORY` in
 * `backend/app/core/sharing.py`, P7-D25; the API refuses anything else with a `422`). The form
 * offers only these, so a sport psychologist is offered wellness alone.
 */
export const ROLES_FOR_CATEGORY: Record<GrantableCategory, readonly GrantRole[]> = {
  training: [...PRE_7B_ROLES, "athletic_trainer", "nutritionist"],
  load: [...PRE_7B_ROLES, "athletic_trainer", "nutritionist"],
  wellness: [...PRE_7B_ROLES, "athletic_trainer", "nutritionist", "sport_psychologist"],
  soreness: [...PRE_7B_ROLES, "athletic_trainer"],
  matches: [...PRE_7B_ROLES, "athletic_trainer", "nutritionist"],
  clinical: HEALTH_STAFF,
  restriction_summary: [...HEALTH_STAFF, "coach", "s_and_c"],
  nutrition: [...HEALTH_STAFF, "nutritionist"],
};

export function roleMayHold(role: GrantRole, category: GrantableCategory): boolean {
  return ROLES_FOR_CATEGORY[category].includes(role);
}

/** Roles a team-scoped grant may carry (P7-D18): staff only, never guardian or family. */
export const TEAM_GRANT_ROLES: readonly GrantRole[] = ["coach", "s_and_c", "physio", "athletic_trainer", "clinician", "nutritionist", "sport_psychologist"];

/** Roles whose grant can include the coach's weekly overview (the digest reads coach, S&C and physio grants only). */
export const DIGEST_ROLES: readonly GrantRole[] = ["coach", "s_and_c", "physio"];

export function offersDigest(role: GrantRole | null): boolean {
  return role !== null && DIGEST_ROLES.includes(role);
}

export function emptyGrantForm(today: string): GrantForm {
  return { email: "", role: "coach", categories: [], purpose: "", endDate: addMonths(today, DEFAULT_GRANT_MONTHS), digest: false };
}

/** Category order on screen and in requests, whatever order they were switched on in. */
export function orderedCategories(categories: readonly DataCategory[]): GrantableCategory[] {
  return GRANTABLE_CATEGORIES.filter((category) => categories.includes(category));
}

export function toggleCategory(categories: readonly GrantableCategory[], category: GrantableCategory): GrantableCategory[] {
  return categories.includes(category) ? categories.filter((c) => c !== category) : orderedCategories([...categories, category]);
}

function validateEndDate(endDate: string, today: string): string | undefined {
  const { min, max } = endDateBounds(today);
  if (!isIsoDate(endDate) || endDate < min || endDate > max) return END_DATE_ERROR;
  return undefined;
}

function validatePurpose(purpose: string): string | undefined {
  const trimmed = purpose.trim();
  return trimmed.length === 0 || trimmed.length > PURPOSE_MAX_LENGTH ? PURPOSE_ERROR : undefined;
}

export function validateGrantForm(form: GrantForm, today: string): GrantFormErrors {
  const errors: GrantFormErrors = {};
  if (validateEmail(form.email) !== undefined) errors.email = EMAIL_ERROR;
  if (form.categories.length === 0) errors.categories = CATEGORY_ERROR;
  const purpose = validatePurpose(form.purpose);
  if (purpose) errors.purpose = purpose;
  const endDate = validateEndDate(form.endDate, today);
  if (endDate) errors.endDate = endDate;
  return errors;
}

/**
 * The end of the chosen local day as an ISO timestamp, capped at `now + 365 days` (the API
 * measures from the moment the grant starts, so the last allowed day ends a little early).
 */
export function endsAtFor(endDate: string, now: Date, startsAt: Date = now): string {
  const day = parseIsoDate(endDate);
  if (!day) return new Date(now.getTime() + 24 * 3600 * 1000).toISOString();
  const endOfDay = new Date(day.getFullYear(), day.getMonth(), day.getDate(), 23, 59, 0);
  const cap = new Date(startsAt.getTime() + MAX_GRANT_DAYS * 24 * 3600 * 1000 - 60 * 1000);
  return (endOfDay > cap ? cap : endOfDay).toISOString();
}

export function toGrantCreate(form: GrantForm, now: Date): GrantCreate {
  return {
    grantee_email: form.email.trim(),
    role: form.role,
    categories: orderedCategories(form.categories),
    purpose: form.purpose.trim(),
    ends_at: endsAtFor(form.endDate, now),
    digest: offersDigest(form.role) && form.digest,
    ...(form.teamId ? { team_id: form.teamId } : {}),
  };
}

/** After a role change: drop the categories the new role may not hold. */
export function categoriesForRole(categories: readonly GrantableCategory[], role: GrantRole): GrantableCategory[] {
  return categories.filter((category) => roleMayHold(role, category));
}

// --- Editing an existing grant ---------------------------------------------------------------

export type GrantEditForm = Pick<GrantForm, "categories" | "purpose" | "endDate" | "digest">;

export function grantToEditForm(grant: GrantOut): GrantEditForm {
  return {
    categories: orderedCategories(grant.categories),
    purpose: grant.purpose,
    endDate: toIsoDate(new Date(grant.ends_at)),
    digest: grant.digest,
  };
}

/** The last day an edit can pick: 365 days after the grant started. */
export function editEndDateBounds(grant: Pick<GrantOut, "starts_at">, today: string): { min: string; max: string } {
  return { min: addDays(today, 1), max: addDays(toIsoDate(new Date(grant.starts_at)), MAX_GRANT_DAYS) };
}

export function validateGrantEdit(form: GrantEditForm, grant: Pick<GrantOut, "starts_at">, today: string): GrantFormErrors {
  const errors: GrantFormErrors = {};
  if (form.categories.length === 0) errors.categories = CATEGORY_ERROR;
  const purpose = validatePurpose(form.purpose);
  if (purpose) errors.purpose = purpose;
  const { min, max } = editEndDateBounds(grant, today);
  if (!isIsoDate(form.endDate) || form.endDate < min || form.endDate > max) errors.endDate = END_DATE_ERROR;
  return errors;
}

/** Only what changed; `{}` when nothing did (still a valid PATCH: it records the review). */
export function grantEditPatch(grant: GrantOut, form: GrantEditForm, now: Date): GrantPatch {
  const patch: GrantPatch = {};
  const before = orderedCategories(grant.categories);
  const after = orderedCategories(form.categories);
  if (before.join(",") !== after.join(",")) patch.categories = after;
  const purpose = form.purpose.trim();
  if (purpose !== grant.purpose) patch.purpose = purpose;
  if (form.endDate !== toIsoDate(new Date(grant.ends_at))) patch.ends_at = endsAtFor(form.endDate, now, new Date(grant.starts_at));
  if (offersDigest(grant.role) && form.digest !== grant.digest) patch.digest = form.digest;
  return patch;
}

/** True when an edit adds a category, turns the overview on or moves the end later: for a minor it needs the guardian again. */
export function editWidens(grant: GrantOut, form: GrantEditForm): boolean {
  const added = form.categories.some((category) => !grant.categories.includes(category));
  const digestOn = offersDigest(grant.role) && form.digest && !grant.digest;
  return added || digestOn || form.endDate > toIsoDate(new Date(grant.ends_at));
}
