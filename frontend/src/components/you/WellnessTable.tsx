import { Button } from "@/components/ui";
import { dayShort } from "@/lib/load/week";
import { WELLNESS_METRICS, describeCheckinValues } from "@/lib/phase3/copy";
import type { WellnessBaseline, WellnessCheckin } from "@/lib/phase3/types";

type WellnessTableProps = {
  items: WellnessCheckin[];
  baselines: WellnessBaseline[];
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
export function WellnessTable({ items, baselines, onDelete, deleting = false, caption = WELLNESS_TABLE_CAPTION }: WellnessTableProps) {
  const readOnly = onDelete === undefined;
  const sorted = [...items].sort((a, b) => b.date.localeCompare(a.date));
  const meanOf = (metric: string) => baselines.find((baseline) => baseline.metric === metric)?.mean_28d ?? null;
  const daysLogged = baselines[0]?.days_logged ?? 0;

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
                <td colSpan={WELLNESS_METRICS.length + (readOnly ? 1 : 2)} className="py-2 text-muted">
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
                {MEAN_ROW_LABEL}
              </th>
              {WELLNESS_METRICS.map((metric) => (
                <td key={metric.key} className="px-1 py-1 text-center">
                  {formatMean(meanOf(metric.key))}
                </td>
              ))}
              {readOnly ? null : <td />}
            </tr>
          </tfoot>
        </table>
      </div>
      <p className="text-xs text-muted">
        Means over the 28 days before today, {String(daysLogged)} {daysLogged === 1 ? "day" : "days"} logged.
        {daysLogged < 3 ? " Shown once three days are logged." : ""}
      </p>
    </div>
  );
}
