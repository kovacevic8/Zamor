import { useId } from "react";
import { coverageParts, type WeekCoverage } from "@/lib/load/coverage";
import { formatDaysLogged, formatPct } from "@/lib/load/format";

type CompletenessIndicatorProps = {
  daysLogged: number;
  /** 0..1 as returned by the API (days_logged / 7). */
  completeness: number;
  totalDays?: number;
  /**
   * The screen already prints "N of 7 days logged" beside its day bars (Today, Detailed): the
   * text row and the bar are then for assistive technology only.
   */
  quiet?: boolean;
  /**
   * The athlete's own view (`WeeklySummary.coverage`): rest days, days not logged and days still
   * to come are then named beside the days logged, and the bar counts logged plus rest days over
   * the days elapsed.
   */
  coverage?: WeekCoverage | null;
};

/**
 * "3 of 7 days logged" with a progress bar; the text carries the meaning, the bar repeats it.
 * The percentage is only in the bar's value text: printing it too stated one fact three times
 * (docs/research/app-data-audit.md, noise 3).
 */
export function CompletenessIndicator({
  daysLogged,
  completeness,
  totalDays = 7,
  quiet = false,
  coverage = null,
}: CompletenessIndicatorProps) {
  const labelId = useId();
  const parts = coverage ? coverageParts(coverage) : [];
  const accounted = coverage ? Math.min(coverage.days_elapsed, coverage.days_logged + coverage.rest_days) : daysLogged;
  const outOf = coverage ? coverage.days_elapsed : totalDays;
  const percent = Math.round(Math.min(1, Math.max(0, coverage ? (coverage.completeness ?? 0) : completeness)) * 100);
  const sentence = [formatDaysLogged(daysLogged, totalDays), ...parts].join(", ");
  return (
    <div className="flex flex-col gap-1">
      {quiet ? null : (
        <div className="text-sm">
          <span id={labelId} className="font-medium">
            {formatDaysLogged(daysLogged, totalDays)}
          </span>
          {parts.length > 0 ? (
            <span className="text-muted" data-testid="coverage-parts">
              {" · "}
              {parts.join(" · ")}
            </span>
          ) : null}
        </div>
      )}
      <div
        role="progressbar"
        aria-labelledby={quiet ? undefined : labelId}
        aria-label={quiet ? formatDaysLogged(daysLogged, totalDays) : undefined}
        aria-valuemin={0}
        aria-valuemax={outOf}
        aria-valuenow={accounted}
        aria-valuetext={coverage ? sentence : `${sentence} (${formatPct(percent)})`}
        className={quiet ? "sr-only" : "h-2 w-full overflow-hidden rounded-full bg-surface-muted"}
      >
        <div className="h-full rounded-full bg-primary" style={{ width: `${String(percent)}%` }} />
      </div>
    </div>
  );
}
