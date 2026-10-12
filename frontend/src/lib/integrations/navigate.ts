/**
 * Leaves the app for a provider's consent page (docs/API.md "Connections": the client navigates
 * with `window.location.assign`). A module of its own so unit tests can replace it.
 */
export function goToProvider(url: string): void {
  window.location.assign(url);
}

/** Removes the callback's `connected`, `error` and `provider` query parameters from the address bar. */
export function cleanCallbackQuery(): void {
  const url = new URL(window.location.href);
  for (const key of ["connected", "error", "provider"]) url.searchParams.delete(key);
  const query = url.searchParams.toString();
  window.history.replaceState(window.history.state, "", `${url.pathname}${query ? `?${query}` : ""}${url.hash}`);
}
