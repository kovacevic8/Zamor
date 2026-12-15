import Link from "next/link";
import { cn } from "@/lib/cn";
import { SCIENCE_LINK_LABEL, scienceHref, type ScienceAnchor } from "@/lib/load/method";

/**
 * The one quiet link from a screen or a sheet to the Science page ("How Zamor works"), where the
 * method, the evidence and the limits are written down once (owner, 2026-12-03). A 44px target.
 */
export function ScienceLink({ anchor, className }: { anchor?: ScienceAnchor; className?: string }) {
  return (
    <Link
      href={scienceHref(anchor)}
      className={cn("inline-flex min-h-11 items-center gap-1 self-start text-[13px] leading-[18px] text-[var(--app-link)] underline-offset-2 hover:underline", className)}
      data-testid="science-link"
    >
      {SCIENCE_LINK_LABEL}
      <span aria-hidden="true">&rsaquo;</span>
    </Link>
  );
}
