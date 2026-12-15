"use client";

import Link from "next/link";
import { useOptionalAthlete, useOptionalUser } from "@/components/layout/AthleteProvider";
import { InvitationsSection } from "@/components/sharing/InvitationsSection";
import { CategoryChips } from "@/components/sharing/SharingParts";
import { ROW_LINK_CLASS, SectionHeading } from "@/components/teams/parts";
import { ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import { formatDate, formatTodayLabel } from "@/lib/format";
import {
  GUARDIAN_LINK,
  GUARDIAN_FIRST_STEP,
  HOME_INTRO,
  HOME_INVITATIONS_HEADING,
  HOME_TEAMS_EMPTY,
  HOME_TEAMS_HEADING,
  HOME_TITLE,
  MY_ATHLETES_EMPTY,
  MY_ATHLETES_HEADING,
  MY_TEAMS_LINK,
  OWN_LOG_HEADING,
  OWN_LOG_LINK,
  SUMMARIES_FOR_YOU,
  WEEKLY_OVERVIEW_HEADING,
  WEEKLY_OVERVIEW_LINK,
  homeGreeting,
  teamInvitationsWaiting,
} from "@/lib/home/copy";
import { toIsoDate } from "@/lib/load/week";
import { useReceivedSummaries } from "@/lib/records/hooks";
import { summaryForLine } from "@/lib/records/copy";
import { roleLabel as grantRoleLabel } from "@/lib/sharing/copy";
import { HowSharingStarts } from "@/components/sharing/HowSharingStarts";
import { useSharedAthletes } from "@/lib/sharing/hooks";
import { roleLabel } from "@/lib/teams/copy";
import { useMembershipInvitations, useTeams } from "@/lib/teams/hooks";
import { useHydrated } from "@/lib/useHydrated";

/**
 * The supporter home (`/home`, AC7b.12): where coach / staff and parent / guardian accounts
 * land. My athletes (who share with me, by role and category; never more than they share), my
 * teams, invitations (sharing and team), the weekly overview (staff) or the guardian page
 * (parents), restriction summaries addressed to me, and a link to the account's own log.
 */
export function SupporterHome() {
  const hydrated = useHydrated();
  const athlete = useOptionalAthlete();
  const user = useOptionalUser();
  const adult = athlete !== null && !athlete.is_minor;
  const shared = useSharedAthletes();
  const teams = useTeams(adult);
  const teamInvitations = useMembershipInvitations(adult);
  const summaries = useReceivedSummaries(adult && user?.primary_use === "staff");
  const guardian = user?.primary_use === "guardian";

  const athletes = shared.data?.items ?? [];
  const teamItems = teams.data?.items ?? [];
  const waiting = teamInvitations.data?.items.length ?? 0;
  const summaryItems = summaries.data?.items ?? [];

  return (
    <div className="app-wide flex flex-col gap-5 lg:grid lg:grid-cols-2 lg:items-start lg:gap-3.5 lg:gap-x-10 [&>section]:border-t [&>section]:border-border/70 [&>section]:pt-5" data-testid="supporter-home">
      <PageTitle className="lg:col-span-2" eyebrow={hydrated ? formatTodayLabel(new Date()) : HOME_TITLE}>{athlete ? homeGreeting(athlete.display_name) : HOME_TITLE}</PageTitle>
      <p className="text-sm text-muted lg:col-span-2 lg:mb-4 lg:text-[15px]">{HOME_INTRO}</p>

      <section aria-labelledby="home-athletes-heading" className="flex flex-col gap-2">
        <SectionHeading id="home-athletes-heading">{MY_ATHLETES_HEADING}</SectionHeading>
        {shared.loading ? <Spinner label="Fetching who shares with you" /> : null}
        {shared.error ? <ErrorMessage>{shared.error}</ErrorMessage> : null}
        {shared.data && athletes.length === 0 ? (
          <div className="flex flex-col gap-2 text-sm text-muted" data-testid="home-athletes-empty">
            <p>{MY_ATHLETES_EMPTY}</p>
            {adult ? <HowSharingStarts email={user?.email} /> : null}
            {adult && guardian ? <p>{GUARDIAN_FIRST_STEP}</p> : null}
          </div>
        ) : null}
        {athletes.length > 0 ? (
          <ul className="flex flex-col gap-2" aria-label={MY_ATHLETES_HEADING}>
            {athletes.map((item) => (
              <li key={item.grant_id}>
                <Link href={`/shared/${item.athlete_id}`} className={`${ROW_LINK_CLASS} flex-col items-start`} data-testid="home-athlete">
                  <span>{item.display_name}</span>
                  <span className="text-xs font-normal text-muted">
                    {grantRoleLabel(item.role)}
                    {hydrated ? ` · until ${formatDate(toIsoDate(new Date(item.ends_at)))}` : ""}
                  </span>
                  <CategoryChips categories={item.categories} label={`What ${item.display_name} shares`} />
                </Link>
              </li>
            ))}
          </ul>
        ) : null}
      </section>

      <section aria-labelledby="home-invitations-heading" className="flex flex-col gap-2">
        <SectionHeading id="home-invitations-heading">{HOME_INVITATIONS_HEADING}</SectionHeading>
        <InvitationsSection hydrated={hydrated} onAccepted={shared.reload} />
        {waiting > 0 ? (
          <Link href="/teams" className={ROW_LINK_CLASS} data-testid="home-team-invitations">
            <span>{teamInvitationsWaiting(waiting)}</span>
            <span aria-hidden="true">›</span>
          </Link>
        ) : null}
      </section>

      {adult ? (
        <section aria-labelledby="home-teams-heading" className="flex flex-col gap-2">
          <SectionHeading id="home-teams-heading">{HOME_TEAMS_HEADING}</SectionHeading>
          {teams.data && teamItems.length === 0 ? <p className="text-sm text-muted">{HOME_TEAMS_EMPTY}</p> : null}
          {teamItems.length > 0 ? (
            <ul className="flex flex-col gap-2" aria-label={HOME_TEAMS_HEADING}>
              {teamItems.map((team) => (
                <li key={team.id}>
                  <Link href={`/teams/${team.id}`} className={ROW_LINK_CLASS}>
                    <span className="flex flex-col">
                      <span>{team.name}</span>
                      <span className="text-xs font-normal text-muted">
                        {team.organization_name}
                        {team.my_role ? ` · ${roleLabel(team.my_role)}` : ""}
                      </span>
                    </span>
                    <span aria-hidden="true">›</span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : null}
          <Link href="/teams" className={ROW_LINK_CLASS}>
            <span>{MY_TEAMS_LINK}</span>
            <span aria-hidden="true">›</span>
          </Link>
        </section>
      ) : null}

      {summaryItems.length > 0 ? (
        <section aria-labelledby="home-summaries-heading" className="flex flex-col gap-2">
          <SectionHeading id="home-summaries-heading">{SUMMARIES_FOR_YOU}</SectionHeading>
          <ul className="flex flex-col gap-2" aria-label={SUMMARIES_FOR_YOU}>
            {summaryItems.map((summary) => (
              <li key={summary.id}>
                <Link href={`/records/${summary.id}`} className={`${ROW_LINK_CLASS} flex-col items-start`} data-testid="home-summary">
                  <span>{summary.payload.lines.join(" · ")}</span>
                  <span className="text-xs font-normal text-muted">
                    {summaryForLine(summary.athlete_display_name, formatDate(summary.payload.effective_from), formatDate(summary.payload.ends_at))}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section aria-labelledby="home-overview-heading" className="flex flex-col gap-2">
        <SectionHeading id="home-overview-heading">{guardian ? GUARDIAN_LINK : WEEKLY_OVERVIEW_HEADING}</SectionHeading>
        <Link href={guardian ? "/guardian" : "/coach/digest"} className={ROW_LINK_CLASS}>
          <span>{guardian ? GUARDIAN_LINK : WEEKLY_OVERVIEW_LINK}</span>
          <span aria-hidden="true">›</span>
        </Link>
      </section>

      <section aria-labelledby="home-own-log-heading" className="flex flex-col gap-2">
        <SectionHeading id="home-own-log-heading">{OWN_LOG_HEADING}</SectionHeading>
        <Link href="/today#log" className={ROW_LINK_CLASS} data-testid="home-own-log">
          <span>{OWN_LOG_LINK}</span>
          <span aria-hidden="true">›</span>
        </Link>
      </section>
    </div>
  );
}
