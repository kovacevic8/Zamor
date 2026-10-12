import { ConfidenceBadge, SourceBadge } from "@/components/ui";
import type { RecoveryMetricOut } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import {
  MEASURED_LABEL,
  METRIC_TITLES,
  SHOW_VALUES,
  SPARKLINE_CAPTION,
  SPARKLINE_EMPTY,
  notEnoughDataLine,
  sourceLine,
  sparklineSummary,
  usualRangeLine,
} from "@/lib/recovery/copy";
import { metricValueText, rangeText } from "@/lib/recovery/format";
import { Sparkline } from "./Sparkline";

type RecoveryCardProps = {
  metric: RecoveryMetricOut;
  /** The API's `today` (end of the 28-day series). */
  today: string;
};

const PILL = "inline-flex items-center rounded-full border border-border bg-surface px-2 py-0.5 text-xs";

/**
 * One recovery metric (docs/LOAD_MODEL.md section 11.2, AC6.3): the latest measured value, the
 * engine's descriptive sentence verbatim, the usual range (or "not enough data"), "Measured",
 * the source app (the API's selection, plus "also from" the other stored sources) and the confidence, and a 28-day sparkline whose values are also listed as
 * text. Neutral styling throughout: no colour says good or bad.
 */
export function RecoveryCard({ metric, today }: RecoveryCardProps) {
  const { summary, series } = metric;
  const title = METRIC_TITLES[metric.metric];
  const headingId = `recovery-${metric.metric}-heading`;
  const range = rangeText(metric.metric, summary.usual_low, summary.usual_high);
  const source = sourceLine(metric.source_app, metric.other_sources);
  const hasLatest = summary.latest_value !== null && summary.latest_date !== null;
  const band = summary.usual_low !== null && summary.usual_high !== null ? { low: summary.usual_low, high: summary.usual_high } : null;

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
            {summary.confidence !== null ? <ConfidenceBadge value={summary.confidence} /> : null}
          </div>
        ) : null}
      </div>

      {hasLatest ? (
        <p className="flex flex-wrap items-baseline gap-x-2">
          <span className="text-2xl font-bold tabular-nums" data-testid="recovery-latest">
            {metricValueText(metric.metric, summary.latest_value)}
          </span>
          <span className="text-sm text-muted">{formatDate(summary.latest_date ?? "")}</span>
        </p>
      ) : null}

      <p className="text-sm" data-testid="recovery-sentence">
        {summary.sentence}
      </p>

      {range ? (
        <p className="text-sm text-muted" data-testid="recovery-range">
          {usualRangeLine(range)}
        </p>
      ) : hasLatest && summary.descriptor === "not_enough_data" ? (
        <p className="text-sm font-medium" data-testid="recovery-not-enough">
          {notEnoughDataLine(summary.n, summary.min_n)}
        </p>
      ) : null}

      {hasLatest || series.length > 0 ? (
        <figure className="flex flex-col gap-1">
          <figcaption className="text-xs font-medium text-muted">{SPARKLINE_CAPTION}</figcaption>
          {series.length > 0 ? (
            <>
              <Sparkline points={series} end={today} band={band} />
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
