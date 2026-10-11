"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { todayIso } from "@/components/auth/validation";
import { useOptionalAthlete } from "@/components/layout/AthleteProvider";
import { Button, Card, ErrorMessage, Input, PageTitle, Spinner } from "@/components/ui";
import { approveGuardianGrant, cancelGuardianSideLink, redeemGuardianCode, revokeGuardianGrant } from "@/lib/api/endpoints";
import type { GuardianGrantView, GuardianMinorOut } from "@/lib/api/types";
import { formatDate, formatDateTime } from "@/lib/format";
import { toIsoDate } from "@/lib/load/week";
import { GUARDIAN_LINK_STATUS_LABELS } from "@/lib/labels";
import { useMutation } from "@/lib/phase3/hooks";
import { isMinorOn } from "@/lib/sharing/age";
import {
  ACTIVE_SHARING_HEADING,
  APPROVE_LABEL,
  CANCEL_LINK_LABEL,
  COOLING_OFF_NOTE,
  DECLINE_LABEL,
  GUARDIAN_ACTION_ERROR,
  GUARDIAN_DIGEST_NOTE,
  GUARDIAN_INTRO,
  GUARDIAN_LIMIT_MESSAGE,
  GUARDIAN_TITLE,
  KEEP_LINK_LABEL,
  KEEP_SHARING_LABEL,
  LINKED_ATHLETES_HEADING,
  NEEDS_APPROVAL_HEADING,
  NO_LINKED_ATHLETES,
  NO_SHARING_TO_REVIEW,
  REDEEM_CODE_HINT,
  REDEEM_CODE_LABEL,
  REDEEM_EMPTY_ERROR,
  REDEEM_ERROR,
  REDEEM_HEADING,
  REDEEM_LABEL,
  REDEEM_MINOR_NOTE,
  REDEEM_NOT_FOUND,
  REVOKE_LABEL,
  SEE_SHARED_WITH_YOU,
  activeFromText,
  declineQuestion,
  redeemRateLimitedMessage,
  endsOnText,
  guardianCancelQuestion,
  guardianGrantLine,
  revokeQuestion,
  waitingForAcceptText,
} from "@/lib/sharing/copy";
import { useGuardianMinors } from "@/lib/sharing/hooks";
import { useHydrated } from "@/lib/useHydrated";
import { GuardianProposals } from "@/components/planning/GuardianProposals";
import { CategoryChips, InlineConfirm, StatusPill } from "./SharingParts";

function GrantRow({ grant, onChanged }: { grant: GuardianGrantView; onChanged: () => void }) {
  const [confirming, setConfirming] = useState(false);
  const approve = useMutation(approveGuardianGrant, GUARDIAN_ACTION_ERROR);
  const revoke = useMutation(revokeGuardianGrant, GUARDIAN_ACTION_ERROR);
  const pending = grant.status === "pending_guardian";
  const line = guardianGrantLine(grant.grantee_display_name, grant.role);

  async function handleApprove() {
    if (await approve.run(grant.id)) onChanged();
  }

  async function handleRevoke() {
    if (await revoke.run(grant.id)) {
      setConfirming(false);
      onChanged();
    }
  }

  return (
    <li className="flex flex-col gap-2 rounded-card border border-border p-3" data-testid="guardian-grant" data-status={grant.status}>
      <p className="font-semibold">{line}</p>
      <CategoryChips categories={grant.categories} label={`Shared with ${grant.grantee_display_name}`} />
      <p className="text-sm text-muted">{endsOnText(formatDate(toIsoDate(new Date(grant.ends_at))), false)}</p>
      {grant.digest ? <p className="text-sm">{GUARDIAN_DIGEST_NOTE}</p> : null}
      {confirming ? (
        <InlineConfirm
          question={pending ? declineQuestion(grant.grantee_display_name) : revokeQuestion(grant.grantee_display_name)}
          confirmLabel={pending ? DECLINE_LABEL : REVOKE_LABEL}
          cancelLabel={KEEP_SHARING_LABEL}
          busy={revoke.busy}
          onConfirm={() => void handleRevoke()}
          onCancel={() => setConfirming(false)}
        />
      ) : (
        <div className="flex flex-wrap gap-2">
          {pending ? (
            <Button loading={approve.busy} onClick={() => void handleApprove()} aria-label={`${APPROVE_LABEL}: ${line}`}>
              {APPROVE_LABEL}
            </Button>
          ) : null}
          <Button variant={pending ? "secondary" : "ghost"} onClick={() => setConfirming(true)} aria-label={`${pending ? DECLINE_LABEL : REVOKE_LABEL}: ${line}`}>
            {pending ? DECLINE_LABEL : REVOKE_LABEL}
          </Button>
        </div>
      )}
      {approve.error ?? revoke.error ? <ErrorMessage>{approve.error ?? revoke.error}</ErrorMessage> : null}
    </li>
  );
}

