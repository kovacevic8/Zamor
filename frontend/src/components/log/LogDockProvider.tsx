"use client";

import { usePathname } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useId, useMemo, useRef, useState, type ReactNode, type RefObject } from "react";
import { LOG_ANCHOR_ID } from "./copy";
import { useLogFlow, type LogFlow } from "./useLogFlow";

type LogDockContextValue = {
  open: boolean;
  /** Opens the panel and moves focus into it (the text box while composing). */
  openLog: () => void;
  closeLog: () => void;
  /** The logging flow's state; it outlives the panel and the screen. */
  flow: LogFlow;
  /** The panel's element id, for `aria-controls` on whatever opens it. */
  panelId: string;
  launcherRef: RefObject<HTMLButtonElement | null>;
  /** Bumped by every `openLog()`, so the panel focuses again when it is already open. */
  focusRequest: number;
  /** The voice "listening" screen is open: the launcher steps back. */
  listening: boolean;
  setListening: (listening: boolean) => void;
  /** A screen is itself a full-page review (building or accepting a plan): the launcher steps back. */
  pageReviewOpen: boolean;
  registerPageReview: () => () => void;
};

const LogDockContext = createContext<LogDockContextValue | null>(null);

/**
 * Holds the log dock's state for the whole signed-in shell (docs/DESIGN.md section 16.17): the
 * logging flow (`useLogFlow`) and whether the panel is open. Mounted once in
 * `app/(app)/layout.tsx`, above the top bar, the screens and the tab bar, so `openLog()` works
 * from all of them and what was typed survives moving between screens. Old links to
 * `/today#log` still work: arriving with that hash opens the panel.
 */
export function LogDockProvider({ children }: { children: ReactNode }) {
  const flow = useLogFlow();
  const pathname = usePathname();
  const panelId = useId();
  const launcherRef = useRef<HTMLButtonElement | null>(null);
  const [open, setOpen] = useState(false);
  const [focusRequest, setFocusRequest] = useState(0);
  const [listening, setListening] = useState(false);
  const [pageReviews, setPageReviews] = useState(0);
  const { refreshDate } = flow;

  const openLog = useCallback(() => {
    refreshDate();
    setOpen(true);
    setFocusRequest((n) => n + 1);
  }, [refreshDate]);
  const closeLog = useCallback(() => setOpen(false), []);

  // `/today#log` (old links, the supporter home, Trends): open on arrival at a screen and on a
  // later hash change. The latest `openLog` is read through a ref so the effect runs per screen.
  const openLogRef = useRef(openLog);
  useEffect(() => {
    openLogRef.current = openLog;
  }, [openLog]);
  useEffect(() => {
    const openIfRequested = () => {
      if (window.location.hash === `#${LOG_ANCHOR_ID}`) openLogRef.current();
    };
    openIfRequested();
    window.addEventListener("hashchange", openIfRequested);
    return () => window.removeEventListener("hashchange", openIfRequested);
  }, [pathname]);

  const registerPageReview = useCallback(() => {
    setPageReviews((n) => n + 1);
    return () => setPageReviews((n) => Math.max(0, n - 1));
  }, []);

  const value = useMemo<LogDockContextValue>(
    () => ({ open, openLog, closeLog, flow, panelId, launcherRef, focusRequest, listening, setListening, pageReviewOpen: pageReviews > 0, registerPageReview }),
    [open, openLog, closeLog, flow, panelId, focusRequest, listening, pageReviews, registerPageReview],
  );
  return <LogDockContext.Provider value={value}>{children}</LogDockContext.Provider>;
}

/** The dock's own view of the context; throws outside the provider. */
export function useLogDockState(): LogDockContextValue {
  const value = useContext(LogDockContext);
  if (!value) throw new Error("useLogDockState must be used inside <LogDockProvider>");
  return value;
}

const noop = () => undefined;

/**
 * What the rest of the app needs: `openLog()` (the tab bar's "+", the top bar's button), whether
 * the panel is open and its id. Outside the provider (component tests of a single piece)
 * `openLog` does nothing and `available` is false.
 */
export function useLogDock(): { available: boolean; open: boolean; openLog: () => void; closeLog: () => void; panelId: string | undefined; waiting: boolean } {
  const value = useContext(LogDockContext);
  if (!value) return { available: false, open: false, openLog: noop, closeLog: noop, panelId: undefined, waiting: false };
  return { available: true, open: value.open, openLog: value.openLog, closeLog: value.closeLog, panelId: value.panelId, waiting: value.flow.waiting };
}

/**
 * Called by a screen that is itself a full-page review (building a plan, accepting one): while
 * it is mounted the launcher is not shown. A no-op outside the provider.
 */
export function usePageReview(active: boolean): void {
  const register = useContext(LogDockContext)?.registerPageReview;
  useEffect(() => {
    if (!active || !register) return;
    return register();
  }, [active, register]);
}

/** True while a full-page review is on the screen (the dock then uses its own element ids). */
export function usePageReviewOpen(): boolean {
  return useContext(LogDockContext)?.pageReviewOpen ?? false;
}
