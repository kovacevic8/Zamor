import Link from "next/link";
import { SportIcon } from "@/components/sport/SportIcon";
import type { SessionSummary } from "@/lib/api/types";
import { formatActivityCount, formatDate, formatDuration } from "@/lib/format";
import { SPORT_LABELS, labelFor } from "@/lib/labels";
import { formatMatchCount } from "@/lib/tennis/brief";

/**
 * One row of the History / Recent sessions lists (design/zamor-handoff-v3 `.item`): the sport's
 * icon, the sport with the date in mono, a muted detail line and a chevron, with a hairline
 * between rows. The whole row is the link; its title turns peach on hover.
 */
export function SessionListItem({ session }: { session: SessionSummary }) {
  return (
    <li>
      <Link
        href={`/sessions/${session.id}`}
        className="app-item"
        aria-label={`${formatDate(session.session_date)}, ${labelFor(SPORT_LABELS, session.sport)}, ${formatDuration(session.duration_min)}, ${formatActivityCount(session.activity_count)}${session.match_count > 0 ? `, ${formatMatchCount(session.match_count)}` : ""}`}
      >
        <span className="app-item-icon">
          <SportIcon sport={session.sport} />
        </span>
        {/* Phones: two lines. From `lg` (handoff web-history): the sport, the date and the detail in columns on one line. */}
        <span className="flex min-w-0 flex-1 flex-col gap-0.5 lg:flex-row lg:items-center lg:gap-5">
          <span className="flex flex-wrap items-baseline gap-x-2.5 lg:contents">
            <span className="app-item-title font-medium lg:w-[180px] lg:shrink-0">{labelFor(SPORT_LABELS, session.sport)}</span>
            <span className="font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase lg:w-[200px] lg:shrink-0">{formatDate(session.session_date)}</span>
          </span>
          <span className="text-[13px] leading-[18px] text-muted lg:min-w-0 lg:flex-1 lg:text-base lg:leading-[22px]">
            {formatDuration(session.duration_min)} · {formatActivityCount(session.activity_count)}
            {session.match_count > 0 ? ` · ${formatMatchCount(session.match_count)}` : ""}
          </span>
        </span>
        <svg className="app-chevron" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
          <path d="M6 3l5 5-5 5" />
        </svg>
      </Link>
    </li>
  );
}
