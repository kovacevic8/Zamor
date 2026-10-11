"use client";

import Link from "next/link";
import { useState } from "react";
import { InlineConfirm, StatusPill, type StatusTone } from "@/components/sharing/SharingParts";
import { Button, Card, ErrorMessage } from "@/components/ui";
import { acceptProposal, declineProposal } from "@/lib/api/endpoints";
import type { PlanStatus, PlannedSessionOut } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { useMutation } from "@/lib/phase3/hooks";
import {
  ACCEPT_AS_PLANNED_LABEL,
  ACCEPT_LABEL,
  DECLINE_LABEL,
  DECLINE_QUESTION,
  DROP_PLAN_LABEL,
  DROP_QUESTION,
  KEEP_OPEN_LABEL,
  KEEP_PLAN_LABEL,
  LOG_AS_PLANNED_LABEL,
  LOG_WITH_CHANGES_LABEL,
  OPEN_LOGGED_SESSION,
  OWN_PLAN_LINE,
  PLAN_ACTION_ERROR,
  PLAN_ALREADY_ANSWERED,
  PLAN_GONE,
  planStatusText,
  proposedByLine,
} from "@/lib/planning/copy";
import { PlanSummary } from "./PlanSummary";

export function planTone(status: PlanStatus): StatusTone {
  if (status === "accepted") return "active";
  if (status === "proposed") return "waiting";
  return "ended";
}

/** 409 and 404 on an answer, in plain words. */
export function describeAnswerError(status: number): string | null {
  if (status === 409) return PLAN_ALREADY_ANSWERED;
  if (status === 404) return PLAN_GONE;
  return null;
}

type PlanCardProps = {
  plan: PlannedSessionOut;
  /** Opens the review pre-filled with the plan ("Accept" / "Log with changes"). */
  onReview: (plan: PlannedSessionOut) => void;
  /** After an answer; `loggedSessionId` is the new session after "Accept as planned". */
  onChanged: (loggedSessionId?: string) => void;
};

/**
 * One planned session: title, date, who proposed it (or "Your own plan"), the plan's structure
 * and its status in words with a shape. While open: Accept (review first), Accept as planned and
 * Decline behind a confirmation; own plans say Log / Drop instead. Once accepted, a link to the
 * logged session.
 */
export function PlanCard({ plan, onReview, onChanged }: PlanCardProps) {
  const [confirming, setConfirming] = useState(false);
  const accept = useMutation(acceptProposal, PLAN_ACTION_ERROR, (status) => describeAnswerError(status));
  const decline = useMutation(declineProposal, PLAN_ACTION_ERROR, (status) => describeAnswerError(status));
  const headingId = `plan-${plan.id}-title`;
  const open = plan.status === "proposed";
  const sessionId = plan.accepted_session_id;

  async function handleAcceptAsPlanned() {
    const result = await accept.run(plan.id, {});
    if (result) onChanged(result.session.id);
  }

  async function handleDecline() {
    if (await decline.run(plan.id)) {
      setConfirming(false);
      onChanged();
    }
  }

  const error = accept.error ?? decline.error;
  return (
    <Card as="li" className="flex flex-col gap-3" aria-labelledby={headingId} data-testid="plan-card" data-status={plan.status}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 flex-col">
          <h3 id={headingId} className="font-semibold break-words">
            {plan.title}
          </h3>
          <p className="text-sm text-muted">
            {formatDate(plan.planned_date)} · {plan.is_own ? OWN_PLAN_LINE : proposedByLine(plan.proposed_by_display_name)}
          </p>
        </div>
        <StatusPill tone={planTone(plan.status)}>{planStatusText(plan)}</StatusPill>
      </div>
      <PlanSummary plan={plan.plan} label={`Activities in ${plan.title}`} />
      {sessionId ? (
        <Link href={`/sessions/${sessionId}`} className="inline-flex min-h-11 items-center self-start text-sm font-semibold text-primary underline-offset-2 hover:underline">
          {OPEN_LOGGED_SESSION}
        </Link>
      ) : null}
      {open && confirming ? (
        <InlineConfirm
          question={plan.is_own ? DROP_QUESTION : DECLINE_QUESTION}
          confirmLabel={plan.is_own ? DROP_PLAN_LABEL : DECLINE_LABEL}
          cancelLabel={plan.is_own ? KEEP_PLAN_LABEL : KEEP_OPEN_LABEL}
          busy={decline.busy}
          onConfirm={() => void handleDecline()}
          onCancel={() => setConfirming(false)}
        />
      ) : null}
      {open && !confirming ? (
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => onReview(plan)} aria-label={`${plan.is_own ? LOG_WITH_CHANGES_LABEL : ACCEPT_LABEL}: ${plan.title}`}>
            {plan.is_own ? LOG_WITH_CHANGES_LABEL : ACCEPT_LABEL}
          </Button>
          <Button
            variant="secondary"
            loading={accept.busy}
            onClick={() => void handleAcceptAsPlanned()}
            aria-label={`${plan.is_own ? LOG_AS_PLANNED_LABEL : ACCEPT_AS_PLANNED_LABEL}: ${plan.title}`}
          >
            {plan.is_own ? LOG_AS_PLANNED_LABEL : ACCEPT_AS_PLANNED_LABEL}
          </Button>
          <Button variant="ghost" onClick={() => setConfirming(true)} aria-label={`${plan.is_own ? DROP_PLAN_LABEL : DECLINE_LABEL}: ${plan.title}`}>
            {plan.is_own ? DROP_PLAN_LABEL : DECLINE_LABEL}
          </Button>
        </div>
      ) : null}
      {error ? <ErrorMessage>{error}</ErrorMessage> : null}
    </Card>
  );
}
