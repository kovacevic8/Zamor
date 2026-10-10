"use client";

import { useSyncExternalStore } from "react";

const subscribe = () => () => undefined;

/**
 * `false` on the server and during hydration, `true` afterwards. Use it to defer output that
 * depends on the device (locale-formatted dates and numbers, the timezone) so the server's
 * markup never disagrees with the browser's (React hydration mismatch).
 */
export function useHydrated(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
}
