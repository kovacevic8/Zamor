import { useId, type ReactNode } from "react";
import { ConfidenceBadge, SourceBadge } from "@/components/ui";
import type { Source } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { CONFIDENCE_NOT_AVAILABLE, formatAu, loadLabel } from "@/lib/load/format";
import { METHODS, type ScienceAnchor } from "@/lib/load/method";
import { LoadInfo, type LoadInfoProps } from "./LoadInfo";

export const EXPLAIN_BUTTON_LABEL = "How was this calculated?";
/** Shown after the label of a number in AU (design/zamor-handoff: "Weekly total · est."). */
export const EST_SUFFIX = " \u00b7 est.";

/** "1,360 AU" -> the number and its unit, so the unit can be set small beside it (`.num small`). */
export function splitUnit(text: string): { number: string; unit: string | null } {
  const match = /^(.*\S)\s+(AU)$/.exec(text);
  return match ? { number: match[1] ?? text, unit: match[2] ?? null } : { number: text, unit: null };
}

type LoadStatProps = {
  /** "Weekly total", "Strain", ... Shown as is (no "Estimated" since Phase 7b, AC7b.13). */
  label: string;
  /** A short qualifier after the label ("so far" for a week in progress): "Weekly total · so far · est.". */
  qualifier?: string;
  /** How the number is worked out, for its info control (`METHODS`). */
  method?: string;
  /** The section of the Science page its info control links to (`LoadInfo`). */
  anchor?: ScienceAnchor;
  value: number | null | undefined;
  /** How to render the value. Defaults to `formatAu` (integer + " AU"). */
  format?: (value: number | null | undefined) => string;
  /**
   * 0..1, or null when the engine had nothing to base a confidence on. `"logged"` for a number
   * built only from what the athlete logged (the weekly total, a rolling average): no badge is
   * shown, because the week's confidence describes the body-region estimates, not this number
   * (docs/research/app-data-audit.md A6). The source is still shown.
   */
  confidence: number | null | undefined | "logged";
  /**
   * What the number rests on, in facts ("Stated: duration, effort rating.", "From expert-set
   * weights · 3 of 4 activities matched"), shown in place of the confidence badge since
   * 2026-12-02 (`lib/load/basis.ts`).
   */
  basis?: string;
  /** Where the inputs came from (`LoadEstimate.source`). */
  source?: Source;
  /** One short state line under the number (Detailed), such as why there is no number. Never the method: that is on the Science page. */
  hint?: string;
  /** Shown at the right of the label on phones and beside the large number from `lg` (the change pill of the weekly total). */
  aside?: ReactNode;
  /** Shown under the number's own chips and hint ("Last week: ..." with its own chips on the weekly total). */
  detail?: ReactNode;
  /** Shows the "How was this calculated?" button (AC2.4). */
  onExplain?: () => void;
  size?: "md" | "lg";
  /** Kept for callers; a stat has had no chrome of its own since the open layout (2026-12-01). */
  bare?: boolean;
  className?: string;
  /** Used by the body map to count the whole-body stat as a labelled region. */
  "data-region-id"?: string;
};

/**
 * The confidence value as a word, for "How was this calculated?" only (a labelled technical
 * detail since 2026-12-02); "Confidence not available" when the engine had none.
 */
export function ConfidenceOrUnknown({ value }: { value: number | null | undefined }) {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return (
      <span className="ui-badge inline-flex items-center rounded-full border border-dashed border-border px-2 py-0.5 text-xs text-muted">
        {CONFIDENCE_NOT_AVAILABLE}
      </span>
    );
  }
  return <ConfidenceBadge value={value} />;
}

/**
 * The stat number (design/zamor-handoff `.num` / `.num2`): its label in mono ("Weekly total ·
 * est." for a number in AU), the value with its unit set small, a confidence word and the source, and
 * the info control (AC7b.13) that opens how it was worked out, its confidence and its source,
 * and says it is an estimate in AU. Optionally opens "How was this calculated?".
 */
