"use client";

import Link from "next/link";
import { PLANS_LINK_LABEL, openProposalsLabel } from "@/lib/planning/copy";
import { useProposals } from "@/lib/planning/hooks";

/**
 * The way into Plans from Today: one 44px row, with "2 proposed to you" when proposals are
 * open. Neutral (no badge colour, no urgency); a failed count just leaves the label alone.
 */
export function PlansLink() {
  const proposals = useProposals();
  const count = proposals.data?.items.length ?? 0;
  return (
    <Link
      href="/plans"
      className="app-item"
      data-testid="plans-link"
    >
      <span className="app-item-icon">
        <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
          <rect x="4" y="5" width="16" height="15" rx="3" />
          <path d="M4 10h16M9 3v4M15 3v4" />
        </svg>
      </span>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="app-item-title font-medium">{PLANS_LINK_LABEL}</span>
        {count > 0 ? <span className="text-[13px] leading-[18px] text-muted">{openProposalsLabel(count)}</span> : null}
      </span>
      <svg className="app-chevron" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
        <path d="M6 3l5 5-5 5" />
      </svg>
    </Link>
  );
}
