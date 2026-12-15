import Link from "next/link";
import { cn } from "@/lib/cn";

/** The words of every link to the method page (`/science`, "Science"). */
export const SCIENCE_LINK_LABEL = "How Zamor works";

export type ScienceAnchor = "session-load" | "body-regions" | "muscles-tendons" | "levels" | "trends" | "limits" | "sources";

export function scienceHref(anchor?: ScienceAnchor): string {
  return anchor ? `/science#${anchor}` : "/science";
}

/**
 * The one quiet link from a screen to the method, the evidence and the limits (trim of
 * 2026-12-03): screens carry no method text of their own.
 */
export function ScienceLink({ anchor, className }: { anchor?: ScienceAnchor; className?: string }) {
  return (
    <Link
      href={scienceHref(anchor)}
      className={cn("inline-flex min-h-11 items-center self-start text-sm text-muted underline-offset-2 hover:text-foreground hover:underline", className)}
      data-testid="science-link"
    >
      {SCIENCE_LINK_LABEL}
    </Link>
  );
}
