import { SourceBadge } from "@/components/ui";
import { cn } from "@/lib/cn";
import { fourWeekNotLoggedNote, previousWeekDaysNotLogged, previousWeekNotLoggedNote, weekTotalBasisLabel } from "@/lib/load/coverage";
import { METHODS } from "@/lib/load/method";
import { LoadInfo } from "./LoadInfo";
import { NO_EARLIER_WEEKS_MESSAGE, describeChangeVs4WeeksSentence, describeOverallChange, formatAu, formatSessionCount, usualWeekLine } from "@/lib/load/format";
import { isCurrentWeek } from "@/lib/load/week";
import type { WeeklySummary } from "@/lib/api/types";
import { CompletenessIndicator } from "./CompletenessIndicator";
import { LoadStat } from "./LoadStat";
import { NotCountedNote } from "./NotCountedNote";

export const NO_PREVIOUS_WEEK_MESSAGE = "No previous week yet";
/** A brand-new account (`first_session_date` is null: no session at all): one short line; the composer is on the same screen. */
export const FIRST_USE_NOTE = "Nothing logged yet. Your first session shows up here.";
export const OVERALL_LOAD_HEADING = "Overall load";
/** Last week was logged but its sessions added up to 0 AU (no duration or RPE), so no percentage. */
export const PREVIOUS_WEEK_ZERO_MESSAGE = "Last week had no load";
export const WEEKLY_TOTAL_LABEL = "Weekly total";
/** After the label while the shown week is the current, unfinished one: "Weekly total · so far · est." (docs/research/app-data-audit.md B2). */
export const SO_FAR_QUALIFIER = "so far";

/**
 * "Last week · 630 AU · 1 session", with "· 3 days not logged" when last week had any
 * (`WeeklySummary.previous_week`, launch final L4; docs/DESIGN.md 16.11).
 */
export function lastWeekLine(total: number, sessions: number, daysNotLogged = 0): string {
  const parts = ["Last week", formatAu(total), formatSessionCount(sessions)];
  if (daysNotLogged > 0) parts.push(`${daysNotLogged === 1 ? "1 day" : `${String(daysNotLogged)} days`} not logged`);
  return parts.join(" \u00b7 ");
}

/** The label of the small tile that carries the 4-week comparison on Today (handoff app-detailed). */
export const FOUR_WEEK_TILE_LABEL = "vs 4-week average";

/**
 * The 4-week line of a completed week: the change with the number of weeks it is built from, or
 * "No earlier weeks to compare with yet." when the API says none qualifies. Null while the week
 * is in progress, and when an older API sends neither a change nor a count.
 */
export function fourWeekLine(week: WeeklySummary, inProgress: boolean): string | null {
  if (inProgress) return null;
  const sentence = describeChangeVs4WeeksSentence(week.change_vs_4_week_average_pct, week.four_week_baseline_weeks);
  if (sentence) return sentence;
  return week.four_week_baseline_weeks === 0 ? NO_EARLIER_WEEKS_MESSAGE : null;
}

type OverallLoadCardProps = {
  week: WeeklySummary;
  onExplain: () => void;
  /**
   * Where the change vs the 4-week average goes: `"inline"` (default) as a line in this card,
   * `"none"` when the screen shows it in its own tile (`FourWeekTile`, Today).
   */
  fourWeek?: "inline" | "none";
  /**
   * Whether the shown week is the current, unfinished one. Defaults to the device's calendar
   * (`isCurrentWeek(week.start)`); tests pin it.
   */
  inProgress?: boolean;
};

/** The small mono label under the number: counts, never a sentence. */
const LABEL = "font-mono text-[11px] leading-[16px] tracking-[.06em] text-muted uppercase";

/**
 * The weekly total (design/zamor-handoff-v3 app-today / app-detailed / web-today; docs/DESIGN.md
 * section 4), straight on the canvas: the big stat number (AU, its info control) and under it
 * short labels only (owner, 2026-12-03: no small print): what it is built from ("3 of 4 sessions
 * · 3 days still to come"), a link to each session that could not be counted, and for the
 * current week last week's total and the 4-week average as plain context. For a completed week:
 * the change vs last week beside the number and, in Detailed, the change vs the 4-week baseline.
 * In Detailed also the source ("Reported by you") and "How was this calculated?". The method is
 * on the Science page, one tap away in the info control. The "Overall load" heading names the
 * region for assistive technology.
 */