function MinorCard({ minor, hydrated, onChanged }: { minor: GuardianMinorOut; hydrated: boolean; onChanged: () => void }) {
  const [confirming, setConfirming] = useState(false);
  const cancel = useMutation(cancelGuardianSideLink, GUARDIAN_ACTION_ERROR);
  const pending = minor.grants.filter((grant) => grant.status === "pending_guardian");
  const active = minor.grants.filter((grant) => grant.status === "active");
  const headingId = `minor-${minor.link_id}`;

  async function handleCancel() {
    if (await cancel.run(minor.link_id)) {
      setConfirming(false);
      onChanged();
    }
  }

  return (
    <Card as="li" className="flex flex-col gap-3" aria-labelledby={headingId} data-testid="linked-minor" data-status={minor.status}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 id={headingId} className="font-semibold">
          {minor.minor_display_name}
        </h3>
        <StatusPill tone={minor.status === "active" ? "active" : "waiting"}>{GUARDIAN_LINK_STATUS_LABELS[minor.status]}</StatusPill>
      </div>
      {minor.status === "pending_acceptance" ? <p className="text-sm">{waitingForAcceptText(minor.minor_display_name)}</p> : null}
      {minor.status === "cooling_off" && minor.active_from && hydrated ? (
        <p className="text-sm" data-testid="cooling-off-status">
          <span className="font-semibold">{activeFromText(formatDateTime(minor.active_from))}</span>. {COOLING_OFF_NOTE}
        </p>
      ) : null}
      {minor.status === "active" ? (
        <>
          <section aria-label={`${NEEDS_APPROVAL_HEADING}, ${minor.minor_display_name}`} className="flex flex-col gap-2">
            <h4 className="text-sm font-bold">{NEEDS_APPROVAL_HEADING}</h4>
            {pending.length === 0 ? <p className="text-sm text-muted">{NO_SHARING_TO_REVIEW}</p> : null}
            {pending.length > 0 ? (
              <ul className="flex flex-col gap-2">
                {pending.map((grant) => (
                  <GrantRow key={`${grant.id}:${grant.status}`} grant={grant} onChanged={onChanged} />
                ))}
              </ul>
            ) : null}
          </section>
          {active.length > 0 ? (
            <section aria-label={`${ACTIVE_SHARING_HEADING}, ${minor.minor_display_name}`} className="flex flex-col gap-2">
              <h4 className="text-sm font-bold">{ACTIVE_SHARING_HEADING}</h4>
              <ul className="flex flex-col gap-2">
                {active.map((grant) => (
                  <GrantRow key={`${grant.id}:${grant.status}`} grant={grant} onChanged={onChanged} />
                ))}
              </ul>
            </section>
          ) : null}
          <GuardianProposals minorId={minor.minor_athlete_id} minorName={minor.minor_display_name} />
          <Link href="/shared" className="inline-flex min-h-11 items-center self-start text-sm font-semibold text-primary underline-offset-2 hover:underline">
            {SEE_SHARED_WITH_YOU}
          </Link>
        </>
      ) : null}
      {confirming ? (
        <InlineConfirm
          question={guardianCancelQuestion(minor.minor_display_name)}
          confirmLabel={CANCEL_LINK_LABEL}
          cancelLabel={KEEP_LINK_LABEL}
          busy={cancel.busy}
          onConfirm={() => void handleCancel()}
          onCancel={() => setConfirming(false)}
        />
      ) : (
        <div>
          <Button variant="ghost" onClick={() => setConfirming(true)} aria-label={`${CANCEL_LINK_LABEL} with ${minor.minor_display_name}`}>
            {CANCEL_LINK_LABEL}
          </Button>
        </div>
      )}
      {cancel.error ? <ErrorMessage>{cancel.error}</ErrorMessage> : null}
    </Card>
  );
}

