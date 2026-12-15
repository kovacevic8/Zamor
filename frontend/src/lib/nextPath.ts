/**
 * The `next` query parameter carried through `/login?next=/history`. Only same-origin absolute
 * paths are honoured so the parameter can never redirect to another site.
 */
export const DEFAULT_AFTER_LOGIN = "/today";

export function safeNextPath(value: string | null | undefined): string {
  if (!value) return DEFAULT_AFTER_LOGIN;
  if (!value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) {
    return DEFAULT_AFTER_LOGIN;
  }
  if (/[\r\n]/.test(value)) return DEFAULT_AFTER_LOGIN;
  // Never bounce back into the auth screens.
  if (value === "/login" || value === "/signup" || value.startsWith("/login?") || value.startsWith("/signup?")) {
    return DEFAULT_AFTER_LOGIN;
  }
  return value;
}

/** Reads `next` from the current location. Client-only; returns the default on the server. */
export function nextPathFromLocation(): string {
  if (typeof window === "undefined") return DEFAULT_AFTER_LOGIN;
  return safeNextPath(new URLSearchParams(window.location.search).get("next"));
}

/**
 * Phase 7b: the `next` the person was sent with, or null when there was none (or it was not a
 * safe same-origin path). Signup and login then pick the home for the account's `primary_use`.
 */
export function explicitNextPath(): string | null {
  if (typeof window === "undefined") return null;
  const raw = new URLSearchParams(window.location.search).get("next");
  if (!raw) return null;
  const safe = safeNextPath(raw);
  return safe === DEFAULT_AFTER_LOGIN && raw !== DEFAULT_AFTER_LOGIN ? null : safe;
}
