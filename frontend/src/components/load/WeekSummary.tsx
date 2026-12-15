import { SPORT_LABELS, labelFor } from "@/lib/labels";
import { fourWeekNotLoggedNote, previousWeekNotLoggedNote, trendNotLoggedNote } from "@/lib/load/coverage";
import { METHODS } from "@/lib/load/method";
import { LoadInfo } from "./LoadInfo";
import type { WeekStatKey } from "@/lib/load/explain";
import { describeChangeSentence, describeChangeVs4WeeksSentence, formatAu, formatPct } from "@/lib/load/format";
import { isCurrentWeek, isIsoDate, toIsoDate } from "@/lib/load/week";
import type { WeeklySummary } from "@/lib/api/types";
import { CompletenessIndicator } from "./CompletenessIndicator";
import { LoadStat } from "./LoadStat";
import { SO_FAR_QUALIFIER, WEEKLY_TOTAL_LABEL } from "./OverallLoadCard";
import { NotCountedNote } from "./NotCountedNote";

type WeekSummaryProps = {
  week: WeeklySummary;
  onExplain: (stat: WeekStatKey) => void;
  /** Off when the screen already shows the total and completeness (the Overall load card). */
  showTotal?: boolean;
  /** Whether the shown week is the current, unfinished one; defaults to the device's calendar. */
  inProgress?: boolean;
  /** "Today" as an ISO date, for the days of data behind the rolling averages; defaults to the device's. */
  today?: string;
};

/** The small mono label: counts and states, never a sentence. */
const LABEL = "font-mono text-[11px] leading-[16px] tracking-[.06em] text-muted uppercase";

export const NO_COMPARISON_MESSAGE = "No earlier weeks to compare yet.";
/**
 * The rolling averages are marked "Still settling" for this many days (6 weeks; a 28-day weighted
 * average still carries its starting value well past day 28: medical-biomechanics review 2.1).
 * The one place the length lives in the client; the engine package (E1) will send it with the
 * week, and this constant is then the fallback.
 */
export const SETTLING_DAYS = 42;
/**
 * Beside the rolling averages until 42 days of data exist (docs/LOAD_MODEL.md sections 2 and 6.6:
 * the series is seeded with the first logged day, and the 28-day average still carries that
 * seed; the Science page says so). "Still settling · 12 of 42 days"
 */
export function settlingNote(days: number, length: number = SETTLING_DAYS): string {
  return `Still settling \u00b7 ${String(days)} of ${String(length)} days`;
}

/**
 * How far the rolling averages have settled, from the engine (0.8.0, docs/LOAD_MODEL.md 6.6):
 * `ewma_days_fed` counts the days fed into them (days with a load and days marked as rest; a
 * day not logged is skipped, not counted as zero) and `ewma_settling_days` is the length (42).
 * Null when the response carries neither (an older API): `daysOfData` is then the fallback.
 */
export function settlingOf(week: Partial<Pick<WeeklySummary, "ewma_days_fed" | "ewma_settling_days">>): { days: number; length: number } | null {
  if (typeof week.ewma_days_fed !== "number" || typeof week.ewma_settling_days !== "number") return null;
  return { days: week.ewma_days_fed, length: week.ewma_settling_days };
}

/**
 * Days of data behind the rolling averages: from the athlete's first session
 * (`first_session_date`) to the week's last day, or to today while the week is in progress.
 * Null when the API sends no first date (an older API, or no session at all).
 */
export function daysOfData(week: Pick<WeeklySummary, "first_session_date" | "end">, today: string): number | null {
  const first = utcDay(week.first_session_date);
  const last = utcDay(week.end < today ? week.end : today);
  if (first === null || last === null) return null;
  return Math.max(0, Math.round((last - first) / 86_400_000) + 1);
}

/** An ISO date as UTC midnight in milliseconds, so two of them differ by whole days. */
function utcDay(iso: string | null | undefined): number | null {
  if (!isIsoDate(iso)) return null;
  const [year, month, day] = iso.split("-").map(Number);
  return Date.UTC(year ?? 0, (month ?? 1) - 1, day ?? 1);
}