/**
 * Guardian (`/guardian`): redeem a minor's code, the linked minors with their link status, and
 * (while a link is active) the minor's coach / S&C / physio sharing to approve, decline or stop.
 * A guardian never creates sharing for the minor and sees no data here; what the minor shares
 * with them is under "Shared with you".
 */
export function GuardianScreen() {
  const athlete = useOptionalAthlete();
  const hydrated = useHydrated();
  const isMinor = athlete ? isMinorOn(athlete, hydrated ? todayIso() : null) : false;
  const minors = useGuardianMinors();
  const [code, setCode] = useState("");
  const [codeError, setCodeError] = useState<string | undefined>(undefined);
  const redeem = useMutation(redeemGuardianCode, REDEEM_ERROR, (status, errorCode, error) => {
    if (status === 404) return REDEEM_NOT_FOUND;
    if (status === 429) return redeemRateLimitedMessage(error.retryAfter);
    if (errorCode === "guardian_limit") return GUARDIAN_LIMIT_MESSAGE;
    return null;
  });

  async function handleRedeem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (code.trim().length === 0) {
      setCodeError(REDEEM_EMPTY_ERROR);
      document.getElementById("guardian-code")?.focus();
      return;
    }
    setCodeError(undefined);
    if (await redeem.run(code.trim())) {
      setCode("");
      minors.reload();
    }
  }

  const items = minors.data?.items ?? [];

  return (
    <div className="flex flex-col gap-6">
      <PageTitle>{GUARDIAN_TITLE}</PageTitle>
      <p className="text-sm text-muted">{GUARDIAN_INTRO}</p>

      <section aria-labelledby="redeem-heading" className="flex flex-col gap-3">
        <h2 id="redeem-heading" className="text-lg font-bold">
          {REDEEM_HEADING}
        </h2>
        {isMinor ? (
          <p className="text-sm">{REDEEM_MINOR_NOTE}</p>
        ) : (
          <form onSubmit={(event) => void handleRedeem(event)} noValidate className="flex flex-col gap-3">
            <Input
              id="guardian-code"
              label={REDEEM_CODE_LABEL}
              hint={REDEEM_CODE_HINT}
              autoComplete="off"
              autoCapitalize="characters"
              spellCheck={false}
              maxLength={32}
              value={code}
              error={codeError}
              onChange={(event) => {
                setCode(event.target.value);
                redeem.clearError();
              }}
            />
            {redeem.error ? <ErrorMessage>{redeem.error}</ErrorMessage> : null}
            <div>
              <Button type="submit" loading={redeem.busy}>
                {REDEEM_LABEL}
              </Button>
            </div>
          </form>
        )}
      </section>

      <section aria-labelledby="linked-heading" className="flex flex-col gap-3">
        <h2 id="linked-heading" className="text-lg font-bold">
          {LINKED_ATHLETES_HEADING}
        </h2>
        {minors.loading ? <Spinner label="Fetching your links" /> : null}
        {minors.error ? <ErrorMessage>{minors.error}</ErrorMessage> : null}
        {minors.data && items.length === 0 ? <p className="text-sm">{NO_LINKED_ATHLETES}</p> : null}
        {items.length > 0 ? (
          <ul className="flex flex-col gap-3" aria-label={LINKED_ATHLETES_HEADING}>
            {items.map((minor) => (
              <MinorCard key={`${minor.link_id}:${minor.status}`} minor={minor} hydrated={hydrated} onChanged={minors.reload} />
            ))}
          </ul>
        ) : null}
      </section>
    </div>
  );
}
