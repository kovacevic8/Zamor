"use client";

import { useState } from "react";
import { InlineConfirm, StatusPill } from "@/components/sharing/SharingParts";
import { Button, Card, ErrorMessage } from "@/components/ui";
import { withdrawGroupPlan } from "@/lib/api/endpoints";
import type { GroupPlanOut, GroupRecipientOut } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { useMutation } from "@/lib/phase3/hooks";
import {
  COMPARE_LABEL,
  HIDE_COMPARE_LABEL,
  KEEP_PROPOSAL_LABEL,
  NO_LONGER_SHARED,
  PLAN_ACTION_ERROR,
  WITHDRAWN_NOTE,
  WITHDRAW_LABEL,
  WITHDRAW_QUESTION,
  recipientStatusText,
} from "@/lib/planning/copy";
import { PlanSummary } from "./PlanSummary";
import { planTone } from "./PlanCard";
import { PlannedVsActualPanel } from "./PlannedVsActualCard";

function RecipientRow({ recipient, canCompare }: { recipient: GroupRecipientOut; canCompare: boolean }) {
  const [comparing, setComparing] = useState(false);
  const name = recipient.display_name ?? NO_LONGER_SHARED;
  const shown = recipient.status !== null && recipient.display_name !== null;
  const compareId = `compare-${recipient.planned_session_id}`;
  return (
    <li className="flex flex-col gap-2 rounded-lg border border-border px-3 py-2" data-testid="recipient" data-status={recipient.status ?? "hidden"}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className={shown ? "text-sm font-medium" : "text-sm text-muted"}>{name}</span>
        {shown && recipient.status ? (
          <StatusPill tone={planTone(recipient.status)}>{recipientStatusText(recipient)}</StatusPill>
        ) : null}
      </div>
      {shown && recipient.status === "accepted" && canCompare ? (
        <>
          <Button
            variant="ghost"
            className="self-start px-2 text-sm"
            aria-expanded={comparing}
            aria-controls={compareId}
            aria-label={`${comparing ? HIDE_COMPARE_LABEL : COMPARE_LABEL}: ${name}`}
            onClick={() => setComparing((value) => !value)}
          >
            {comparing ? HIDE_COMPARE_LABEL : COMPARE_LABEL}
          </Button>
          <div id={compareId}>{comparing ? <PlannedVsActualPanel planId={recipient.planned_session_id} idPrefix={compareId} /> : null}</div>
        </>
      ) : null}
    </li>
  );
}

/**
 * One group proposal on the coach's side: title, date, the plan's structure and each recipient
 * with their answer. A recipient who no longer shares training reads "No longer shared" (the API
 * returns no name or status). "Planned vs logged" for an accepted copy when the athlete shares
 * Load with the coach. Withdraw closes the unanswered copies, behind a confirmation.
 */
export function GroupCard({
  group,
  loadAthleteIds,
  onChanged,
}: {
  group: GroupPlanOut;
  /** Athletes who currently share Load with the caller (the comparison needs it). */
  loadAthleteIds: ReadonlySet<string>;
  onChanged: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const withdraw = useMutation(withdrawGroupPlan, PLAN_ACTION_ERROR);
  const headingId = `group-${group.id}-title`;
  const hasOpen = group.recipients.some((recipient) => recipient.status === "proposed");
  const canWithdraw = group.withdrawn_at === null && hasOpen;

  async function handleWithdraw() {
    if (await withdraw.run(group.id)) {
      setConfirming(false);
      onChanged();
    }
  }

  return (
    <Card as="li" className="flex flex-col gap-3" aria-labelledby={headingId} data-testid="group-card">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 flex-col">
          <h3 id={headingId} className="font-semibold break-words">
            {group.title}
          </h3>
          <p className="text-sm text-muted">{formatDate(group.planned_date)}</p>
        </div>
        {group.withdrawn_at ? <StatusPill tone="ended">{WITHDRAWN_NOTE}</StatusPill> : null}
      </div>
      <PlanSummary plan={group.plan} label={`Activities in ${group.title}`} />
      <ul className="flex flex-col gap-2" aria-label={`Athletes for ${group.title}`}>
        {group.recipients.map((recipient) => (
          <RecipientRow key={recipient.planned_session_id} recipient={recipient} canCompare={loadAthleteIds.has(recipient.athlete_id)} />
        ))}
      </ul>
      {canWithdraw && confirming ? (
        <InlineConfirm
          question={WITHDRAW_QUESTION}
          confirmLabel={WITHDRAW_LABEL}
          cancelLabel={KEEP_PROPOSAL_LABEL}
          busy={withdraw.busy}
          onConfirm={() => void handleWithdraw()}
          onCancel={() => setConfirming(false)}
        />
      ) : null}
      {canWithdraw && !confirming ? (
        <div>
          <Button variant="ghost" onClick={() => setConfirming(true)} aria-label={`${WITHDRAW_LABEL}: ${group.title}`}>
            {WITHDRAW_LABEL}
          </Button>
        </div>
      ) : null}
      {withdraw.error ? <ErrorMessage>{withdraw.error}</ErrorMessage> : null}
    </Card>
  );
}
