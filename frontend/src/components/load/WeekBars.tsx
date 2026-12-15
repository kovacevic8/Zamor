import type { DailyLoad } from "@/lib/api/types";
import { DAY_STATE_LEGEND_ITEMS, DAY_STATE_MARK, dayStateOf, dayStateWords } from "@/lib/load/coverage";
import { valueAxis } from "@/lib/load/axis";
import { formatAu } from "@/lib/load/format";
import { dayShort, weekdayShort } from "@/lib/load/week";
import { ValueAxisGrid, ValueAxisLabels } from "./ValueAxis";

export const WEEK_BARS_LABEL = "Day by day this week";
export const WEEK_BARS_LEGEND_DAY = "Load per day (AU)";
export const WEEK_BARS_LEGEND_HIGHEST = "Highest day this week";
export const WEEK_BARS_LEGEND_AVERAGE = "Average per day";

/**
 * "Mon 5 Oct 360 AU, Tue 6 Oct rest day, Wed 7 Oct not logged, Thu 8 Oct still to come, ..." for
 * assistive technology ("nothing logged" where the API does not say which, as in a shared view).
 */
export function describeWeekBars(days: DailyLoad[]): string {
  const parts = days.map((day) => `${dayShort(day.date)} ${day.logged ? formatAu(day.session_rpe_load) : dayStateWords(day)}`);
  const peak = highestDay(days);
  return `${WEEK_BARS_LABEL}: ${parts.join(", ")}${peak ? `; highest day: ${dayShort(peak.date)}` : ""}`;
}

/** The logged day with the largest load (the first of equals), or null in an empty week. */
export function highestDay(days: DailyLoad[]): DailyLoad | null {
  return days.reduce<DailyLoad | null>((best, day) => (day.logged && day.session_rpe_load > (best?.session_rpe_load ?? 0) ? day : best), null);
}

/**
 * The week as seven bars (design/zamor-handoff-v3 `.bars`): a thin, fully rounded bar per logged
 * day, the highest day in peach (named in the legend and in the accessible name, never colour
 * alone; it marks the largest bar, not a level), and the week's average per day as a dashed mint
 * line (a day without a session adds 0, as everywhere in the week's numbers). A day without a
 * bar says why in text (docs/DESIGN.md section 16.11): "Rest" for a day the athlete marked as a
 * rest day, "–" for a day not logged, "·" for a day still to come, with a legend; a plain dot
 * where the API does not say (a shared view). One `role="img"` whose name states every value in
 * AU and every such state in words. A value axis in AU (round ticks from 0, faint lines behind
 * the bars) lets a bar be read as a number (medical-biomechanics review 2.1). The
 * values are load numbers: the tile that shows this chart gives it an info control (AC7b.13).
 */
export function WeekBars({ days }: { days: DailyLoad[] }) {
  const axis = valueAxis(Math.max(0, ...days.map((day) => day.session_rpe_load)));
  // The bars are drawn against the axis top, so their heights match the numbers beside them.
  const top = axis?.top ?? 1;
  const peak = highestDay(days);
  const average = days.length > 0 ? days.reduce((sum, day) => sum + day.session_rpe_load, 0) / days.length : 0;
  const averagePct = Math.round((average / top) * 100);
  const hasStates = days.some((day) => day.state != null);
  return (
    <div className="app-bars-box flex flex-col gap-3" data-testid="week-bars">
      <div className="flex gap-2">
      {axis ? <ValueAxisLabels axis={axis} className="app-bars w-8" /> : null}
      <div role="img" aria-label={describeWeekBars(days)} data-load-number="" className="app-bars relative flex min-w-0 flex-1 shrink-0 items-end gap-2">
        {axis ? <ValueAxisGrid axis={axis} /> : null}
        {days.map((day, index) => (
          <span key={day.date} className="relative flex h-full min-w-0 flex-1 items-end justify-center">
            {day.logged && day.session_rpe_load > 0 ? (
              <span
                className="app-bar"
                data-peak={peak?.date === day.date ? "true" : undefined}
                // True to the axis; a fixed 2px floor keeps a small day visible without inflating it.
                style={{ height: `${String(Math.round((day.session_rpe_load / top) * 1000) / 10)}%`, minHeight: "2px", animationDelay: `${String(index * 60)}ms` }}
              />
            ) : (
              <DayMark day={day} />
            )}
          </span>
        ))}
        {average > 0 ? <span className="app-avg-line pointer-events-none absolute inset-x-0" style={{ bottom: `${String(averagePct)}%` }} /> : null}
      </div>
      </div>
      <div aria-hidden="true" className="-mt-1.5 flex gap-2 font-mono text-[11px] tracking-[.08em] text-muted uppercase">
        {/* Under the axis column: nothing, so each letter stays under its bar. */}
        {axis ? <span className="w-8 shrink-0" /> : null}
        {days.map((day) => (
          <span key={day.date} className={`min-w-0 flex-1 text-center ${peak?.date === day.date ? "text-accent" : ""}`}>
            {weekdayShort(day.date).charAt(0)}
          </span>
        ))}
      </div>
      <div aria-hidden="true" className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] leading-[18px] text-muted">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-foreground" />
          {WEEK_BARS_LEGEND_DAY}
        </span>
        {peak ? (
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-accent" />
            {WEEK_BARS_LEGEND_HIGHEST}
          </span>
        ) : null}
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3.5 border-t-[1.5px] border-dashed border-focus" />
          {WEEK_BARS_LEGEND_AVERAGE}
        </span>
        {/* The marks that stand where a day has no bar ("Rest" names itself). */}
        {hasStates
          ? DAY_STATE_LEGEND_ITEMS.map((item) => (
              <span key={item.label} className="inline-flex items-center gap-1.5" data-testid="week-bars-state">
                <span className="font-mono text-[10px] text-foreground">{item.mark}</span>
                {item.label}
              </span>
            ))
          : null}
      </div>
    </div>
  );
}

/** What stands where a day has no bar: the state's text mark, or the plain dot when the state is unknown. */
function DayMark({ day }: { day: DailyLoad }) {
  const state = dayStateOf(day);
  if (state === null || state === "logged") return <span className="app-bar-rest" />;
  return (
    <span className="font-mono text-[10px] leading-[12px] tracking-[.04em] text-muted uppercase" data-day-state={state}>
      {DAY_STATE_MARK[state]}
    </span>
  );
}
