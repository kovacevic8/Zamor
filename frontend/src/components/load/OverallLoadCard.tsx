import { Card } from "@/components/ui";
import { VS_4_WEEK_AVERAGE, describeChangeSentence, describeOverallChange } from "@/lib/load/format";
import type { WeeklySummary } from "@/lib/api/types";
import { CompletenessIndicator } from "./CompletenessIndicator";
import { LoadStat } from "./LoadStat";

type OverallLoadCardProps = {
  week: WeeklySummary;
  onExplain: () => void;
};

export const NO_PREVIOUS_WEEK_MESSAGE = "No previous week to compare with yet";
export const OVERALL_LOAD_HEADING = "Overall load";

/**
 * The "Overall load" card (docs/DESIGN.md section 4): the lime pill with the change vs last
 * week, the change vs the athlete's average of the last 4 weeks as a neutral line (section 1.3, when the
 * baseline exists), the weekly total as a `LoadStat` (Estimated, AU, confidence, source, "How
 * was this calculated?") and the completeness indicator.
 */
export function OverallLoadCard({ week, onExplain }: OverallLoadCardProps) {
  const change = describeOverallChange(week.change_vs_previous_week_pct);
  const fourWeek = describeChangeSentence(week.change_vs_4_week_average_pct, VS_4_WEEK_AVERAGE);
  return (
    <Card as="section" aria-labelledby="overall-load-heading" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="overall-load-heading" className="text-xs font-semibold tracking-wide text-muted uppercase">
          {OVERALL_LOAD_HEADING}
        </h2>
        {change ? (
          <p
            className="inline-flex min-h-8 items-center rounded-full bg-accent px-3 py-1 text-sm font-bold text-accent-foreground"
            data-testid="overall-change"
          >
            {change}
          </p>
        ) : (
          <p className="inline-flex min-h-8 items-center rounded-full bg-surface-muted px-3 py-1 text-xs font-medium text-muted">
            {NO_PREVIOUS_WEEK_MESSAGE}
          </p>
        )}
      </div>
      {fourWeek ? (
        <p className="text-sm font-medium" data-testid="overall-four-week">
          {fourWeek}
        </p>
      ) : null}
      <LoadStat
        label="Weekly total"
        value={week.total_session_rpe_load}
        confidence={week.confidence}
        source={week.source ?? undefined}
        size="lg"
        bare
        hint="All session loads this week, added up."
        onExplain={onExplain}
      />
      <CompletenessIndicator daysLogged={week.days_logged} completeness={week.completeness} />
    </Card>
  );
}
