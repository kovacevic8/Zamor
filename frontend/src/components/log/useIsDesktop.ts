"use client";

import { useSyncExternalStore } from "react";

/** The `lg` breakpoint of the app shell: from here the tab bar is the top bar and the dock is a corner panel. */
const QUERY = "(min-width: 1024px)";

function mediaQuery(): MediaQueryList | null {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return null;
  return window.matchMedia(QUERY);
}

function subscribe(onChange: () => void): () => void {
  const query = mediaQuery();
  if (!query || typeof query.addEventListener !== "function") return () => undefined;
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

/** True from `lg` up; false on the server, on phones and where `matchMedia` is missing. */
export function useIsDesktop(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => mediaQuery()?.matches ?? false,
    () => false,
  );
}
