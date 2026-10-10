/**
 * Client-side pre-check of the early-access form. The server stays authoritative (it validates
 * the email and requires `age_confirmed`); this only saves a round trip and gives the field an
 * inline message. The age box is a self-declaration, not verification (docs/SAFETY_AND_LANGUAGE.md).
 */
import { WAITLIST_COPY, type WaitlistField } from "./joinWaitlist";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export type WaitlistFormInput = { email: string; ageConfirmed: boolean };

export type WaitlistFieldErrors = Partial<Record<WaitlistField, string>>;

export type WaitlistValidation =
  | { ok: true; values: { email: string; ageConfirmed: true } }
  | { ok: false; errors: WaitlistFieldErrors };

export function normalizeWaitlistEmail(raw: string): string {
  return raw.trim().toLowerCase();
}

export function isValidWaitlistEmail(raw: string): boolean {
  return EMAIL.test(normalizeWaitlistEmail(raw));
}

export function validateWaitlist(input: WaitlistFormInput): WaitlistValidation {
  const errors: WaitlistFieldErrors = {};
  const email = normalizeWaitlistEmail(input.email);
  if (!isValidWaitlistEmail(email)) errors.email = WAITLIST_COPY.invalidEmail;
  if (!input.ageConfirmed) errors.ageConfirmed = WAITLIST_COPY.ageRequired;
  if (errors.email || errors.ageConfirmed) return { ok: false, errors };
  return { ok: true, values: { email, ageConfirmed: true } };
}
