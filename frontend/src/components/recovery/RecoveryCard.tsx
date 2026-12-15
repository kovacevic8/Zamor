import { SourceBadge } from "@/components/ui";
import type { RecoveryMetricOut } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import {
  LOWER_PRECISION_LABEL,
  MEASURED_LABEL,
  METRIC_TITLES,
  SHOW_VALUES,
  SPARKLINE_CAPTION,
  SPARKLINE_EMPTY,
  fromNightsLine,
  isLowerPrecision,
  latestLine,
  notEnoughDataLine,
  notEnoughNightsLine,
  rangeLine,
  sourceLine,
  sparklineSummary,
  weekAverageLine,
} from "@/lib/recovery/copy";
import { metricValueText, rangeText } from "@/lib/recovery/format";
import { illnessDaysLine } from "@/lib/recovery/illnessCopy";
import { Sparkline } from "./Sparkline";

type RecoveryCardProps = {
  metric: RecoveryMetricOut;
  /** The API's `today` (end of the 28-day series). */
  today: string;
  /** Days of the 28-day window with an illness note (the API's `dates`, oldest first): marked on the line and listed as text. */
  illnessDates?: readonly string[];
};

const PILL = "inline-flex items-center rounded-full border border-border bg-surface px-2 py-0.5 text-xs";

/**
 * One recovery metric (docs/LOAD_MODEL.md section 11.2, AC6.3). The headline is the mean of the
 * last 7 days (the API's `week_mean`, "7-day average · from 6 nights"), or "Not enough nights
 * this week" when the API sends none; then the latest single value as context, the engine's
 * descriptive sentence verbatim, and the range most of the last 28 days fell in (the API's 10th
 * to 90th percentile, `usual_low` / `usual_high`, under the API's `range_label`; or "not enough
 * data"). The pills: "Measured", the source app (the API's selection, plus "also from" the other
 * stored sources), how many values the range rests on ("From 14 nights", the API's `n`, in
 * place of a confidence badge: docs/research/medical-biomechanics-review.md 2.5) and "Less
 * precise; trend only" when the API marks the metric `precision: "lower"`. Last a 28-day
 * sparkline whose values are also listed as text; its band covers the days the range was
 * computed from. Neutral styling throughout: no colour says good or bad.
 */
export function RecoveryCard({ metric, today, illnessDates = [] }: RecoveryCardProps) {
  const { summary, series } = metric;
  const title = METRIC_TITLES[metric.metric];
  const headingId = `recovery-${metric.metric}-heading`;
  const range = rangeText(metric.metric, summary.usual_low, summary.usual_high);
  const source = sourceLine(metric.source_app, metric.other_sources);
  const hasLatest = summary.latest_value !== null && summary.latest_date !== null;
  const illnessLine = illnessDaysLine(illnessDates);
  const hasRange = summary.usual_low !== null && summary.usual_high !== null;
  // Unrounded, as the API sends them; drawn only over the days the range was computed from.
  const band = summary.usual_low !== null && summary.usual_high !== null ? { low: summary.usual_low, high: summary.usual_high, lastDay: summary.baseline_end } : null;
  const unit = summary.count_unit;

  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-3 rounded-card bg-surface p-4 shadow-card" data-testid={`recovery-${metric.metric}`}>
      <div className="flex flex-col gap-1">
        <h2 id={headingId} className="text-lg font-bold">
          {title}
        </h2>
        {hasLatest ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className={`${PILL} font-semibold text-foreground`} data-testid="measured-label">
              {summary.label || MEASURED_LABEL}
            </span>
            {source ? <span className={`${PILL} text-muted`}>{source}</span> : summary.source ? <SourceBadge source={summary.source} /> : null}
            {hasRange ? (
              <span className={`${PILL} text-muted tabular-nums`} data-testid="recovery-days">
                {fromNightsLine(summary.n, unit)}
              </span>
            ) : null}
            {isLowerPrecision(metric) ? (
              <span className={`${PILL} text-muted`} data-testid="recovery-precision">
                {LOWER_PRECISION_LABEL}
              </span>
            ) : null}
          </div>
        ) : null}
      </div>

      {hasLatest && summary.week_mean !== null ? (
        <p className="flex flex-wrap items-baseline gap-x-2">
          <span className="text-2xl font-bold tabular-nums" data-testid="recovery-headline">
            {metricValueText(metric.metric, summary.week_mean)}
          </span>
          <span className="text-sm text-muted tabular-nums" data-testid="recovery-week">
            {weekAverageLine(summary.week_n, unit)}
          </span>
        </p>
      ) : hasLatest ? (
        <p className="text-base font-semibold tabular-nums" data-testid="recovery-not-enough-nights">
          {notEnoughNightsLine(summary.week_n, summary.min_week_n, unit)}
        </p>
      ) : null}
      {hasLatest ? (
        <p className="text-sm text-muted tabular-nums" data-testid="recovery-latest">
          {latestLine(metricValueText(metric.metric, summary.latest_value))} · {formatDate(summary.latest_date ?? "")}
        </p>
      ) : null}

      <p className="text-sm" data-testid="recovery-sentence">
        {summary.sentence}
      </p>

      {range ? (
        <p className="text-sm text-muted" data-testid="recovery-range">
          {rangeLine(range, summary.range_label)}
        </p>
      ) : hasLatest && summary.week_mean !== null ? (
        <p className="text-sm font-medium" data-testid="recovery-not-enough">
          {notEnoughDataLine(summary.n, summary.min_n)}
        </p>
      ) : null}

      {hasLatest || series.length > 0 ? (
        <figure className="flex flex-col gap-1">
          <figcaption className="text-xs font-medium text-muted">{SPARKLINE_CAPTION}</figcaption>
          {series.length > 0 ? (
            <>
              <Sparkline points={series} end={today} band={band} marks={illnessDates} />
              {illnessLine ? (
                <p className="flex items-center gap-2 text-xs text-muted" data-testid="recovery-illness-days">
                  <span aria-hidden="true" className="h-3 border-l border-dashed border-current" />
                  {illnessLine}
                </p>
              ) : null}
              <p className="sr-only">{sparklineSummary(title, series.length)}</p>
              <details className="text-sm">
                <summary className="inline-flex min-h-11 cursor-pointer items-center font-semibold text-primary">{SHOW_VALUES}</summary>
                <ul className="flex flex-col gap-0.5 pt-1" aria-label={`${title}, ${SPARKLINE_CAPTION.toLowerCase()}`}>
                  {series.map((point) => (
                    <li key={point.date} className="flex justify-between gap-3 tabular-nums">
                      <span>{formatDate(point.date)}</span>
                      <span>{metricValueText(metric.metric, point.value)}</span>
                    </li>
                  ))}
                </ul>
              </details>
            </>
          ) : (
            <p className="text-sm text-muted">{SPARKLINE_EMPTY}</p>
          )}
        </figure>
      ) : null}
    </section>
  );
}
