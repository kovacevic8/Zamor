import type { ParsedSession } from "@/lib/api/types";
import { planActivityLines, planSessionLine } from "@/lib/planning/summary";

/**
 * A plan's structure in plain words: the session line and one row per activity (knowledge-base
 * names, quantities, intensity). Read-only; the same on every screen that shows a proposal.
 */
export function PlanSummary({ plan, label }: { plan: ParsedSession; label: string }) {
  const lines = planActivityLines(plan.activities);
  return (
    <div className="flex flex-col gap-1.5" data-testid="plan-summary">
      <p className="text-sm font-medium">{planSessionLine(plan)}</p>
      {lines.length > 0 ? (
        <ul className="flex flex-col gap-1" aria-label={label}>
          {lines.map((line, index) => (
            <li key={`${String(index)}-${line.name}`} className="flex flex-wrap gap-x-2 rounded-lg border border-border px-3 py-1.5 text-sm">
              <span className="font-medium">{line.name}</span>
              {line.detail ? <span className="text-muted">{line.detail}</span> : null}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
