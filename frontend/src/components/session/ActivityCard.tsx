import type { ReactNode } from "react";
import { Card, ConfidenceBadge, SourceBadge } from "@/components/ui";
import type { Source } from "@/lib/api/types";

type ActivityCardProps = {
  /** 0-based position in the session; shown as "Activity 1". */
  index: number;
  /** Visible title (the activity's name); defaults to "Activity N". */
  title?: string;
  /** The quantities on the right of the title ("120 min · RPE 8 · 80 serves"). */
  summary?: string;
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

export const ASSUMPTIONS_HEADING = "Assumptions the parser made";
export const TAP_TO_CHANGE = "Tap to change.";

/**
 * The chrome around one activity: "Activity N" eyebrow (the card's accessible name), the title
 * with its quantities, confidence + source badges, the parser's assumptions in a lime banner.
 */
export function ActivityCard({
  index,
  title,
  summary,
  confidence,
  source,
  assumptions,
  onAssumptionTap,
  chips,
  children,
  actions,
}: ActivityCardProps) {
  const headingId = `activity-${String(index)}-heading`;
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
        <div className="flex flex-wrap gap-1.5">
          <ConfidenceBadge value={confidence} />
          <SourceBadge source={source} />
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
