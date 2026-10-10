import { useId } from "react";
import { ConfidenceBadge, ConfidenceDots, SourceBadge } from "@/components/ui";
import type { Source } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { CONFIDENCE_NOT_AVAILABLE, ESTIMATED_LABEL, formatAu, loadLabel } from "@/lib/load/format";

export const EXPLAIN_BUTTON_LABEL = "How was this calculated?";

type LoadStatProps = {
  /** "Weekly total", "Strain", ... Rendered as "Estimated weekly total". */
  label: string;
  value: number | null | undefined;
  /** How to render the value. Defaults to `formatAu` (integer + " AU"). */
  format?: (value: number | null | undefined) => string;
  /** 0..1, or null when the engine had nothing to base a confidence on. */
  confidence: number | null | undefined;
  /** Where the inputs came from (`LoadEstimate.source`); shown next to the confidence. */
  source?: Source;
  /** One short plain-words line under the number. */
  hint?: string;
  /** Shows the "How was this calculated?" button (AC2.4). */
  onExplain?: () => void;
  size?: "md" | "lg";
  /** Drops the card chrome, for a stat that already sits inside a card. */
  bare?: boolean;
  className?: string;
  /** Used by the body map to count the whole-body stat as a labelled region. */
  "data-region-id"?: string;
};

/** Shown instead of the badge when confidence is null, so the slot is never empty. */
export function ConfidenceOrUnknown({ value }: { value: number | null | undefined }) {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return (
      <span className="inline-flex items-center rounded-full border border-dashed border-border px-2 py-0.5 text-xs text-muted">
        {CONFIDENCE_NOT_AVAILABLE}
      </span>
    );
  }
  return <ConfidenceBadge value={value} />;
}

/**
 * One load number. Always prefixed "Estimated", always with its unit and a confidence word
 * (docs/SAFETY_AND_LANGUAGE.md); optionally opens "How was this calculated?".
 */
export function LoadStat({
  label,
  value,
  format = formatAu,
  confidence,
  source,
  hint,
  onExplain,
  size = "md",
  bare = false,
  className,
  "data-region-id": regionId,
}: LoadStatProps) {
  const labelId = useId();
  const text = loadLabel(label);
  return (
    <div
      className={cn("flex flex-col gap-1", !bare && "rounded-card bg-surface p-4 shadow-card", className)}
      data-testid="load-stat"
      data-region-id={regionId}
    >
      <p id={labelId} className="text-xs font-semibold tracking-wide text-muted uppercase">
        {text}
      </p>
      <p
        className={cn("font-black tabular-nums", size === "lg" ? "text-4xl" : "text-xl")}
        data-testid="load-stat-value"
      >
        {format(value)}
      </p>
      <div className="flex flex-wrap items-center gap-1.5">
        <ConfidenceOrUnknown value={confidence} />
        {source ? <SourceBadge source={source} /> : null}
      </div>
      {hint ? <p className="text-sm text-muted">{hint}</p> : null}
      {onExplain ? (
        <button
          type="button"
          onClick={onExplain}
          aria-describedby={labelId}
          className="mt-1 inline-flex min-h-11 items-center self-start rounded-button text-sm font-semibold text-primary underline-offset-2 hover:underline"
        >
          {EXPLAIN_BUTTON_LABEL}
        </button>
      ) : null}
    </div>
  );
}

type CompactLoadValueProps = {
  value: number | null | undefined;
  confidence: number | null | undefined;
  /** Aligns the two lines to the right (list rows) or the left (stat cards). */
  align?: "start" | "end";
  className?: string;
};

/**
 * The compact form for list rows and stat cards (docs/DESIGN.md section 5): "Estimated 1,240 AU"
 * with confidence dots. Same guarantees as `LoadStat`, less room. The number and its unit never
 * wrap apart; in the narrow stat cards (`align="start"`) "Estimated" sits on its own line.
 */
export function CompactLoadValue({ value, confidence, align = "end", className }: CompactLoadValueProps) {
  const stacked = align === "start";
  return (
    <span
      className={cn("flex flex-col gap-0.5", stacked ? "items-start" : "items-end text-right", className)}
      data-testid="compact-load-value"
    >
      <span className={cn("text-sm font-semibold tabular-nums", stacked && "flex flex-col")}>
        <span className="text-xs font-medium text-muted">{ESTIMATED_LABEL} </span>
        <span className="whitespace-nowrap">{formatAu(value)}</span>
      </span>{" "}
      <ConfidenceDots value={confidence} />
    </span>
  );
}
