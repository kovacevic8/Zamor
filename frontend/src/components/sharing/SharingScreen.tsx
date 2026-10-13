"use client";

import Link from "next/link";
import { useState } from "react";
import { todayIso } from "@/components/auth/validation";
import { useOptionalAthlete } from "@/components/layout/AthleteProvider";
import { Button, ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import { isMinorOn } from "@/lib/sharing/age";
import {
  ACCESS_HISTORY_LINK,
  GRANTS_HEADING,
  GUARDIAN_SCREEN_LINK,
  INVITATION_SENT_MESSAGE,
  NOT_SHARING_MESSAGE,
  NO_PRESSURE_LINE,
  PAST_GRANTS_HEADING,
  SHARED_WITH_ME_LINK,
  SHARE_WITH_SOMEONE_LABEL,
  SHARING_INTRO,
  SHARING_TITLE,
  sharedWithLabel,
  waitingToAcceptLabel,
} from "@/lib/sharing/copy";
import { useGrants } from "@/lib/sharing/hooks";
import { useHydrated } from "@/lib/useHydrated";
import { GrantCard, isLiveGrant } from "./GrantCard";
import { GrantForm } from "./GrantForm";
import { GuardianLinkSection } from "./GuardianLinkSection";
import { useSharingSummary } from "./SharingSummaryProvider";

export const SHARING_LINK_CLASS =
  "flex min-h-11 items-center justify-between rounded-card bg-surface px-4 py-3 text-sm font-semibold shadow-card hover:bg-surface-muted";

/**
 * Sharing (`/you/sharing`, Phase 5): who the athlete shares with, what, why and until when,
 * with edit, review and stop on each; "Share with someone" (closed until asked for, so nothing
 * on the screen nudges towards sharing); for an athlete under 18 the guardian link; links to
 * the access history, to athletes sharing with the caller and (adults) to the Guardian screen.
 */
export function SharingScreen() {
  const athlete = useOptionalAthlete();
  const hydrated = useHydrated();
  const today = hydrated ? todayIso() : null;
  const isMinor = athlete ? isMinorOn(athlete, today) : false;
  const grants = useGrants();
  const { summary, refresh } = useSharingSummary();
  const [creating, setCreating] = useState(false);
  const [sent, setSent] = useState(false);

  function handleChanged() {
    grants.reload();
    refresh();
  }

  const items = grants.data?.items ?? [];
  const live = items.filter(isLiveGrant);
  const past = items.filter((grant) => grant.status === "revoked" || grant.status === "expired" || grant.status === "declined");
  // Only accepted, active sharing counts as "Shared with N"; unanswered invitations are shown apart.
  const count = summary?.shared_with_count ?? null;
  const waiting = summary?.pending_acceptance_count ?? 0;

  return (
    <div className="flex flex-col gap-6">
      <PageTitle>{SHARING_TITLE}</PageTitle>
      <div className="flex flex-col gap-2">
        {count !== null && count > 0 ? (
          <p className="text-base font-semibold" data-testid="sharing-count">
            {sharedWithLabel(count)}
          </p>
        ) : null}
        {waiting > 0 ? (
          <p className="text-sm font-semibold" data-testid="sharing-waiting-count">
            {waitingToAcceptLabel(waiting)}
          </p>
        ) : null}
        <p className="text-sm text-muted">{SHARING_INTRO}</p>
        <p className="text-sm">{NO_PRESSURE_LINE}</p>
      </div>

      <section aria-labelledby="grants-heading" className="flex flex-col gap-3">
        <h2 id="grants-heading" className="text-lg font-bold">
          {GRANTS_HEADING}
        </h2>
        {grants.loading ? <Spinner label="Fetching your sharing" /> : null}
        {grants.error ? (
          <div className="flex flex-col gap-2">
            <ErrorMessage>{grants.error}</ErrorMessage>
            <div>
              <Button variant="secondary" onClick={grants.reload}>
                Try again
              </Button>
            </div>
          </div>
        ) : null}
        {grants.data && live.length === 0 ? (
          <p className="text-sm" data-testid="not-sharing">
            {NOT_SHARING_MESSAGE}
          </p>
        ) : null}
        {live.length > 0 && today ? (
          <ul className="flex flex-col gap-3" aria-label={GRANTS_HEADING}>
            {live.map((grant) => (
              <GrantCard key={`${grant.id}:${grant.updated_at}`} grant={grant} today={today} isMinor={isMinor} onChanged={handleChanged} />
            ))}
          </ul>
        ) : null}
        <div role="status" className="empty:hidden">
          {sent ? (
            <p className="rounded-card bg-primary-soft px-3 py-2 text-sm font-semibold" data-testid="invitation-sent">
              {INVITATION_SENT_MESSAGE}
            </p>
          ) : null}
        </div>
        {creating && today ? (
          <GrantForm
            today={today}
            isMinor={isMinor}
            onCancel={() => setCreating(false)}
            onCreated={() => {
              setCreating(false);
              setSent(true);
              handleChanged();
            }}
          />
        ) : (
          <div>
            <Button
              variant="secondary"
              onClick={() => {
                setSent(false);
                setCreating(true);
              }}
              disabled={today === null}
            >
              {SHARE_WITH_SOMEONE_LABEL}
            </Button>
          </div>
        )}
      </section>

      {isMinor ? <GuardianLinkSection onChanged={handleChanged} /> : null}

      <nav aria-label="More about sharing" className="flex flex-col gap-2">
        <Link href="/you/sharing/history" className={SHARING_LINK_CLASS}>
          <span>{ACCESS_HISTORY_LINK}</span>
          <span aria-hidden="true">›</span>
        </Link>
        <Link href="/shared" className={SHARING_LINK_CLASS}>
          <span>{SHARED_WITH_ME_LINK}</span>
          <span aria-hidden="true">›</span>
        </Link>
        {!isMinor ? (
          <Link href="/guardian" className={SHARING_LINK_CLASS}>
            <span>{GUARDIAN_SCREEN_LINK}</span>
            <span aria-hidden="true">›</span>
          </Link>
        ) : null}
      </nav>

      {past.length > 0 && today ? (
        <section aria-labelledby="past-grants-heading" className="flex flex-col gap-3">
          <h2 id="past-grants-heading" className="text-lg font-bold">
            {PAST_GRANTS_HEADING}
          </h2>
          <ul className="flex flex-col gap-3" aria-label={PAST_GRANTS_HEADING}>
            {past.map((grant) => (
              <GrantCard key={`${grant.id}:${grant.updated_at}`} grant={grant} today={today} isMinor={isMinor} onChanged={handleChanged} />
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
