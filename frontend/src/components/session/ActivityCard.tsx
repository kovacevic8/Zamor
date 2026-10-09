import type { ReactNode } from "react";
import { Card, ConfidenceBadge, SourceBadge } from "@/components/ui";
import type { Source } from "@/lib/api/types";

type ActivityCardProps = {
  /** 0-based position in the session; shown as "Activity 1". */
  index: number;
  /** Visible title; defaults to "Activity N". */
  title?: string;
  confidence: number;
  source: Source;
  assumptions: readonly string[];
  children: ReactNode;
  /** Buttons rendered bottom-right (Edit, Remove activity, ...). */
  actions?: ReactNode;
};

/** The chrome around one activity: title, confidence + source badges, parser assumptions. */
export function ActivityCard({
  index,
  title,
  confidence,
  source,
  assumptions,
  children,
  actions,
}: ActivityCardProps) {
  const headingId = `activity-${String(index)}-heading`;
  return (
    <Card as="li" aria-labelledby={headingId}>
      <div className="flex flex-col gap-1.5">
        <h3 id={headingId} className="text-base font-semibold">
          {title ?? `Activity ${String(index + 1)}`}
        </h3>
        <div className="flex flex-wrap gap-1.5">
          <ConfidenceBadge value={confidence} />
          <SourceBadge source={source} />
        </div>
      </div>
      {assumptions.length > 0 ? (
        <div className="mt-3 rounded-lg border border-dashed border-border px-3 py-2">
          <p className="text-xs font-semibold tracking-wide text-muted uppercase">
            Assumptions the parser made
          </p>
          <ul className="mt-1 list-disc pl-4 text-sm">
            {assumptions.map((assumption) => (
              <li key={assumption}>{assumption}</li>
            ))}
          </ul>
        </div>
      ) : null}
      <div className="mt-4">{children}</div>
      {actions ? <div className="mt-3 flex flex-wrap justify-end gap-2">{actions}</div> : null}
    </Card>
  );
}