export function OverallLoadCard({ week, onExplain, fourWeek: fourWeekPlace = "inline", inProgress: inProgressProp }: OverallLoadCardProps) {
  const inProgress = inProgressProp ?? isCurrentWeek(week.start);
  const change = inProgress ? null : describeOverallChange(week.change_vs_previous_week_pct);
  const fourWeek = fourWeekLine(week, inProgress);
  // From the same response (`previous_week`), so "vs last week" needs no second request.
  const previous = week.previous_week?.logged ? week.previous_week : null;
  const previousNotLogged = previousWeekNotLoggedNote(week.coverage);
  const fourWeekNotLogged = week.change_vs_4_week_average_pct == null ? null : fourWeekNotLoggedNote(week.coverage);
  // No session at all, ever (the API says so with a null first date; an older API sends nothing).
  const firstUse = inProgress && week.first_session_date === null && week.sessions.length === 0;
  // The athlete's usual week as plain context while the week is in progress (never a percentage then).
  const usual = inProgress ? usualWeekLine(week.total_session_rpe_load, week.change_vs_4_week_average_pct, week.four_week_baseline_weeks) : null;
  return (
    <section aria-labelledby="overall-load-heading" className="flex flex-col gap-2.5 lg:gap-3">
      <h2 id="overall-load-heading" className="sr-only">
        {OVERALL_LOAD_HEADING}
      </h2>
      <LoadStat
        label={WEEKLY_TOTAL_LABEL}
        qualifier={inProgress ? SO_FAR_QUALIFIER : undefined}
        method={METHODS.weeklyTotal}
        value={week.total_session_rpe_load}
        confidence="logged"
        source={week.source ?? undefined}
        size="lg"
        bare
        onExplain={onExplain}
        detail={
          <>
          {/* Both views: what the number is built from, so it never stands alone. */}
          {firstUse ? (
            <p className="text-[13px] leading-[18px] lg:text-base lg:leading-[22px]" data-testid="overall-basis">
              {FIRST_USE_NOTE}
            </p>
          ) : (
            <p className={LABEL} data-testid="overall-basis">
              {weekTotalBasisLabel(week, inProgress)}
            </p>
          )}
          {/* Straight after "2 of 3 sessions": which session is not counted. */}
          <NotCountedNote week={week} />
          {previous ? (
            // Plain context for a week in progress (both views); a Detailed line otherwise.
            <div className={cn("flex flex-wrap items-center gap-x-1.5", inProgress ? null : "app-detail-only")} data-testid="overall-last-week" data-load-info-scope="">
              <span className={cn(LABEL, "mr-1.5")}>
                {lastWeekLine(previous.total_session_rpe_load, previous.sessions, inProgress ? previousWeekDaysNotLogged(week.coverage) : 0)}
              </span>
              <span className="app-detail-only contents">
                {previous.source ? <SourceBadge source={previous.source} /> : null}
                <LoadInfo name="Last week" method={METHODS.weeklyTotal} confidence="logged" source={previous.source ?? null} />
              </span>
            </div>
          ) : null}
          {usual ? (
            <p className={LABEL} data-testid="overall-usual">
              {usual}
            </p>
          ) : null}
          </>
        }
        aside={
          change ? (
            <p className="app-pill app-pill-peach" data-testid="overall-change">
              {change}
            </p>
          ) : null
        }
      />
      {inProgress || change ? null : (
        <p className={cn(LABEL, "app-detail-only")} data-testid="overall-no-comparison">
          {previous ? PREVIOUS_WEEK_ZERO_MESSAGE : NO_PREVIOUS_WEEK_MESSAGE}
        </p>
      )}
      {/* Beside a comparison with last week: how many of its days were not logged (a week in progress says it in the "Last week" label). */}
      {!inProgress && previous && previousNotLogged ? (
        <p className={cn(LABEL, change ? null : "app-detail-only")} data-testid="previous-week-not-logged">
          {previousNotLogged}
        </p>
      ) : null}
      {fourWeek && fourWeekPlace === "inline" ? (
        <div className="app-detail-only flex flex-col gap-1">
          <p className="text-[13px] leading-[18px] font-medium" data-testid="overall-four-week">
            {fourWeek}
          </p>
          {fourWeekNotLogged ? <p className={LABEL}>{fourWeekNotLogged}</p> : null}
        </div>
      ) : null}
      <div className="app-detail-only">
        {/* With `coverage` the label under the number already names every day's state: the bar is then for assistive technology only. */}
        <CompletenessIndicator daysLogged={week.days_logged} completeness={week.completeness} coverage={week.coverage ?? null} quiet={Boolean(week.coverage)} />
      </div>
    </section>
  );
}

/**
 * The change vs the athlete's own 4-week baseline as a small tile (handoff app-detailed,
 * "vs 4-week average"): the same sentence the card shows inline elsewhere ("About 20% below your
 * average of the last 4 weeks.", or the number of logged weeks when fewer than four). Renders
 * nothing while the week is in progress or when there is nothing to say.
 */
export function FourWeekTile({ week, className, inProgress: inProgressProp }: { week: WeeklySummary; className?: string; inProgress?: boolean }) {
  const fourWeek = fourWeekLine(week, inProgressProp ?? isCurrentWeek(week.start));
  const notLogged = week.change_vs_4_week_average_pct == null ? null : fourWeekNotLoggedNote(week.coverage);
  if (!fourWeek) return null;
  return (
    <section aria-label={FOUR_WEEK_TILE_LABEL} className={cn("flex min-w-0 flex-col gap-1.5", className)}>
      <p className="font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase">{FOUR_WEEK_TILE_LABEL}</p>
      <p className="text-[13px] leading-[18px] lg:text-base lg:leading-[22px]" data-testid="overall-four-week">
        {fourWeek}
      </p>
      {notLogged ? <p className="font-mono text-[11px] leading-[16px] tracking-[.06em] text-muted uppercase">{notLogged}</p> : null}
    </section>
  );
}
