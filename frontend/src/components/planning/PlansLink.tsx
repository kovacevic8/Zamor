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
      className="flex min-h-11 items-center justify-between gap-2 rounded-card bg-surface px-4 py-3 text-sm font-semibold shadow-card hover:bg-surface-muted"
      data-testid="plans-link"
    >
      <span>{PLANS_LINK_LABEL}</span>
      <span className="flex items-center gap-2">
        {count > 0 ? <span className="font-normal text-muted">{openProposalsLabel(count)}</span> : null}
        <span aria-hidden="true">›</span>
      </span>
    </Link>
  );
}
