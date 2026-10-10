"use client";

import { Button, Card, ConfidenceDots } from "@/components/ui";
import { cn } from "@/lib/cn";
import { formatAu, formatAuNumber } from "@/lib/load/format";
import type { RegionHistory, WeekSlot } from "@/lib/load/hooks";
import { addDays, dayMonthShort, dayShort } from "@/lib/load/week";

type RegionHistoryCardProps = {
  regionId: string;
  history: RegionHistory;
  /** The shown week's start; its seven bars are drawn in the primary colour. */
  weekStart: string;
  /** The region's confidence this week, shown next to the average. */
  confidence: number | null | undefined;
};

export const HISTORY_HEADING = "Last 28 days";
export const HISTORY_CAPTION = "daily estimate (AU)";
export const HISTORY_LOADING = "Fetching earlier weeks";
export const NOT_AVAILABLE_DAY = "not available";

type Day =
  | { kind: "value"; date: string; value: number }
  | { kind: "loading"; date: string }
  | { kind: "missing"; date: string };

/** The seven days of one week slot for a region: values, skeletons, or "not available". */
export function daysOf(slot: WeekSlot, regionId: string): Day[] {
  return Array.from({ length: 7 }, (_, index) => {
    const date = addDays(slot.start, index);
    if (slot.loading) return { kind: "loading", date };
    if (!slot.data) return { kind: "missing", date };
    const region = slot.data.regions.find((candidate) => candidate.region_id === regionId);
    const value = region?.by_day.find((day) => day.date === date)?.total ?? region?.by_day[index]?.total ?? 0;
    return { kind: "value", date, value };
  });
}

/** The notice line for failed weeks: "1 of the 4 weeks couldn't be fetched." */
export function describeFailures(failed: number): string | null {
  if (failed <= 0) return null;
  return `${String(failed)} of the 4 weeks couldn't be fetched.`;
}

/**
 * The "Last 28 days" card of the region detail (docs/DESIGN.md section 5): one bar per day over
 * the four weeks ending with the shown week, the shown week in primary and earlier weeks
 * lighter, a dashed line at the mean of the days shown. Every bar carries its date and value
 * in its accessible name; the mean is printed with the region's confidence, so nothing is
 * conveyed by colour or height alone.
 */
export function RegionHistoryCard({ regionId, history, weekStart, confidence }: RegionHistoryCardProps) {
  const weeks = history.weeks.map((slot) => ({ slot, days: daysOf(slot, regionId) }));
  const values = weeks.flatMap(({ days }) => days.flatMap((day) => (day.kind === "value" ? [day.value] : [])));
  const max = Math.max(1, ...values);
  const mean = values.length > 0 ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
  const failureNotice = describeFailures(history.failed);

  return (
    <Card as="section" aria-labelledby="region-history-heading" className="flex flex-col gap-3">
      <div className="flex items-baseline justify-between gap-2">
        <h2 id="region-history-heading" className="text-lg font-bold">
          {HISTORY_HEADING}
        </h2>
        <p className="text-xs text-muted">{HISTORY_CAPTION}</p>
      </div>

      {history.weeks.length === 0 ? (
        <p role="status" className="text-sm text-muted">
          {HISTORY_LOADING}
        </p>
      ) : (
        <>
          {history.loading ? (
            <p role="status" className="sr-only">
              {HISTORY_LOADING}
            </p>
          ) : null}
          <div className="relative">
            {mean !== null ? (
              <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-x-0 z-[1] border-t border-dashed border-foreground/60"
                style={{ bottom: `calc(1.25rem + ${String((mean / max) * 6)}rem)` }}
                data-testid="history-mean-line"
              />
            ) : null}
            <ol className="flex items-end gap-1.5" aria-label="Daily estimates over the last 28 days">
              {weeks.map(({ slot, days }) => (
                <li key={slot.start} className="flex min-w-0 flex-1 flex-col gap-1">
                  <ol className="flex h-24 items-end gap-px" aria-label={`Week of ${dayShort(slot.start)}`}>
                    {days.map((day) => {
                      if (day.kind === "loading") {
                        return (
                          <li
                            key={day.date}
                            aria-hidden="true"
                            className="h-6 flex-1 animate-pulse rounded-t-sm bg-surface-muted"
                            data-testid="history-skeleton"
                          />
                        );
                      }
                      if (day.kind === "missing") {
                        return (
                          <li
                            key={day.date}
                            aria-label={`${dayShort(day.date)}, ${NOT_AVAILABLE_DAY}`}
                            title={`${dayShort(day.date)}: ${NOT_AVAILABLE_DAY}`}
                            className="h-full flex-1 rounded-t-sm border border-dashed border-border"
                            data-testid="history-missing"
                          />
                        );
                      }
                      const height = day.value > 0 ? Math.max(4, Math.round((day.value / max) * 100)) : 0;
                      const current = slot.start === weekStart;
                      return (
                        <li
                          key={day.date}
                          aria-label={`${dayShort(day.date)}, estimated ${formatAu(day.value)}`}
                          title={`${dayShort(day.date)}: estimated ${formatAu(day.value)}`}
                          className="flex h-full flex-1 items-end"
                          data-testid="history-bar"
                          data-current={current}
                        >
                          <span
                            aria-hidden="true"
                            className={cn("block w-full rounded-t-sm", current ? "bg-primary" : "bg-primary/35")}
                            style={{ height: `${String(height)}%` }}
                          />
                        </li>
                      );
                    })}
                  </ol>
                  <p className="truncate text-center text-[10px] text-muted" aria-hidden="true">
                    {dayMonthShort(slot.start)}
                  </p>
                </li>
              ))}
            </ol>
          </div>
          {mean !== null ? (
            <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm" data-testid="history-mean">
              <span>
                Average of the {String(values.length)} days shown:{" "}
                <span className="font-semibold tabular-nums">Estimated {formatAu(mean)}</span>
              </span>
              <ConfidenceDots value={confidence} />
              <span className="text-xs text-muted">(confidence for this week)</span>
            </p>
          ) : null}
          <p className="text-xs text-muted">
            This week in solid blue, earlier weeks lighter; the dashed line is the average of the days
            shown. Largest day: estimated {formatAuNumber(max)} AU.
          </p>
          {failureNotice ? (
            <div className="flex flex-wrap items-center gap-2 text-sm" role="status">
              <span>{failureNotice}</span>
              <Button variant="ghost" className="px-2 text-sm" onClick={history.retry}>
                Try again
              </Button>
            </div>
          ) : null}
        </>
      )}
    </Card>
  );
}
