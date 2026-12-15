/**
 * The value axis of the daily load bars (Today's day-by-day bars, the Trends day strip):
 * medical-biomechanics review 2.1, "add a value axis; the bars currently have no numbers on
 * them". Round ticks in AU from 0 to a "nice" top at or above the week's largest day, so a bar's
 * height can be read against a number. The bars are scaled to `top`, not to the largest day.
 */

export type ValueAxis = {
  /** The value at the top of the chart; every bar is drawn as `value / top`. */
  top: number;
  /** The tick values, 0 first, `top` last. */
  ticks: number[];
};

const STEPS = [1, 2, 2.5, 5, 10] as const;

/**
 * Ticks for a chart whose largest value is `max`: about three intervals of 1, 2, 2.5 or 5 times
 * a power of ten. Null when there is nothing to draw (no positive value).
 */
export function valueAxis(max: number, intervals = 3): ValueAxis | null {
  if (!Number.isFinite(max) || max <= 0) return null;
  const raw = max / intervals;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  // Whole AU only: a fractional step (2.5 below 10, anything below 1) would print uneven labels.
  const factor = STEPS.find((candidate) => candidate * magnitude >= raw && Number.isInteger(candidate * magnitude)) ?? 10;
  const step = Math.max(1, Math.round(factor * magnitude));
  const top = Math.ceil(max / step) * step;
  const ticks: number[] = [];
  for (let value = 0; value <= top; value += step) ticks.push(value);
  return { top, ticks };
}
