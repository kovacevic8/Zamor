import { cn } from "@/lib/cn";
import { formatAu, formatAuNumber, formatSessionCount } from "@/lib/load/format";
import type { DailyLoad } from "@/lib/api/types";
import { dayOfMonth, dayShort, weekdayShort } from "@/lib/load/week";

type WeekStripProps = {
  days: DailyLoad[];
  selectedDate: string | null;
  onSelect: (date: string) => void;
};

export const NOT_LOGGED_MARK = "–";

/** Accessible name of one day column: "Mon 5 Oct: 360 AU estimated, 1 session". */
export function describeDay(day: DailyLoad): string {
  if (!day.logged) return `${dayShort(day.date)}: not logged`;
  return `${dayShort(day.date)}: ${formatAu(day.session_rpe_load)} estimated, ${formatSessionCount(day.sessions)}`;
}

/**
 * Seven columns, one per day. The bar height is a secondary cue: every column also shows the
 * number as text, and days with nothing logged show a dash plus "not logged" to assistive tech.
 */
export function WeekStrip({ days, selectedDate, onSelect }: WeekStripProps) {
  const max = Math.max(1, ...days.map((day) => day.session_rpe_load));
  return (
    <div className="flex flex-col gap-2">
      <ol className="grid grid-cols-7 gap-1" aria-label="Daily totals">
        {days.map((day) => {
          const selected = day.date === selectedDate;
          const height = day.logged ? Math.max(4, Math.round((day.session_rpe_load / max) * 100)) : 0;
          return (
            <li key={day.date} className="min-w-0">
              <button
                type="button"
                aria-pressed={selected}
                aria-label={describeDay(day)}
                onClick={() => onSelect(day.date)}
                className={cn(
                  "flex min-h-11 w-full flex-col items-center gap-1 rounded-chip border px-0.5 py-1",
                  selected ? "border-primary bg-primary-soft" : "border-transparent hover:bg-surface-muted",
                )}
              >
                <span className="text-xs text-muted">{weekdayShort(day.date)}</span>
                <span className="flex h-16 w-full items-end justify-center" aria-hidden="true">
                  {day.logged ? (
                    <span className="w-4 rounded-t bg-primary" style={{ height: `${String(height)}%` }} />
                  ) : (
                    <span className="h-1 w-4 rounded border border-dashed border-border" />
                  )}
                </span>
                <span className="text-xs font-semibold tabular-nums" data-testid="day-value">
                  {day.logged ? formatAuNumber(day.session_rpe_load) : NOT_LOGGED_MARK}
                </span>
                <span className="text-[10px] text-muted">{dayOfMonth(day.date)}</span>
              </button>
            </li>
          );
        })}
      </ol>
      <p className="text-xs text-muted">
        Estimated daily totals in AU. {NOT_LOGGED_MARK} means nothing was logged that day.
      </p>
    </div>
  );
}
