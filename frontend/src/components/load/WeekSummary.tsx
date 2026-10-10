import { SPORT_LABELS, labelFor } from "@/lib/labels";
import type { WeekStatKey } from "@/lib/load/explain";
import { describeChangeSentence, formatAu, formatPct, formatRatio } from "@/lib/load/format";
import type { WeeklySummary } from "@/lib/api/types";
import { CompletenessIndicator } from "./CompletenessIndicator";
import { LoadStat } from "./LoadStat";

type WeekSummaryProps = {
  week: WeeklySummary;
  onExplain: (stat: WeekStatKey) => void;
  /** Off when the screen already shows the total and completeness (the Overall load card). */
  showTotal?: boolean;
};

export const NO_COMPARISON_MESSAGE = "Not enough history to compare with earlier weeks yet.";

/**
 * Weekly total, completeness, comparisons, monotony/strain, rolling averages and sport mix.
 * Every number carries the week's confidence and its source (`week.source`, the least certain
 * source among the week's sessions; docs/LOAD_MODEL.md section 6.3).
 */
export function WeekSummary({ week, onExplain, showTotal = true }: WeekSummaryProps) {
  const comparisons = [
    describeChangeSentence(week.change_vs_previous_week_pct, "previous week"),
    describeChangeSentence(week.change_vs_4_week_average_pct, "average of the last 4 weeks"),
  ].filter((line): line is string => line !== null);
  const source = week.source ?? undefined;

  return (
    <div className="flex flex-col gap-4">
      {showTotal ? (
        <>
          <LoadStat
            label="Weekly total"
            value={week.total_session_rpe_load}
            confidence={week.confidence}
            source={source}
            size="lg"
            hint="All session loads this week, added up."
            onExplain={() => onExplain("total")}
          />
          <CompletenessIndicator daysLogged={week.days_logged} completeness={week.completeness} />
        </>
      ) : null}

      <section aria-labelledby="week-compare-heading" className="flex flex-col gap-1">
        <h2 id="week-compare-heading" className="text-lg font-bold">
          Compared with your history
        </h2>
        {comparisons.length > 0 ? (
          <ul className="list-disc pl-5 text-sm">
            {comparisons.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">{NO_COMPARISON_MESSAGE}</p>
        )}
      </section>

      <section aria-labelledby="week-pattern-heading" className="flex flex-col gap-2">
        <h2 id="week-pattern-heading" className="text-lg font-bold">
          How the week was spread
        </h2>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <LoadStat
            label="Monotony"
            value={week.monotony}
            format={formatRatio}
            confidence={week.confidence}
            source={source}
            hint="How even the week was: a ratio of the average day to the day-to-day spread. Blank when every day was the same."
            onExplain={() => onExplain("monotony")}
          />
          <LoadStat
            label="Strain"
            value={week.strain}
            confidence={week.confidence}
            source={source}
            hint="Weekly total x monotony."
            onExplain={() => onExplain("strain")}
          />
        </div>
      </section>

      <section aria-labelledby="week-averages-heading" className="flex flex-col gap-2">
        <h2 id="week-averages-heading" className="text-lg font-bold">
          Rolling averages
        </h2>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <LoadStat
            label="Rolling daily average (7 days)"
            value={week.ewma_7}
            confidence={week.confidence}
            source={source}
            hint="Per day, over about the last 7 days. Recent days count more."
            onExplain={() => onExplain("ewma_7")}
          />
          <LoadStat
            label="Rolling daily average (28 days)"
            value={week.ewma_28}
            confidence={week.confidence}
            source={source}
            hint="Per day, over about the last 28 days. Recent days count more."
            onExplain={() => onExplain("ewma_28")}
          />
        </div>
      </section>

      <section aria-labelledby="week-sport-heading" className="flex flex-col gap-2">
        <h2 id="week-sport-heading" className="text-lg font-bold">
          By sport
        </h2>
        {week.sport_mix.length === 0 ? (
          <p className="text-sm text-muted">Nothing logged this week.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {week.sport_mix.map((item) => (
              <li key={item.sport} className="flex flex-col gap-1 text-sm">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="font-medium">{labelFor(SPORT_LABELS, item.sport)}</span>
                  <span className="tabular-nums">
                    {formatAu(item.session_rpe_load)} · {formatPct(item.pct)}
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-surface-muted" aria-hidden="true">
                  <div
                    className="h-full rounded-full bg-primary"
                    style={{ width: `${String(Math.min(100, Math.max(0, item.pct)))}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
