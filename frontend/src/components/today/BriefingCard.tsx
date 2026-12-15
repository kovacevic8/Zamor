import Link from "next/link";
import type { WeeklySummary } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDate } from "@/lib/format";
import { SPORT_LABELS, labelFor } from "@/lib/labels";
import { formatSessionCount } from "@/lib/load/format";

export const BRIEFING_LABEL = "Briefing";
export const BRIEFING_EMPTY = "Nothing logged yet this week.";
export const BRIEFING_LINK = "Weekly trends";

/** The words after the session count: "2 sessions this week." (days logged is stated once, with the weekly total). */
export const BRIEFING_THIS_WEEK = "this week.";

/** "Latest: Tue 1 Dec 2026, Tennis." from the newest session of the week, or null. */
export function briefingLatest(week: WeeklySummary): string | null {
  const latest = [...week.sessions].sort((a, b) => b.session_date.localeCompare(a.session_date))[0];
  if (!latest) return null;
  return `Latest: ${formatDate(latest.session_date)}, ${labelFor(SPORT_LABELS, latest.sport)}.`;
}

/**
 * The briefing (design/zamor-handoff-v3 app-detailed, "Briefing"; no box): the week stated as a plain
 * session count, the latest session and one link to Trends. A count only: the week's
 * load numbers stay on the weekly total card, with their confidence, source and info control.
 */
export function BriefingCard({ week, className }: { week: WeeklySummary; className?: string }) {
  const sessions = week.sessions.length;
  const latest = briefingLatest(week);
  return (
    <section aria-label={BRIEFING_LABEL} className={cn("flex min-w-0 flex-col gap-1.5", className)} data-testid="briefing-card">
      <p className="font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase">{BRIEFING_LABEL}</p>
      {sessions > 0 ? (
        <p className="text-[13px] leading-[18px] lg:text-base lg:leading-[22px]">
          <strong className="font-medium">{formatSessionCount(sessions)}</strong> {BRIEFING_THIS_WEEK}
        </p>
      ) : (
        <p className="text-[13px] leading-[18px] lg:text-base lg:leading-[22px]">{BRIEFING_EMPTY}</p>
      )}
      {latest ? <p className="text-[13px] leading-[18px] text-muted">{latest}</p> : null}
      <Link href="/trends" className="mt-auto inline-flex min-h-11 items-center gap-1 self-start text-[13px] leading-[18px] text-[var(--app-link)]">
        {BRIEFING_LINK}
        <span aria-hidden="true">&rsaquo;</span>
      </Link>
    </section>
  );
}
