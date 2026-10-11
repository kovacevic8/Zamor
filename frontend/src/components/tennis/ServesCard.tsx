import { Card, SourceBadge } from "@/components/ui";
import { ConfidenceOrUnknown } from "@/components/load/LoadStat";
import type { WeeklyServes } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { dayShort, weekdayShort } from "@/lib/load/week";
import { NO_SERVES_MESSAGE, SERVES_HEADING, SERVES_NOTE } from "@/lib/tennis/copy";
import { describeServesVs4Weeks, describeServesVsLastWeek, formatServes } from "@/lib/tennis/serves";

/**
 * The weekly serve count on Trends (docs/LOAD_MODEL.md section 9): the total with the API's
 * "Reported" label, its confidence and source, a day strip with the number printed on every
 * day, and the neutral comparisons "vs last week" and "vs your average of the last 4 weeks".
 * A count, not AU; never compared with a "safe" number.
 */
export function ServesCard({ serves }: { serves: WeeklyServes }) {
  const max = Math.max(1, ...serves.by_day.map((day) => day.total));
  const vsLastWeek = describeServesVsLastWeek(serves.change_vs_previous_week_pct);
  const vs4Weeks = describeServesVs4Weeks(serves.change_vs_4_week_average_pct);
  return (
    <Card as="section" aria-labelledby="serves-heading" className="flex flex-col gap-3" data-testid="serves-card">
      <div className="flex flex-col gap-1">
        <h2 id="serves-heading" className="text-lg font-bold">
          {SERVES_HEADING}
        </h2>
        <p className="text-xs font-semibold tracking-wide text-muted uppercase">
          {serves.label} · {SERVES_NOTE}
        </p>
        <p className="text-3xl font-black tabular-nums" data-testid="serves-total">
          {formatServes(serves.total)}
        </p>
        {serves.total > 0 ? (
          <div className="flex flex-wrap items-center gap-1.5">
            <ConfidenceOrUnknown value={serves.confidence} />
            {serves.source ? <SourceBadge source={serves.source} /> : null}
          </div>
        ) : null}
      </div>
      {serves.total === 0 ? <p className="text-sm text-muted">{NO_SERVES_MESSAGE}</p> : null}
      {vsLastWeek || vs4Weeks ? (
        <div className="flex flex-col gap-0.5 text-sm font-medium">
          {vsLastWeek ? <p data-testid="serves-vs-last-week">{vsLastWeek}</p> : null}
          {vs4Weeks ? <p data-testid="serves-vs-4-weeks">{vs4Weeks}</p> : null}
        </div>
      ) : null}
      <ol className="grid grid-cols-7 gap-1" aria-label="Serves by day">
        {serves.by_day.map((day) => {
          const height = day.total > 0 ? Math.max(6, Math.round((day.total / max) * 100)) : 0;
          return (
            <li key={day.date} className="flex min-w-0 flex-col items-center gap-1" data-testid="serve-day">
              <span className="sr-only">{`${dayShort(day.date)}: ${formatServes(day.total)}`}</span>
              <span className="text-xs text-muted" aria-hidden="true">
                {weekdayShort(day.date)}
              </span>
              <span className="flex h-12 w-full items-end justify-center" aria-hidden="true">
                <span className={cn("w-4 rounded-t", day.total > 0 ? "bg-primary" : "h-1 bg-surface-muted")} style={day.total > 0 ? { height: `${String(height)}%` } : undefined} />
              </span>
              <span className="text-xs font-semibold tabular-nums" aria-hidden="true">
                {day.total}
              </span>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}
