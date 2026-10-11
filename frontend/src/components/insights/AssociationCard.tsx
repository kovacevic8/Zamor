import { ConfidenceBadge, SourceBadge } from "@/components/ui";
import type { Association } from "@/lib/api/types";
import { ANALYSIS_TITLES, ASSOCIATION_LABEL, basedOnLine, notEnoughDataLine } from "@/lib/insights/copy";

const PILL = "inline-flex items-center rounded-full border border-border bg-surface px-2 py-0.5 text-xs font-semibold";

/**
 * One response analysis (docs/LOAD_MODEL.md section 11.3, AC6.5). Shown: the engine's sentence,
 * the caveat, n, source and confidence. Not enough data: "Not enough data yet (n of min_n)".
 * Constant series: the engine's sentence. Neutral colours only, never red or green.
 */
export function AssociationCard({ item }: { item: Association }) {
  const headingId = `association-${item.analysis_id}`;
  return (
    <li aria-labelledby={headingId} className="flex flex-col gap-2 rounded-card bg-surface p-4 shadow-card" data-testid="association" data-status={item.status}>
      <div className="flex flex-col gap-1">
        <h2 id={headingId} className="text-base font-bold">
          {ANALYSIS_TITLES[item.analysis_id]}
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          <span className={PILL}>{item.label || ASSOCIATION_LABEL}</span>
          {item.status === "shown" ? <SourceBadge source={item.source} /> : null}
          {item.status === "shown" && item.confidence !== null ? <ConfidenceBadge value={item.confidence} /> : null}
        </div>
      </div>
      {item.status === "shown" ? (
        <>
          <p className="text-sm" data-testid="association-sentence">
            {item.sentence}
          </p>
          <p className="text-sm font-medium tabular-nums" data-testid="association-n">
            {basedOnLine(item.n, item.period)}
          </p>
          <p className="rounded-card bg-surface-muted px-3 py-2 text-sm" data-testid="association-caveat">
            {item.caveat}
          </p>
        </>
      ) : item.status === "not_enough_data" ? (
        <p className="text-sm font-medium tabular-nums" data-testid="association-not-enough">
          {notEnoughDataLine(item.n, item.min_n, item.period)}
        </p>
      ) : (
        <p className="text-sm" data-testid="association-sentence">
          {item.sentence}
        </p>
      )}
    </li>
  );
}
