import { cn } from "@/lib/cn";
import { DAY_STATE_LEGEND_ITEMS, DAY_STATE_MARK, dayStateOf, dayStateWords } from "@/lib/load/coverage";
import { formatAu, formatAuNumber, formatSessionCount } from "@/lib/load/format";
import type { DailyLoad, Source } from "@/lib/api/types";
import { valueAxis } from "@/lib/load/axis";
import { METHODS } from "@/lib/load/method";
import { LoadInfo } from "./LoadInfo";
import { ValueAxisLabels } from "./ValueAxis";
import { dayOfMonth, dayShort, weekdayShort } from "@/lib/load/week";

type WeekStripProps = {
  /** The week's source, for the strip's info control (AC7b.13). Daily totals are what was logged: no confidence badge. */
  source?: Source | null;
  days: DailyLoad[];
  selectedDate: string | null;
  onSelect: (date: string) => void;
};

export const NOT_LOGGED_MARK = "–";
/** The strip's unit and, where the API does not say a day's state, what the dash stands for. */
export const WEEK_STRIP_UNIT = "AU per day";
export const NOTHING_LOGGED_LABEL = "Nothing logged";
/** The unit printed with every logged day's number. */
export const DAY_VALUE_UNIT = "AU";

/** Accessible name of one day column: "Mon 5 Oct: 360 AU, 1 session", "Tue 6 Oct: rest day", "Wed 7 Oct: not logged", "Fri 9 Oct: still to come". */
export function describeDay(day: DailyLoad): string {
  if (!day.logged) return `${dayShort(day.date)}: ${day.state ? dayStateWords(day) : "not logged"}`;
  return `${dayShort(day.date)}: ${formatAu(day.session_rpe_load)}, ${formatSessionCount(day.sessions)}`;
}

/**
 * Seven columns, one per day. The bar height is a secondary cue: every column also shows the
 * number as text, and a day without a session shows its state as text: "Rest", a dash for not
 * logged, a dot for still to come (a dash where the API does not say which). A value axis in AU
 * beside the bars (round ticks from 0, `valueAxis`) gives the heights a scale (medical-biomechanics
 * review 2.1); the bars are drawn against its top.
 */
export function WeekStrip({ days, selectedDate, onSelect, source = null }: WeekStripProps) {
  const axis = valueAxis(Math.max(0, ...days.map((day) => day.session_rpe_load)));
  const top = axis?.top ?? 1;
  const hasStates = days.some((day) => day.state != null);
  return (
    <div className="flex flex-col gap-2" data-load-info-scope="">
      <div className="flex gap-1">
      {axis ? (
        /* The same rows as a day's column (weekday, bars), so each tick sits at its height. */
        <div aria-hidden="true" className="flex shrink-0 flex-col gap-1 border border-transparent py-1">
          <span className="invisible text-xs">0</span>
          <ValueAxisLabels axis={axis} className="h-16 w-7" />
        </div>
      ) : null}
      <ol className="grid min-w-0 flex-1 grid-cols-7 gap-1" aria-label="Daily totals">
        {days.map((day) => {
          const selected = day.date === selectedDate;
          const height = day.logged ? Math.max(4, Math.round((day.session_rpe_load / top) * 100)) : 0;
          const state = dayStateOf(day);
          const mark = state === null || state === "logged" ? NOT_LOGGED_MARK : DAY_STATE_MARK[state];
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
                {/* A logged day's number carries its unit (medical-biomechanics review 2.1); it wraps under the number in a narrow column. */}
                <span className="flex flex-wrap items-baseline justify-center gap-x-0.5 text-xs font-semibold tabular-nums" data-testid="day-value">
                  {day.logged ? (
                    <>
                      <span>{formatAuNumber(day.session_rpe_load)}</span>{" "}
                      <span className="text-[10px] font-normal text-muted">{DAY_VALUE_UNIT}</span>
                    </>
                  ) : (
                    mark
                  )}
                </span>
                <span className="text-[10px] text-muted">{dayOfMonth(day.date)}</span>
              </button>
            </li>
          );
        })}
      </ol>
      </div>
      <div className="flex flex-wrap items-center gap-x-1">
        <p className="flex flex-wrap items-center gap-x-3 font-mono text-[11px] leading-[16px] tracking-[.06em] text-muted uppercase" data-testid="week-strip-legend">
          <span>{WEEK_STRIP_UNIT}</span>
          {(hasStates ? DAY_STATE_LEGEND_ITEMS : [{ mark: NOT_LOGGED_MARK, label: NOTHING_LOGGED_LABEL }]).map((item) => (
            <span key={item.label}>
              {item.mark} {item.label}
            </span>
          ))}
        </p>
        <LoadInfo name="Daily totals" method={METHODS.daily} confidence="logged" source={source} />
      </div>
    </div>
  );
}
