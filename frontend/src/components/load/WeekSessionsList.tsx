import Link from "next/link";
import { ConfidenceDots, SourceBadge } from "@/components/ui";
import type { WeeklySessionRef } from "@/lib/api/types";
import { SPORT_LABELS, labelFor } from "@/lib/labels";
import { formatAu } from "@/lib/load/format";
import { dayShort } from "@/lib/load/week";

type WeekSessionsListProps = {
  sessions: WeeklySessionRef[];
};

export const WEEK_SESSIONS_HEADING = "Sessions this week";

/** The week's sessions with their estimated load, confidence and source, each linking to its detail. */
export function WeekSessionsList({ sessions }: WeekSessionsListProps) {
  return (
    <section aria-labelledby="week-sessions-heading" className="flex flex-col gap-2">
      <h2 id="week-sessions-heading" className="text-lg font-bold">
        {WEEK_SESSIONS_HEADING}
      </h2>
      {sessions.length === 0 ? (
        <p className="text-sm text-muted">Nothing logged this week.</p>
      ) : (
        <ul className="flex flex-col gap-2" aria-label={WEEK_SESSIONS_HEADING}>
          {sessions.map((session) => (
            <li key={session.session_id}>
              <Link
                href={`/sessions/${encodeURIComponent(session.session_id)}`}
                className="flex min-h-14 items-center justify-between gap-3 rounded-card bg-surface px-4 py-2 shadow-card"
              >
                <span className="flex min-w-0 flex-col gap-1">
                  <span className="text-sm font-semibold">
                    {dayShort(session.session_date)} · {labelFor(SPORT_LABELS, session.sport)}
                  </span>
                  <span className="flex flex-wrap items-center gap-1.5 text-xs text-muted">
                    <SourceBadge source={session.source} />
                    {session.stale ? <span>older rule set</span> : null}
                    {session.unmapped > 0 ? <span>{String(session.unmapped)} not matched</span> : null}
                  </span>
                </span>
                <span className="flex shrink-0 flex-col items-end gap-0.5">
                  <span className="text-sm font-semibold tabular-nums">{formatAu(session.session_rpe_load)} estimated</span>
                  <ConfidenceDots value={session.confidence} />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