/**
 * The Detailed part of Trends under the weekly total: the comparisons with the athlete's own
 * history (completed weeks only, with the number of weeks the 4-week baseline is built from),
 * the rolling averages (with a "Still settling" label until 42 days of data exist) and the sport
 * mix. Monotony and strain are no longer shown (2026-12-02: weak evidence,
 * docs/research/athlete-load-monitoring-evidence.md sections 1 and 4); the API still returns
 * them. These numbers come from what the athlete logged, so they show their source and no
 * confidence badge: the week's confidence describes the body-region estimates.
 */
export function WeekSummary({ week, onExplain, showTotal = true, inProgress: inProgressProp, today: todayProp }: WeekSummaryProps) {
  const inProgress = inProgressProp ?? isCurrentWeek(week.start);
  const comparisons = inProgress
    ? []
    : [
        describeChangeSentence(week.change_vs_previous_week_pct, "previous week"),
        describeChangeVs4WeeksSentence(week.change_vs_4_week_average_pct, week.four_week_baseline_weeks),
      ].filter((line): line is string => line !== null);
  // How many days of each compared window were not logged, beside the comparison it belongs to.
  const comparisonNotes = inProgress
    ? []
    : [
        week.change_vs_previous_week_pct == null ? null : previousWeekNotLoggedNote(week.coverage),
        week.change_vs_4_week_average_pct == null ? null : fourWeekNotLoggedNote(week.coverage),
      ].filter((line): line is string => line !== null);
  const trendNote = trendNotLoggedNote(week.coverage);
  const source = week.source ?? undefined;
  const fed = settlingOf(week);
  const days = fed ? fed.days : daysOfData(week, todayProp ?? toIsoDate(new Date()));
  const settlingLength = fed ? fed.length : SETTLING_DAYS;
  const settling = days !== null && days < settlingLength;

  return (
    <div className="flex flex-col gap-4">
      {showTotal ? (
        <>
          <LoadStat
            label={WEEKLY_TOTAL_LABEL}
            qualifier={inProgress ? SO_FAR_QUALIFIER : undefined}
            method={METHODS.weeklyTotal}
            value={week.total_session_rpe_load}
            confidence="logged"
            source={source}
            size="lg"
            onExplain={() => onExplain("total")}
          />
          <NotCountedNote week={week} />
          <CompletenessIndicator daysLogged={week.days_logged} completeness={week.completeness} coverage={week.coverage ?? null} />
        </>
      ) : null}

      {/* A week in progress is not compared with full weeks: the section waits for the week to end. */}
      {inProgress ? null : (
        <section aria-labelledby="week-compare-heading" className="flex flex-col gap-1">
          <h2 id="week-compare-heading" className="text-lg font-bold">
            Compared with your history
          </h2>
          {comparisons.length > 0 ? (
            <>
              <ul className="list-disc pl-5 text-sm">
                {comparisons.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
              {comparisonNotes.length > 0 ? (
                <p className={LABEL} data-testid="comparison-not-logged">
                  {comparisonNotes.join(" \u00b7 ")}
                </p>
              ) : null}
            </>
          ) : (
            <p className={LABEL}>{NO_COMPARISON_MESSAGE}</p>
          )}
        </section>
      )}

      <section aria-labelledby="week-averages-heading" className="flex flex-col gap-2">
        <h2 id="week-averages-heading" className="text-lg font-bold">
          Rolling averages
        </h2>
        {settling ? (
          <p className={LABEL} data-testid="rolling-settling">
            {settlingNote(days ?? 0, settlingLength)}
          </p>
        ) : null}
        {trendNote ? (
          <p className={LABEL} data-testid="rolling-not-logged">
            {trendNote}
          </p>
        ) : null}
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <LoadStat
            label="Rolling daily average (7 days)"
            method={METHODS.rolling}
            value={week.ewma_7}
            confidence="logged"
            source={source}
            anchor="trends"
            onExplain={() => onExplain("ewma_7")}
          />
          <LoadStat
            label="Rolling daily average (28 days)"
            method={METHODS.rolling}
            value={week.ewma_28}
            confidence="logged"
            source={source}
            anchor="trends"
            onExplain={() => onExplain("ewma_28")}
          />
        </div>
      </section>

      <section aria-labelledby="week-sport-heading" className="relative flex flex-col gap-2" data-load-info-scope="">
        <h2 id="week-sport-heading" className="pr-12 text-lg font-bold">
          By sport
        </h2>
        <LoadInfo name="By sport" method={METHODS.weeklyTotal} confidence="logged" source={week.source ?? null} className="absolute -top-2 right-0" />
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