export function LoadStat({
  label,
  qualifier,
  method = METHODS.sessionsList,
  anchor,
  value,
  format = formatAu,
  confidence,
  basis,
  source,
  hint,
  aside,
  detail,
  onExplain,
  size = "md",
  className,
  "data-region-id": regionId,
}: LoadStatProps) {
  const labelId = useId();
  const text = loadLabel(label);
  const { number, unit } = splitUnit(format(value));
  return (
    <div className={cn("flex min-w-0 flex-col gap-1.5", className)} data-testid="load-stat" data-region-id={regionId} data-load-info-scope="">
      {/* Label, number, info control and the optional aside on one small grid (`.app-stat-head` in app.css). */}
      <div className="app-stat-head">
        <p className={cn("app-stat-label font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase", aside ? "app-stat-label-short" : null)}>
          <span id={labelId}>{text}</span>
          {qualifier ? <span data-testid="load-stat-qualifier">{` \u00b7 ${qualifier}`}</span> : null}
          {unit === "AU" ? <span>{EST_SUFFIX}</span> : null}
        </p>
        <p className={cn("app-stat-value tabular-nums", size === "lg" ? "app-num" : "app-num2")} data-testid="load-stat-value" data-load-number="">
          {number}
          {unit ? <small> {unit}</small> : null}
        </p>
        <LoadInfo name={label} method={method} anchor={anchor} confidence={confidence} basis={basis} source={source ?? null} />
        {aside ? <div className="app-stat-aside">{aside}</div> : null}
      </div>
      {/* In Simple these are one tap away, in the info control beside the number. */}
      <div className="app-detail-only flex flex-wrap items-center gap-x-1.5 gap-y-1">
        {basis ? (
          <span className="text-[13px] leading-[18px] text-muted" data-testid="load-stat-basis">
            {basis}
          </span>
        ) : null}
        {source ? <SourceBadge source={source} /> : null}
        {onExplain ? (
          <button type="button" onClick={onExplain} aria-describedby={labelId} className="app-pill app-pill-mint ml-2">
            {EXPLAIN_BUTTON_LABEL}
          </button>
        ) : null}
      </div>
      {hint ? <p className="app-detail-only text-[13px] leading-[18px] text-muted">{hint}</p> : null}
      {detail}
    </div>
  );
}

type CompactLoadValueProps = {
  value: number | null | undefined;
  confidence: number | null | undefined;
  /**
   * The value's own info control, when it is not inside a link or button (an interactive
   * element cannot hold another); otherwise the parent renders a `LoadInfo` beside it.
   */
  info?: Omit<LoadInfoProps, "confidence">;
  /** No longer shown (2026-12-02): kept so callers need not change. */
  showConfidence?: boolean;
  /**
   * What to print instead of "N AU": a regional value is shown as its share of the athlete's
   * reference ("about 60%"), never as an AU figure (`lib/load/reference.ts`).
   */
  display?: string;
  /** Aligns the two lines to the right (list rows) or the left (stat cards). */
  align?: "start" | "end";
  className?: string;
};

/**
 * The compact form for list rows and stat cards (docs/DESIGN.md section 5): "1,240 AU" with
 * confidence dots. Same guarantees as `LoadStat`, less room: its info control sits beside it
 * (`info`, or a `LoadInfo` the parent places outside the row's link or button). The number and
 * its unit never wrap apart.
 */
export function CompactLoadValue({ value, confidence, align = "end", info, display, className }: CompactLoadValueProps) {
  const stacked = align === "start";
  const body = (
    <span
      className={cn("flex flex-col gap-0.5", stacked ? "items-start" : "items-end text-right", className)}
      data-testid="compact-load-value"
    >
      <span className="text-sm font-medium tabular-nums">
        <span className="whitespace-nowrap" data-load-number="">
          {display ?? formatAu(value)}
        </span>
      </span>
    </span>
  );
  if (!info) return body;
  return (
    <span className="flex flex-wrap items-center justify-end" data-load-info-scope="">
      {body}
      <LoadInfo {...info} confidence={confidence} />
    </span>
  );
}
