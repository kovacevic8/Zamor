/**
 * Build-time public settings (frontend/README.md "Public contact settings"). `NEXT_PUBLIC_*`
 * values are inlined into the client bundle by `next build`, so they must never hold a secret
 * and changing one needs a rebuild. Unset, empty or malformed values are `null`, and the line
 * that would show them is hidden rather than showing a placeholder.
 */

const EMAIL_PATTERN = /^[^\s@<>"'()]+@[^\s@<>"'()]+\.[^\s@<>"'()]+$/;
/** Instagram usernames: letters, digits, dots and underscores, at most 30 characters. */
const INSTAGRAM_PATTERN = /^[A-Za-z0-9._]{1,30}$/;

/** A plausible email address, trimmed; anything else is null. */
export function publicEmail(value: string | undefined | null): string | null {
  const trimmed = value?.trim() ?? "";
  return EMAIL_PATTERN.test(trimmed) && trimmed.length <= 254 ? trimmed : null;
}

/** An Instagram username without the leading "@"; anything else is null. */
export function instagramHandle(value: string | undefined | null): string | null {
  const trimmed = (value?.trim() ?? "").replace(/^@/, "");
  return INSTAGRAM_PATTERN.test(trimmed) ? trimmed : null;
}

/** The profile URL for a validated handle. */
export function instagramUrl(handle: string): string {
  return `https://www.instagram.com/${encodeURIComponent(handle)}/`;
}

// Written out literally: Next.js only inlines `process.env.NEXT_PUBLIC_<NAME>` member accesses.
/** Where an athlete writes about their data (waitlist removal, privacy questions). */
export const PRIVACY_CONTACT_EMAIL: string | null = publicEmail(process.env.NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL);
/** The campaign's Instagram account, shown in the landing footer. */
export const INSTAGRAM_HANDLE: string | null = instagramHandle(process.env.NEXT_PUBLIC_INSTAGRAM_HANDLE);
