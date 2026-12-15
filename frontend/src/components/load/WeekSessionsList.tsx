import Link from "next/link";
import { SourceBadge } from "@/components/ui";
import type { WeeklySessionRef } from "@/lib/api/types";
import { SPORT_LABELS, labelFor } from "@/lib/labels";
import { formatAu } from "@/lib/load/format";
import { dayShort } from "@/lib/load/week";
import { METHODS } from "@/lib/load/method";
import { LoadInfo } from "./LoadInfo";

type WeekSessionsListProps = {
  sessions: WeeklySessionRef[];
};

export const WEEK_SESSIONS_HEADING = "Sessions this week";

/** Shown instead of a load for a session without a duration or an effort rating. */
export const NOT_COUNTED_LABEL = "Not counted";

/**
 * The week's sessions with their session load and source, each linking to its detail; one info
 * control for the list (AC7b.13). No confidence dots: `WeeklySessionRef.confidence` describes the
 * session's body-region estimate, not its session load (docs/research/app-data-audit.md A6). A
 * session without a duration or an effort rating reads "Not counted".
 */
export function WeekSessionsList({ sessions }: WeekSessionsListProps) {
  return (
    <section aria-labelledby="week-sessions-heading" className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between" data-load-info-scope="">
        <h2 id="week-sessions-heading" className="text-lg font-bold">
          {WEEK_SESSIONS_HEADING}
        </h2>
        <LoadInfo name={WEEK_SESSIONS_HEADING} method={METHODS.sessionsList} confidence="logged" source={sessions[0]?.source ?? null} />
      </div>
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
                <span className="shrink-0 text-sm font-semibold tabular-nums">
                  {session.session_rpe_load === null ? NOT_COUNTED_LABEL : formatAu(session.session_rpe_load)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
