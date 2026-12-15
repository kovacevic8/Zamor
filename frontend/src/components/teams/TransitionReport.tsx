"use client";

import { EmptyState, ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import type { TransitionReportOut } from "@/lib/api/types";
import { formatDate, formatInstantDate } from "@/lib/format";
import { categoryLabel, roleLabel as grantRoleLabel } from "@/lib/sharing/copy";
import {
  BACK_TO_TEAMS,
  GRANTS_ENDED_EMPTY,
  GRANTS_ENDED_HEADING,
  REPORT_TITLE,
  SUMMARIES_EMPTY,
  SUMMARIES_HEADING,
  TEAM_NOT_FOUND_TEXT,
  TEAM_NOT_FOUND_TITLE,
  UNKNOWN_PERSON,
  grantEndedLine,
  reportIntro,
  summaryEndedLine,
} from "@/lib/teams/copy";
import { useTransitionReport } from "@/lib/teams/hooks";
import { useHydrated } from "@/lib/useHydrated";
import { BackLink, SectionHeading } from "./parts";

/**
 * AC7b.6: what a membership end changed, as plain facts: each sharing that ended (who, as what,
 * which categories, until when it would have run, when it ended), each restriction summary a
 * recipient no longer sees (until when it would have been visible), and the fixed note that
 * team records stay with the athlete.
 */
export function TransitionReportView({ report, headingLevel = 2 }: { report: TransitionReportOut; headingLevel?: 1 | 2 }) {
  const hydrated = useHydrated();
  const date = (iso: string) => (hydrated ? formatInstantDate(iso) : "");
  const Title = headingLevel === 1 ? "h1" : "h2";
  return (
    <article aria-labelledby={`report-${report.membership_id}`} className="flex flex-col gap-4" data-testid="transition-report">
      <Title id={`report-${report.membership_id}`} className={headingLevel === 1 ? "text-[28px] leading-tight font-light tracking-tight" : "text-lg font-bold"}>
        {REPORT_TITLE}
      </Title>
      <p className="text-sm">
        {reportIntro(report.team_name, report.organization_name, report.you_left, report.member_display_name)}
        {hydrated ? ` ${formatInstantDate(report.ended_at)}.` : null}
      </p>
      <section aria-labelledby={`grants-${report.membership_id}`} className="flex flex-col gap-2">
        <SectionHeading id={`grants-${report.membership_id}`}>{GRANTS_ENDED_HEADING}</SectionHeading>
        {report.grants_ended.length === 0 ? (
          <p className="text-sm text-muted">{GRANTS_ENDED_EMPTY}</p>
        ) : (
          <ul className="flex flex-col gap-2" aria-label={GRANTS_ENDED_HEADING}>
            {report.grants_ended.map((grant) => (
              <li key={grant.grant_id} className="flex flex-col gap-1 rounded-card bg-surface p-4 shadow-card" data-testid="report-grant">
                <span className="font-semibold">
                  {grant.grantee_display_name ?? UNKNOWN_PERSON} · {grantRoleLabel(grant.role)}
                </span>
                <span className="text-sm">{grant.categories.map((category) => categoryLabel(category)).join(", ")}</span>
                <span className="text-sm text-muted">{grantEndedLine(date(grant.was_until), date(grant.ended_at))}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section aria-labelledby={`summaries-${report.membership_id}`} className="flex flex-col gap-2">
        <SectionHeading id={`summaries-${report.membership_id}`}>{SUMMARIES_HEADING}</SectionHeading>
        {report.summaries_no_longer_visible.length === 0 ? (
          <p className="text-sm text-muted">{SUMMARIES_EMPTY}</p>
        ) : (
          <ul className="flex flex-col gap-2" aria-label={SUMMARIES_HEADING}>
            {report.summaries_no_longer_visible.map((item) => (
              <li key={`${item.record_id}-${item.recipient_display_name ?? ""}`} className="flex flex-col gap-1 rounded-card bg-surface p-4 shadow-card" data-testid="report-summary">
                <span className="font-semibold">{item.recipient_display_name ?? UNKNOWN_PERSON}</span>
                <span className="text-sm text-muted">{summaryEndedLine(hydrated ? formatDate(item.ends_at) : "")}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
      <p className="rounded-card bg-primary-soft px-4 py-3 text-sm" role="note" data-testid="report-records-note">
        {report.records_note}
      </p>
    </article>
  );
}

/** `/teams/transitions/[membershipId]`: one report; another person's is the API's 404. */
export function TransitionReportScreen({ membershipId }: { membershipId: string }) {
  const report = useTransitionReport(membershipId);
  return (
    <div className="flex flex-col gap-4">
      <BackLink href="/teams">{BACK_TO_TEAMS}</BackLink>
      {report.loading ? <Spinner label="Fetching the report" /> : null}
      {report.error ? <ErrorMessage>{report.error}</ErrorMessage> : null}
      {!report.loading && !report.error && report.data === null ? (
        <>
          <PageTitle>{TEAM_NOT_FOUND_TITLE}</PageTitle>
          <EmptyState title={TEAM_NOT_FOUND_TITLE} description={TEAM_NOT_FOUND_TEXT} />
        </>
      ) : null}
      {report.data ? <TransitionReportView report={report.data} headingLevel={1} /> : null}
    </div>
  );
}
