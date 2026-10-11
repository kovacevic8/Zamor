import Link from "next/link";
import { addDays, formatWeekRange, isCurrentWeek, mondayOf } from "@/lib/load/week";

type WeekSelectorProps = {
  /** `YYYY-MM-DD`, the first day of the shown week. */
  start: string;
  /** The screen's own path; the week is kept in `?start=` so it survives reloads. */
  basePath: "/trends" | "/body" | "/coach/digest";
  /** Injected in tests. */
  now?: Date;
};

const ARROW_CLASS =
  "inline-flex min-h-11 min-w-11 items-center justify-center rounded-button bg-surface text-lg font-semibold shadow-card hover:bg-surface-muted";

/** Previous / next week links around the visible date range. */
export function WeekSelector({ start, basePath, now = new Date() }: WeekSelectorProps) {
  const href = (value: string) => `${basePath}?start=${value}`;
  const current = isCurrentWeek(start, now);
  return (
    <nav aria-label="Week" className="flex flex-col gap-1">
      <div className="flex items-center justify-between gap-2">
        <Link href={href(addDays(start, -7))} aria-label="Previous week" className={ARROW_CLASS}>
          <span aria-hidden="true">&larr;</span>
        </Link>
        <p className="text-center text-sm font-semibold" data-testid="week-range">
          {formatWeekRange(start)}
        </p>
        <Link href={href(addDays(start, 7))} aria-label="Next week" className={ARROW_CLASS}>
          <span aria-hidden="true">&rarr;</span>
        </Link>
      </div>
      {current ? (
        <p className="text-center text-xs text-muted">This week</p>
      ) : (
        <p className="text-center text-xs">
          <Link href={href(mondayOf(now))} className="inline-flex min-h-11 items-center text-primary underline-offset-2 hover:underline">
            Back to this week
          </Link>
        </p>
      )}
    </nav>
  );
}
