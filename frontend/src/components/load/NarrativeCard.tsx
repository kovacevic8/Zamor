"use client";

import Link from "next/link";
import { useState } from "react";
import { Button, Card, ErrorMessage, Spinner } from "@/components/ui";
import type { WeeklySessionRef } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { SPORT_LABELS, labelFor } from "@/lib/labels";
import { dayShort } from "@/lib/load/week";
import { useRegenerateReport, useWeeklyReport } from "@/lib/phase3/hooks";
import type { ReportParagraph, WeeklyReport } from "@/lib/phase3/types";

type NarrativeCardProps = {
  /** Monday of the shown week. */
  start: string;
  /** The week's sessions (`WeeklySummary.sessions`), to name the citation chips. */
  sessions: WeeklySessionRef[];
};

export const NARRATIVE_HEADING = "Your week in words";
/** Shown until the report arrives; then the API's `label` (the same text) is rendered. */
export const NARRATIVE_LABEL = "Written by AI from your logged sessions and check-ins";
export const NARRATIVE_FALLBACK_NOTE = "The numbers above are still yours.";
export const NARRATIVE_UNAVAILABLE = "Not available right now.";
/**
 * Shown when `stale` is true: the API served the stored narrative because the day's automatic
 * rewrites are used up. Plain and muted, no alarm; the numbers above are always current.
 */
export const NARRATIVE_STALE_NOTE = "This summary was written before your latest changes. The numbers above are up to date.";
export const REGENERATE_LABEL = "Regenerate";
export const CITATIONS_LABEL = "Based on";
/** The chip text for a cited session the week's list does not know (an older or deleted one). */
export const UNKNOWN_SESSION_CHIP = "Session";

/** "Mon 5 Oct · Tennis" for a cited session id, or "Session" when the week's list lacks it. */
export function citationLabel(sessionId: string, sessions: readonly WeeklySessionRef[]): string {
  const session = sessions.find((item) => item.session_id === sessionId);
  if (!session) return UNKNOWN_SESSION_CHIP;
  return `${dayShort(session.session_date)} · ${labelFor(SPORT_LABELS, session.sport)}`;
}

function Citations({ paragraph, sessions }: { paragraph: ReportParagraph; sessions: readonly WeeklySessionRef[] }) {
  if (paragraph.session_ids.length === 0) return null;
  return (
    <ul className="flex flex-wrap items-center gap-1.5" aria-label={`${CITATIONS_LABEL} these sessions`}>
      <li className="text-xs text-muted">{CITATIONS_LABEL}</li>
      {paragraph.session_ids.map((sessionId) => (
        <li key={sessionId}>
          <Link
            href={`/sessions/${encodeURIComponent(sessionId)}`}
            className="inline-flex min-h-8 items-center rounded-chip bg-primary-soft px-2 text-xs font-semibold text-foreground"
            data-testid="citation-chip"
          >
            {citationLabel(sessionId, sessions)}
          </Link>
        </li>
      ))}
    </ul>
  );
}

function ReportBody({ report, sessions }: { report: WeeklyReport; sessions: readonly WeeklySessionRef[] }) {
  if (report.status === "unavailable") {
    return (
      <p className="text-sm text-muted" data-testid="narrative-unavailable">
        {NARRATIVE_UNAVAILABLE}
      </p>
    );
  }
  if (report.status === "fallback") {
    return (
      <div className="flex flex-col gap-2 rounded-card bg-surface-muted px-4 py-3 text-sm" data-testid="narrative-fallback">
        {report.paragraphs.map((paragraph, index) => (
          <p key={index} className="text-muted">
            {paragraph.text}
          </p>
        ))}
        <p className="font-medium">{NARRATIVE_FALLBACK_NOTE}</p>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-3" data-testid="narrative-paragraphs">
      {report.paragraphs.map((paragraph, index) => (
        <div key={index} className="flex flex-col gap-1.5">
          <p className="text-sm leading-relaxed">{paragraph.text}</p>
          <Citations paragraph={paragraph} sessions={sessions} />
        </div>
      ))}
    </div>
  );
}

/**
 * "Your week in words" (AC3.5, docs/PROGRESS.md Phase 3 decisions): the week's narrative as the
 * API wrote and checked it, labelled as AI-written, every paragraph with chips linking to the
 * sessions it cites. A `fallback` report shows the API's SAFE_FALLBACK text in a muted box
 * (the numbers above stay), `unavailable` a one-line notice, and a `stale` report (the
 * stored text, served once the day's automatic rewrites are spent) a muted line saying so. "Regenerate" asks for a fresh
 * one; the daily limit reads "You can regenerate again tomorrow."
 */
export function NarrativeCard({ start, sessions }: NarrativeCardProps) {
  const { data, loading, error, reload } = useWeeklyReport(start);
  const { regenerateReport, regenerating, error: regenerateError, limitReached } = useRegenerateReport();
  const [latest, setLatest] = useState<WeeklyReport | null>(null);
  const report = latest ?? data;

  async function handleRegenerate() {
    const next = await regenerateReport(start);
    if (next) setLatest(next);
  }

  return (
    <Card as="section" aria-labelledby="narrative-heading" className="flex flex-col gap-3" data-testid="narrative-card">
      <div className="flex flex-col gap-0.5">
        <h2 id="narrative-heading" className="text-lg font-bold">
          {NARRATIVE_HEADING}
        </h2>
        <p className="text-xs font-semibold tracking-wide text-muted uppercase">{report?.label ?? NARRATIVE_LABEL}</p>
      </div>

      {loading && !report ? (
        <div className="flex justify-center py-4">
          <Spinner label="Fetching this week's summary" />
        </div>
      ) : null}

      {error && !report ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{error}</ErrorMessage>
          <div>
            <Button variant="secondary" onClick={reload}>
              Try again
            </Button>
          </div>
        </div>
      ) : null}

      {report ? <ReportBody report={report} sessions={sessions} /> : null}

      {report?.stale ? (
        <p className="text-xs text-muted" data-testid="narrative-stale">
          {NARRATIVE_STALE_NOTE}
        </p>
      ) : null}

      {report ? (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3">
          <p className="text-xs text-muted" data-testid="narrative-generated-at">
            {report.generated_at ? `Written ${formatDateTime(report.generated_at)}` : "Not written yet"}
          </p>
          <Button
            variant="secondary"
            className="px-3 text-sm"
            loading={regenerating}
            disabled={limitReached}
            onClick={() => void handleRegenerate()}
          >
            {REGENERATE_LABEL}
          </Button>
        </div>
      ) : null}
      {regenerateError ? (
        <p role="status" className="text-sm" data-testid="regenerate-notice">
          {regenerateError}
        </p>
      ) : null}
    </Card>
  );
}
