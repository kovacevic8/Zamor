"use client";

import { useSyncExternalStore } from "react";

/** The shell's desktop breakpoint (Tailwind `lg`): sidebar from here, bottom navigation below. */
export const DESKTOP_QUERY = "(min-width: 1024px)";

function canMatch(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function";
}

/**
 * True while the media query matches. False on the server, during hydration and where
 * `matchMedia` does not exist (jsdom), so the mobile layout is the default everywhere.
 */
export function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    (onChange) => {
      if (!canMatch()) return () => {};
      const list = window.matchMedia(query);
      list.addEventListener("change", onChange);
      return () => list.removeEventListener("change", onChange);
    },
    () => (canMatch() ? window.matchMedia(query).matches : false),
    () => false,
  );
}

/** True at the desktop breakpoint, where the shell shows the sidebar. */
export function useIsDesktop(): boolean {
  return useMediaQuery(DESKTOP_QUERY);
}
