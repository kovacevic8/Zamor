import { useId } from "react";
import { InfoDisclosure } from "@/components/ui";
import { formatDaysLogged, formatPct } from "@/lib/load/format";

type CompletenessIndicatorProps = {
  daysLogged: number;
  /** 0..1 as returned by the API (days_logged / 7). */
  completeness: number;
  totalDays?: number;
};

/** "3 of 7 days logged" with a progress bar; the text carries the meaning, the bar repeats it. */
export function CompletenessIndicator({
  daysLogged,
  completeness,
  totalDays = 7,
}: CompletenessIndicatorProps) {
  const labelId = useId();
  const percent = Math.round(Math.min(1, Math.max(0, completeness)) * 100);
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-baseline justify-between gap-2 text-sm">
        <span id={labelId} className="font-medium">
          {formatDaysLogged(daysLogged, totalDays)}
        </span>
        <span className="text-muted">{formatPct(percent)} complete</span>
      </div>
      <div
        role="progressbar"
        aria-labelledby={labelId}
        aria-valuemin={0}
        aria-valuemax={totalDays}
        aria-valuenow={daysLogged}
        aria-valuetext={`${formatDaysLogged(daysLogged, totalDays)} (${formatPct(percent)})`}
        className="h-2 w-full overflow-hidden rounded-full bg-surface-muted"
      >
        <div className="h-full rounded-full bg-primary" style={{ width: `${String(percent)}%` }} />
      </div>
      <InfoDisclosure summary="How missing days count">
        <p>Days with nothing logged count as 0 in this week&rsquo;s numbers.</p>
      </InfoDisclosure>
    </div>
  );
}
