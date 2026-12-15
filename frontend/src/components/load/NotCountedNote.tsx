import Link from "next/link";
import type { WeeklySummary } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { SPORT_LABELS, labelFor } from "@/lib/labels";
import { formatNotCounted } from "@/lib/load/format";
import { dayShort } from "@/lib/load/week";

type NotCountedNoteProps = {
  week: Pick<WeeklySummary, "sessions" | "sessions_without_load">;
  /** Off where the reader cannot open the athlete's sessions (a shared view): the count alone. */
  links?: boolean;
  className?: string;
};

/** Why a session is not counted, as the label's tooltip and its accessible description. */
export const NOT_COUNTED_REASON = "No effort rating or duration";

/**
 * "2 sessions not counted", with a link to each one (docs/research/app-data-audit.md B1). A
 * session without a duration or an effort rating adds 0 AU to the week while its day still
 * counts as logged, so the weekly total says so wherever it is shown; the session itself says
 * what is missing. Renders nothing when every session of the week has a load.
 */
export function NotCountedNote({ week, links = true, className }: NotCountedNoteProps) {
  const missing = week.sessions.filter((session) => session.session_rpe_load === null);
  // The API's count (`sessions_without_load`) when it sends one; an older API sends the sessions only.
  const count = week.sessions_without_load ?? missing.length;
  if (count <= 0) return null;
  return (
    <p className={cn("flex flex-wrap items-center gap-x-3 font-mono text-[11px] leading-[16px] tracking-[.06em] text-muted uppercase", className)} data-testid="not-counted-note">
      <span title={NOT_COUNTED_REASON}>
        {formatNotCounted(count)}
        <span className="sr-only">: {NOT_COUNTED_REASON.toLowerCase()}</span>
      </span>
      {links
        ? missing.map((session) => (
            <Link
              key={session.session_id}
              href={`/sessions/${encodeURIComponent(session.session_id)}`}
              className="inline-flex min-h-11 items-center gap-1 text-[var(--app-link)] underline-offset-2 hover:underline"
            >
              {dayShort(session.session_date)} · {labelFor(SPORT_LABELS, session.sport)}
              <span aria-hidden="true">&rsaquo;</span>
            </Link>
          ))
        : null}
    </p>
  );
}
