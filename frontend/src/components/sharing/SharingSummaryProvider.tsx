"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useRef, type ReactNode } from "react";
import type { SharingSummary } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { sharedWithLabel } from "@/lib/sharing/copy";
import { useSharingSummaryRequest } from "@/lib/sharing/hooks";

type SummaryContextValue = { summary: SharingSummary | null; refresh: () => void };

const SummaryContext = createContext<SummaryContextValue | null>(null);

/**
 * Loads `GET /sharing/summary` once for the signed-in shell, and again after each navigation
 * and whenever a screen changes a grant (`refresh`), so "Shared with N people" stays current
 * in the header, on You and on Sharing (decision 6: shown whenever a grant is active).
 */
export function SharingSummaryProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const request = useSharingSummaryRequest("summary");
  const { reload } = request;
  const first = useRef(true);

  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    reload();
  }, [pathname, reload]);

  return <SummaryContext.Provider value={{ summary: request.data, refresh: reload }}>{children}</SummaryContext.Provider>;
}

/**
 * The summary from the provider, or (outside it, e.g. a screen rendered alone in a unit test)
 * fetched by the caller itself.
 */
export function useSharingSummary(): SummaryContextValue {
  const context = useContext(SummaryContext);
  const own = useSharingSummaryRequest(context ? null : "summary");
  const ownReload = own.reload;
  const refreshOwn = useCallback(() => ownReload(), [ownReload]);
  if (context) return context;
  return { summary: own.data, refresh: refreshOwn };
}

/**
 * "Shared with 2 people", a link to Sharing. Renders nothing while the count is 0 or unknown:
 * not sharing is the default and needs no badge.
 */
export function SharedWithIndicator({ className }: { className?: string }) {
  const { summary } = useSharingSummary();
  const count = summary?.shared_with_count ?? 0;
  if (count <= 0) return null;
  return (
    <Link
      href="/you/sharing"
      className={cn(
        "inline-flex min-h-11 items-center gap-1.5 rounded-full text-sm font-semibold text-primary underline-offset-2 hover:underline",
        className,
      )}
      data-testid="shared-with-indicator"
    >
      <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true" focusable="false">
        <circle cx="9" cy="8" r="3" />
        <circle cx="17" cy="9" r="2.5" />
        <path d="M3 19c0-3 3-5 6-5s6 2 6 5" />
        <path d="M15 14.5c2.5 0 5 1.5 5 4.5" />
      </svg>
      <span>{sharedWithLabel(count)}</span>
    </Link>
  );
}
