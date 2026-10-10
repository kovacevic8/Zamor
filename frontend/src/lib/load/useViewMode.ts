"use client";

import { useCallback, useEffect, useState } from "react";

/** The Simple / Detailed toggle (docs/DESIGN.md section 3), remembered per screen. */
export type ViewMode = "simple" | "detailed";

export const VIEW_MODE_LABELS: Record<ViewMode, string> = { simple: "Simple", detailed: "Detailed" };

const STORAGE_PREFIX = "zamor.view.";

function storageKey(screen: string): string {
  return `${STORAGE_PREFIX}${screen}`;
}

/** Reads the remembered mode; any storage failure (private mode, quota, no window) means "simple". */
export function readViewMode(screen: string): ViewMode {
  try {
    const stored = window.localStorage.getItem(storageKey(screen));
    return stored === "detailed" ? "detailed" : "simple";
  } catch {
    return "simple";
  }
}

/** Remembers the mode; failures are ignored (the toggle still works for the session). */
export function writeViewMode(screen: string, mode: ViewMode): void {
  try {
    window.localStorage.setItem(storageKey(screen), mode);
  } catch {
    // Storage may be unavailable or full; the in-memory state is enough.
  }
}

/**
 * `[mode, setMode]` for one screen ("today", "body", "trends"). The first render is always
 * "simple" (the server cannot read localStorage); the remembered mode is applied after mount
 * so the server's markup and the browser's agree.
 */
export function useViewMode(screen: string): [ViewMode, (mode: ViewMode) => void] {
  const [mode, setModeState] = useState<ViewMode>("simple");

  useEffect(() => {
    const remembered = readViewMode(screen);
    // Applying the stored value after mount is deliberate (see above); nothing is read on the server.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setModeState(remembered);
  }, [screen]);

  const setMode = useCallback(
    (next: ViewMode) => {
      setModeState(next);
      writeViewMode(screen, next);
    },
    [screen],
  );

  return [mode, setMode];
}
