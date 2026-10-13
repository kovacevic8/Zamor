/**
 * The token of an emailed link (`/verify-email#token=...`, `/reset-password#token=...`,
 * `/confirm-email-change#token=...`; docs/API.md "Email links"). It lives in the URL fragment so
 * it never reaches a server, proxy log or Referer header. The page reads it once, then removes
 * the fragment from the address bar and history with `history.replaceState`, so it is not left
 * in the tab, the back button or a bookmark. It is kept only in memory, never logged or stored.
 */

/** The `token` parameter of a fragment like `#token=abc`; null when there is none. */
export function tokenFromHash(hash: string): string | null {
  const raw = hash.startsWith("#") ? hash.slice(1) : hash;
  if (raw.length === 0) return null;
  const token = new URLSearchParams(raw).get("token");
  return token && token.trim().length > 0 ? token.trim() : null;
}

/** Reads the token from `window.location.hash` and clears the fragment (keeps path and query). */
export function takeLinkToken(): string | null {
  if (typeof window === "undefined") return null;
  const token = tokenFromHash(window.location.hash);
  if (window.location.hash.length > 0) {
    const { pathname, search } = window.location;
    window.history.replaceState(window.history.state, "", `${pathname}${search}`);
  }
  return token;
}
