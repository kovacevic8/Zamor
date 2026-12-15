import { Button } from "@/components/ui";
import { dayShort } from "@/lib/load/week";
import { CHECKIN_SCALE_NOTE, SLEEP_HOURS_LABEL, SLEEP_HOURS_SHORT, WELLNESS_METRICS, describeCheckinValues, formatSleepHours } from "@/lib/phase3/copy";
import type { SleepHoursSummary, WellnessBaseline, WellnessCheckin } from "@/lib/phase3/types";

type WellnessTableProps = {
  items: WellnessCheckin[];
  baselines: WellnessBaseline[];
  /** Hours slept as of the range's end (`WellnessRangeResponse.sleep`): its 28-day mean fills the mean row. */
  sleep?: SleepHoursSummary | null;
  /** Omitted for a read-only table (a check-in shared with a coach): no delete column. */
  onDelete?: (item: WellnessCheckin) => void;
  deleting?: boolean;
  /** Overrides the empty-state line and caption (the shared view names the athlete's range). */
  caption?: string;
};

export const WELLNESS_HEADING = "Wellness";
export const WELLNESS_TABLE_CAPTION = "Check-ins, last 14 days";
export const NO_CHECKINS_MESSAGE = "No check-ins in the last 14 days.";
export const MEAN_ROW_LABEL = "28-day mean";
/** The scale of every check-in item, printed beside the mean so "3.4" is never read without it. */
export const MEAN_SCALE_LABEL = "1 to 7";

/** The accessible name of a row's delete button. */
export function deleteCheckinLabel(item: WellnessCheckin): string {
  return `Delete check-in for ${dayShort(item.date)}`;
}

function formatMean(value: number | null): string {
  return value === null ? "–" : value.toFixed(1);
}

/**
 * The last 14 days of check-ins as a compact table (date and the four 1-7 values, newest
 * first) with the athlete's own 28-day means as the last row. Numbers only; no colours, no
 * scores, no advice.
 */
export function WellnessTable({ items, baselines, sleep, onDelete, deleting = false, caption = WELLNESS_TABLE_CAPTION }: WellnessTableProps) {
  const readOnly = onDelete === undefined;
  const sorted = [...items].sort((a, b) => b.date.localeCompare(a.date));
  const meanOf = (metric: string) => baselines.find((baseline) => baseline.metric === metric)?.mean_28d ?? null;
  const daysLogged = baselines[0]?.days_logged ?? 0;
  // The hours column appears once any shown day has hours; the athlete's own numbers, no target.
  const showHours = sorted.some((item) => typeof item.sleep_hours === "number");
  const extraColumns = showHours ? 1 : 0;

  if (sorted.length === 0 && daysLogged === 0) return <p className="text-sm text-muted">{NO_CHECKINS_MESSAGE}</p>;

  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-x-auto">
        <table className="w-full text-sm tabular-nums" data-testid="wellness-table">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr className="text-left text-xs text-muted">
              <th scope="col" className="py-1 pr-2 font-medium">
                Date
              </th>
              {WELLNESS_METRICS.map((metric) => (
                <th key={metric.key} scope="col" className="px-1 py-1 text-center font-medium" title={metric.label}>
                  <span aria-hidden="true">{metric.short}</span>
                  <span className="sr-only">{metric.label}</span>
                </th>
              ))}
              {showHours ? (
                <th scope="col" className="px-1 py-1 text-center font-medium" title={SLEEP_HOURS_LABEL}>
                  <span aria-hidden="true">{SLEEP_HOURS_SHORT}</span>
                  <span className="sr-only">{SLEEP_HOURS_LABEL}</span>
                </th>
              ) : null}
              {readOnly ? null : (
                <th scope="col" className="py-1 pl-2">
                  <span className="sr-only">Actions</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {sorted.length === 0 ? (
              <tr>
                <td colSpan={WELLNESS_METRICS.length + extraColumns + (readOnly ? 1 : 2)} className="py-2 text-muted">
                  {NO_CHECKINS_MESSAGE}
                </td>
              </tr>
            ) : null}
            {sorted.map((item) => (
              <tr key={item.date} className="border-t border-border" data-testid="wellness-row">
                <th scope="row" className="py-1 pr-2 text-left font-medium whitespace-nowrap">
                  {dayShort(item.date)}
                </th>
                {WELLNESS_METRICS.map((metric) => (
                  <td key={metric.key} className="px-1 py-1 text-center">
                    {item[metric.key]}
                  </td>
                ))}
                {showHours ? (
                  <td className="px-1 py-1 text-center whitespace-nowrap" data-testid="wellness-hours">
                    {typeof item.sleep_hours === "number" ? formatSleepHours(item.sleep_hours) : "–"}
                  </td>
                ) : null}
                {readOnly ? null : (
                  <td className="py-1 pl-2 text-right">
                    <Button
                      variant="ghost"
                      className="min-w-11 px-2 text-sm"
                      aria-label={deleteCheckinLabel(item)}
                      title={describeCheckinValues(item)}
                      disabled={deleting}
                      onClick={() => onDelete?.(item)}
                    >
                      <span aria-hidden="true">&times;</span>
                    </Button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="border-t border-border font-semibold" data-testid="wellness-means">
              <th scope="row" className="py-1 pr-2 text-left whitespace-nowrap">
                {MEAN_ROW_LABEL} <span className="font-normal text-muted" data-testid="wellness-mean-scale">({MEAN_SCALE_LABEL})</span>
              </th>
              {WELLNESS_METRICS.map((metric) => (
                <td key={metric.key} className="px-1 py-1 text-center">
                  {formatMean(meanOf(metric.key))}
                </td>
              ))}
              {showHours ? (
                <td className="px-1 py-1 text-center whitespace-nowrap">{typeof sleep?.mean_28d === "number" ? formatSleepHours(sleep.mean_28d) : "–"}</td>
              ) : null}
              {readOnly ? null : <td />}
            </tr>
          </tfoot>
        </table>
      </div>
      <p className="text-xs text-muted" data-testid="wellness-scale">
        {CHECKIN_SCALE_NOTE}
      </p>
      <p className="font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase" data-testid="wellness-days-logged">
        {String(daysLogged)} {daysLogged === 1 ? "day" : "days"} logged, last 28 days{daysLogged < 3 ? " · mean needs 3" : ""}
      </p>
    </div>
  );
}
