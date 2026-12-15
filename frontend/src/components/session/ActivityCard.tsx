import type { ReactNode } from "react";
import { Card, SourceBadge } from "@/components/ui";
import type { Source } from "@/lib/api/types";

type ActivityCardProps = {
  /** 0-based position in the session; shown as "Activity 1". */
  index: number;
  /** Prefix of the heading's element id, when two lists of activities can be on one page. */
  idPrefix?: string;
  /** Visible title (the activity's name); defaults to "Activity N". */
  title?: string;
  /** The quantities on the right of the title ("120 min · RPE 8 · 80 serves"). */
  summary?: string;
  /** The parser's own rating: kept with the data, no longer shown (2026-12-02, docs/DESIGN.md 16.10). */
  confidence: number;
  source: Source;
  assumptions: readonly string[];
  /** When given, each assumption is a button ("Tap to change") that opens the related field. */
  onAssumptionTap?: (assumption: string, index: number) => void;
  /** Movement and body-part chips from the knowledge base (`KbChips`), under the badges. */
  chips?: ReactNode;
  children: ReactNode;
  /** Buttons rendered bottom-right (Edit, Remove activity, ...). */
  actions?: ReactNode;
};

export const ASSUMPTIONS_HEADING = "Assumed, not stated";
export const TAP_TO_CHANGE = "Tap to change.";

/** "2 assumed" beside the source, in place of a confidence word. */
export function describeAssumed(count: number): string {
  return `${String(count)} assumed`;
}

/**
 * The chrome around one activity: "Activity N" eyebrow (the card's accessible name), the title
 * with its quantities, the source and how many details were assumed, the parser's assumptions in
 * a lime banner.
 */
export function ActivityCard({
  index,
  idPrefix,
  title,
  summary,
  source,
  assumptions,
  onAssumptionTap,
  chips,
  children,
  actions,
}: ActivityCardProps) {
  const headingId = `${idPrefix ? `${idPrefix}-` : ""}activity-${String(index)}-heading`;
  const label = `Activity ${String(index + 1)}`;
  return (
    <Card as="li" aria-labelledby={headingId}>
      <div className="flex flex-col gap-1.5">
        <p id={headingId} className="text-[11px] font-semibold tracking-wide text-muted uppercase">
          {label}
        </p>
        <div className="flex items-start justify-between gap-3">
          <h3 className="min-w-0 text-base font-bold break-words">{title ?? label}</h3>
          {summary ? (
            <p className="shrink-0 text-right text-sm font-medium text-muted tabular-nums" data-testid="activity-summary">
              {summary}
            </p>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <SourceBadge source={source} />
          {assumptions.length > 0 ? (
            <span className="text-xs text-muted" data-testid="activity-assumed">
              {describeAssumed(assumptions.length)}
            </span>
          ) : null}
        </div>
        {chips ? <div className="mt-1">{chips}</div> : null}
      </div>
      {assumptions.length > 0 ? (
        <div className="mt-3 rounded-chip bg-accent-soft px-3 py-2" data-testid="assumptions-banner">
          <p className="text-xs font-semibold tracking-wide text-muted uppercase">{ASSUMPTIONS_HEADING}</p>
          <ul className="mt-1 flex flex-col gap-1 text-sm">
            {assumptions.map((assumption, i) => (
              <li key={assumption}>
                {onAssumptionTap ? (
                  <button
                    type="button"
                    onClick={() => onAssumptionTap(assumption, i)}
                    className="inline-flex min-h-11 w-full items-start gap-2 rounded-chip text-left hover:bg-accent/40"
                  >
                    <span aria-hidden="true" className="mt-0.5 text-muted">
                      &bull;
                    </span>
                    <span>
                      {assumption} <span className="font-semibold text-primary">{TAP_TO_CHANGE}</span>
                    </span>
                  </button>
                ) : (
                  <span className="flex items-start gap-2">
                    <span aria-hidden="true" className="mt-0.5 text-muted">
                      &bull;
                    </span>
                    <span>{assumption}</span>
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <div className="mt-4">{children}</div>
      {actions ? <div className="mt-3 flex flex-wrap justify-end gap-2">{actions}</div> : null}
    </Card>
  );
}
