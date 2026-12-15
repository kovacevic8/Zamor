import { addDays } from "@/lib/load/week";

type SparklineProps = {
  /** Oldest first, one value per date. */
  points: ReadonlyArray<{ date: string; value: number }>;
  /** Last day of the 28-day window (the API's `today`). */
  end: string;
  /**
   * The range most of the last 28 days fell in (the API's 10th to 90th percentile), drawn as a
   * neutral band when known. `lastDay` (the API's `baseline_end`) is the last day the range was
   * computed from: the band stops there, so the 7 days being averaged sit to its right.
   */
  band?: { low: number; high: number; lastDay?: string | null } | null;
  /** Days with an illness note (ISO dates): a neutral dashed line on each. The caller prints the same days as text. */
  marks?: readonly string[];
  days?: number;
};

const WIDTH = 280;
const HEIGHT = 56;
const PAD = 4;

function dayIndex(start: string, date: string): number {
  const a = Date.UTC(Number(start.slice(0, 4)), Number(start.slice(5, 7)) - 1, Number(start.slice(8, 10)));
  const b = Date.UTC(Number(date.slice(0, 4)), Number(date.slice(5, 7)) - 1, Number(date.slice(8, 10)));
  return Math.round((b - a) / 86_400_000);
}

/**
 * A small line of the last 28 days, purely visual (`aria-hidden`): the caller always prints the
 * values as text. Neutral colours only (no good/bad colouring); the range most of the last 28 days fell in is a muted band
 * over the days it was computed from.
 * Days without a value leave a gap in the line. A marked day (an illness note) is a dashed vertical
 * line in the same neutral colour, never a colour of its own.
 */
export function Sparkline({ points, end, band = null, marks = [], days = 28 }: SparklineProps) {
  const start = addDays(end, -(days - 1));
  const inWindow = points.filter((point) => {
    const index = dayIndex(start, point.date);
    return index >= 0 && index < days && Number.isFinite(point.value);
  });
  const values = inWindow.map((point) => point.value);
  if (band) values.push(band.low, band.high);
  const min = values.length > 0 ? Math.min(...values) : 0;
  const max = values.length > 0 ? Math.max(...values) : 1;
  const span = max - min || 1;
  const x = (index: number) => PAD + (index / Math.max(1, days - 1)) * (WIDTH - 2 * PAD);
  const y = (value: number) => HEIGHT - PAD - ((value - min) / span) * (HEIGHT - 2 * PAD);

  // Split into runs of consecutive days so a missing day is a visible gap.
  const runs: string[] = [];
  let current: string[] = [];
  let previous: number | null = null;
  for (const point of inWindow) {
    const index = dayIndex(start, point.date);
    if (previous !== null && index !== previous + 1 && current.length > 0) {
      runs.push(current.join(" "));
      current = [];
    }
    current.push(`${current.length === 0 ? "M" : "L"}${x(index).toFixed(1)},${y(point.value).toFixed(1)}`);
    previous = index;
  }
  if (current.length > 0) runs.push(current.join(" "));
  // The band covers the days of the range's own window that are on the line (none: full width).
  const bandLast = band?.lastDay ? Math.min(days - 1, Math.max(0, dayIndex(start, band.lastDay))) : days - 1;
  const markIndexes = [...new Set(marks.map((date) => dayIndex(start, date)))].filter((index) => index >= 0 && index < days);

  return (
    <svg
      viewBox={`0 0 ${String(WIDTH)} ${String(HEIGHT)}`}
      className="h-14 w-full text-muted"
      aria-hidden="true"
      focusable="false"
      preserveAspectRatio="none"
      data-testid="sparkline"
    >
      {band ? (
        <rect
          x={PAD}
          width={Math.max(1, x(bandLast) - PAD)}
          y={y(band.high)}
          height={Math.max(1, y(band.low) - y(band.high))}
          className="fill-surface-muted"
          data-testid="sparkline-band"
        />
      ) : null}
      {markIndexes.map((index) => (
        <line
          key={index}
          x1={x(index)}
          x2={x(index)}
          y1={0}
          y2={HEIGHT}
          stroke="currentColor"
          strokeWidth={1}
          strokeDasharray="2 3"
          strokeOpacity={0.7}
          vectorEffect="non-scaling-stroke"
          data-testid="sparkline-mark"
        />
      ))}
      {runs.map((d) => (
        <path key={d} d={d} fill="none" stroke="currentColor" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
      ))}
      {inWindow.map((point) => (
        <circle key={point.date} cx={x(dayIndex(start, point.date))} cy={y(point.value)} r={1.8} fill="currentColor" />
      ))}
    </svg>
  );
}
