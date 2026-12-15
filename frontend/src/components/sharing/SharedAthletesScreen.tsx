"use client";

import Link from "next/link";
import { Button, Card, EmptyState, ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import { formatDate } from "@/lib/format";
import { toIsoDate } from "@/lib/load/week";
import {
  SHARED_EMPTY_TITLE,
  SHARED_TITLE,
  sharedAsLine,
} from "@/lib/sharing/copy";
import { useOptionalAthlete, useOptionalUser } from "@/components/layout/AthleteProvider";
import { useSharedAthletes } from "@/lib/sharing/hooks";
import { useHydrated } from "@/lib/useHydrated";
import { COACH_LINK_LABEL } from "@/lib/planning/copy";
import { HowSharingStarts } from "./HowSharingStarts";
import { InvitationsSection } from "./InvitationsSection";
import { CategoryChips } from "./SharingParts";
import { SHARING_LINK_CLASS } from "./SharingScreen";

export const SHARED_LIST_LABEL = "Athletes who share with you";

/**
 * Shared with you (`/shared`): invitations waiting for the caller's answer at the top (launch
 * final L3; the invitation email links here), then the athletes who currently share something
 * with the caller (the API lists no one else), each with the role, the categories and the end
 * date; a row opens the read-only view.
 */
export function SharedAthletesScreen() {
  const hydrated = useHydrated();
  const athletes = useSharedAthletes();
  const me = useOptionalAthlete();
  const user = useOptionalUser();
  // Only an adult can be shared with (the invitation form says so), so only an adult is told how it starts.
  const adult = me !== null && !me.is_minor;
  const items = athletes.data?.items ?? [];
  return (
    <div className="flex flex-col gap-4">
      <PageTitle>{SHARED_TITLE}</PageTitle>
      <InvitationsSection hydrated={hydrated} onAccepted={athletes.reload} />
      {items.length > 0 ? (
        <Link href="/coach" className={SHARING_LINK_CLASS}>
          <span>{COACH_LINK_LABEL}</span>
          <span aria-hidden="true">›</span>
        </Link>
      ) : null}
      {athletes.loading ? <Spinner label="Fetching who shares with you" /> : null}
      {athletes.error ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{athletes.error}</ErrorMessage>
          <div>
            <Button variant="secondary" onClick={athletes.reload}>
              Try again
            </Button>
          </div>
        </div>
      ) : null}
      {athletes.data && items.length === 0 ? (
        <EmptyState title={SHARED_EMPTY_TITLE} description={adult ? <HowSharingStarts email={user?.email} /> : undefined} />
      ) : null}
      {items.length > 0 && hydrated ? (
        <ul className="flex flex-col gap-2" aria-label={SHARED_LIST_LABEL}>
          {items.map((athlete) => (
            <Card as="li" key={athlete.grant_id} className="p-0" data-testid="shared-athlete">
              <Link href={`/shared/${athlete.athlete_id}`} className="flex min-h-11 flex-col gap-1.5 rounded-card px-4 py-3">
                <span className="font-semibold">{athlete.display_name}</span>
                <span className="text-sm text-muted">{sharedAsLine(athlete.role, formatDate(toIsoDate(new Date(athlete.ends_at))))}</span>
                <CategoryChips categories={athlete.categories} label={`What ${athlete.display_name} shares`} />
              </Link>
            </Card>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
