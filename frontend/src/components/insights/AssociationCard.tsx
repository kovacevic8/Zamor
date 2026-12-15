import { SourceBadge } from "@/components/ui";
import type { Association } from "@/lib/api/types";
import { ANALYSIS_TITLES, ASSOCIATION_LABEL, comparesLine, notEnoughDataLine } from "@/lib/insights/copy";

const PILL = "inline-flex items-center rounded-full border border-border bg-surface px-2 py-0.5 text-xs font-semibold";

/**
 * One response analysis (docs/LOAD_MODEL.md section 11.3, AC6.5). Shown: the engine's sentence,
 * the caveat and source. No confidence badge: the count of pairs says how much the sentence
 * rests on (docs/research/medical-biomechanics-review.md 2.5), and every shown sentence of the
 * engine already carries it ("Across 12 weeks in your log, ...", "... (12 weeks)."), so it is not
 * repeated on a line of its own (2026-12-04). The API's `confidence` field is kept, not shown. Not enough data: "Not enough to tell yet
 * (n of min_n)", both from the API; the minimums are the engine's, never hard-coded here.
 * Constant series: the engine's sentence. Neutral colours only, never red or green.
 *
 * A pattern is described only when the API's sentence says so (engine 2026-12-04: only when rho
 * clears the chance threshold for n; otherwise its "no clear pattern" sentence). The card never
 * reads `rho` or `strength` and has no strength word of its own. Every status also prints which
 * two series the analysis reads, from the API's `x_description` / `y_description`.
 */
export function AssociationCard({ item }: { item: Association }) {
  const headingId = `association-${item.analysis_id}`;
  const compares = comparesLine(item.x_description, item.y_description);
  return (
    <li aria-labelledby={headingId} className="flex flex-col gap-2 rounded-card bg-surface p-4 shadow-card" data-testid="association" data-status={item.status}>
      <div className="flex flex-col gap-1">
        <h2 id={headingId} className="text-base font-bold">
          {ANALYSIS_TITLES[item.analysis_id]}
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          <span className={PILL}>{item.label || ASSOCIATION_LABEL}</span>
          {item.status === "shown" ? <SourceBadge source={item.source} /> : null}
        </div>
      </div>
      {item.status === "shown" ? (
        <>
          <p className="text-sm" data-testid="association-sentence">
            {item.sentence}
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
      {compares ? (
        <p className="text-xs text-muted" data-testid="association-measure">
          {compares}
        </p>
      ) : null}
    </li>
  );
}
