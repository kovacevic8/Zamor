import { cn } from "@/lib/cn";
import type { ValueAxis } from "@/lib/load/axis";
import { formatAuNumber } from "@/lib/load/format";

/** A tick's height in the chart, as a CSS `bottom`. */
export function tickBottom(value: number, axis: ValueAxis): string {
  return `${String(Math.round((value / axis.top) * 1000) / 10)}%`;
}

/**
 * The numbers of a bar chart's value axis (AU), in a column as tall as the bars, each at its
 * height. Decorative for assistive technology: the chart's own accessible text already states
 * every day's value. The legend beside the chart names the unit.
 */
export function ValueAxisLabels({ axis, className }: { axis: ValueAxis; className?: string }) {
  return (
    <div aria-hidden="true" className={cn("relative shrink-0 font-mono text-[10px] leading-none text-muted tabular-nums", className)} data-testid="value-axis">
      {axis.ticks.map((value) => (
        <span key={value} className="absolute right-0 translate-y-1/2 whitespace-nowrap" style={{ bottom: tickBottom(value, axis) }} data-tick={value}>
          {formatAuNumber(value)}
        </span>
      ))}
    </div>
  );
}

/** Faint horizontal lines at each tick, drawn behind the bars (inside a positioned chart). */
export function ValueAxisGrid({ axis }: { axis: ValueAxis }) {
  return (
    <>
      {axis.ticks.map((value) => (
        <span
          key={value}
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0"
          style={{ bottom: tickBottom(value, axis), borderTop: "1px solid var(--app-row-line, var(--border))" }}
          data-gridline={value}
        />
      ))}
    </>
  );
}
