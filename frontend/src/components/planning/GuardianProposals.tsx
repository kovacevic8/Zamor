"use client";

import { StatusPill } from "@/components/sharing/SharingParts";
import { Button, ErrorMessage, Spinner } from "@/components/ui";
import { formatDate } from "@/lib/format";
import { PLAN_STATUS_LABELS } from "@/lib/labels";
import {
  GUARDIAN_PROPOSALS_INTRO,
  NO_GUARDIAN_PROPOSALS,
  proposalsSentTo,
  proposedByLine,
} from "@/lib/planning/copy";
import { useGuardianProposals } from "@/lib/planning/hooks";
import { planTone } from "./PlanCard";
import { PlanSummary } from "./PlanSummary";

/**
 * "Proposals sent to <name>" on the guardian's card for an actively linked minor: every planned
 * session any account proposed to them (coach, title, date, status, plan structure), read-only.
 * It is the proposer's own text copied to the guardian, so no grant from the minor is needed.
 */
export function GuardianProposals({ minorId, minorName }: { minorId: string; minorName: string }) {
  const proposals = useGuardianProposals(minorId);
  const heading = proposalsSentTo(minorName);
  const items = proposals.data && !proposals.data.notShared ? proposals.data.data.items : [];
  return (
    <section aria-label={heading} className="flex flex-col gap-2" data-testid="guardian-proposals">
      <h4 className="text-sm font-bold">{heading}</h4>
      <p className="text-xs text-muted">{GUARDIAN_PROPOSALS_INTRO}</p>
      {proposals.loading ? <Spinner label="Fetching proposals" /> : null}
      {proposals.error ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{proposals.error}</ErrorMessage>
          <div>
            <Button variant="secondary" onClick={proposals.reload}>
              Try again
            </Button>
          </div>
        </div>
      ) : null}
      {proposals.data && items.length === 0 ? <p className="text-sm text-muted">{NO_GUARDIAN_PROPOSALS}</p> : null}
      {items.length > 0 ? (
        <ul className="flex flex-col gap-2" aria-label={heading}>
          {items.map((proposal) => (
            <li key={proposal.id} className="flex flex-col gap-2 rounded-card border border-border p-3" data-testid="guardian-proposal" data-status={proposal.status}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex min-w-0 flex-col">
                  <p className="font-semibold break-words">{proposal.title}</p>
                  <p className="text-sm text-muted">
                    {formatDate(proposal.planned_date)} · {proposedByLine(proposal.proposed_by_display_name)}
                  </p>
                </div>
                <StatusPill tone={planTone(proposal.status)}>{PLAN_STATUS_LABELS[proposal.status]}</StatusPill>
              </div>
              <PlanSummary plan={proposal.plan} label={`Activities in ${proposal.title}`} />
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
