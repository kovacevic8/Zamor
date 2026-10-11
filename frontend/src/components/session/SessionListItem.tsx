import Link from "next/link";
import { Card } from "@/components/ui";
import type { SessionSummary } from "@/lib/api/types";
import { formatActivityCount, formatDate, formatDuration } from "@/lib/format";
import { SPORT_LABELS, labelFor } from "@/lib/labels";
import { formatMatchCount } from "@/lib/tennis/brief";

/** One row of the History / Recent sessions lists. The whole card is the link. */
export function SessionListItem({ session }: { session: SessionSummary }) {
  return (
    <Card as="li" className="p-0">
      <Link
        href={`/sessions/${session.id}`}
        className="flex min-h-11 flex-col gap-1 rounded-xl px-4 py-3"
        aria-label={`${formatDate(session.session_date)}, ${labelFor(SPORT_LABELS, session.sport)}, ${formatDuration(session.duration_min)}, ${formatActivityCount(session.activity_count)}${session.match_count > 0 ? `, ${formatMatchCount(session.match_count)}` : ""}`}
      >
        <span className="flex items-baseline justify-between gap-2">
          <span className="font-semibold">{formatDate(session.session_date)}</span>
          <span className="text-sm text-muted">{labelFor(SPORT_LABELS, session.sport)}</span>
        </span>
        <span className="text-sm text-muted">
          {formatDuration(session.duration_min)} · {formatActivityCount(session.activity_count)}
          {session.match_count > 0 ? ` · ${formatMatchCount(session.match_count)}` : ""}
        </span>
      </Link>
    </Card>
  );
}
