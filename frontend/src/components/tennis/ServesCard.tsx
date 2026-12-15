import { Card, SourceBadge } from "@/components/ui";
import type { WeeklyServes, WeeklyTennisCounts } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { dayShort, weekdayShort } from "@/lib/load/week";
import {
  ESTIMATED_SERVES_LABEL,
  ESTIMATE_LABEL,
  GAMES_BASIS,
  GAMES_PLAYED_LABEL,
  MATCH_PLAY_HEADING,
  MATCH_TIME_BASIS,
  MATCH_TIME_LABEL,
  MATCH_TIME_NOT_STATED,
  SERVES_HEADING,
  SERVES_NOTE,
  SETS_BASIS,
  SETS_LABEL,
  STATED_LABEL,
} from "@/lib/tennis/copy";
import {
  describeLastWeekGames,
  describeLastWeekMatchPlay,
  describeMatchesWithoutGames,
  describeMatchesWithoutMinutes,
  describeMatchesWithoutScore,
  describeServeEstimateAssumption,
  describeServeEstimateSets,
  describeServesVs4Weeks,
  describeServesVsLastWeek,
  formatGames,
  formatMatchMinutes,
  formatServes,
  formatSets,
} from "@/lib/tennis/serves";

/** The empty state and the estimate's qualifier as short labels (owner, 2026-12-03: no small print). */
export const NO_SERVES_SHORT = "No serves counted this week.";
/** The unit under each day's count in the day strip. */
export const SERVE_UNIT = { one: "serve", other: "serves" } as const;
export const ESTIMATE_NOT_ADDED_SHORT = "Not added to the serve count above";

/**
 * The weekly serve count on Trends (docs/LOAD_MODEL.md section 9): the total with the API's
 * "Reported" label, its confidence and source, a day strip with the number printed on every
 * day, and the neutral comparisons "vs last week" and "vs your average of the last 4 weeks".
 * A count, not AU; never compared with a "safe" number. With `tennis` (the athlete's own view,
 * docs/DESIGN.md section 16.12) it also lists the week's sets and match minutes as plain counts,
 * each labelled "Stated", and, where a match has sets but no serve count, a sets-based serve
 * estimate labelled "Estimate" with its assumption; the estimate is never added to the count.
 */
export function ServesCard({
  serves,
  inProgress = false,
  baselineWeeks = null,
  tennis = null,
}: {
  serves: WeeklyServes;
  /** The current, unfinished week: no comparison with full weeks. */
  inProgress?: boolean;
  /** `WeeklySummary.four_week_logged_weeks`. */
  baselineWeeks?: number | null;
  /** `WeeklySummary.tennis`; null in shared views and from an older API. */
  tennis?: WeeklyTennisCounts | null;
}) {
  const max = Math.max(1, ...serves.by_day.map((day) => day.total));
  const vsLastWeek = inProgress ? null : describeServesVsLastWeek(serves.change_vs_previous_week_pct);
  const vs4Weeks = inProgress ? null : describeServesVs4Weeks(serves.change_vs_4_week_average_pct, undefined, baselineWeeks);
  return (
    <Card as="section" aria-labelledby="serves-heading" className="flex flex-col gap-3" data-testid="serves-card">
      <div className="flex flex-col gap-1">
        <h2 id="serves-heading" className="text-lg font-bold">
          {SERVES_HEADING}
        </h2>
        <p className="text-xs font-semibold tracking-wide text-muted uppercase">
          {serves.label} · {SERVES_NOTE}
        </p>
        <p className="text-3xl font-black tabular-nums" data-testid="serves-total">
          {formatServes(serves.total)}
        </p>
        {serves.total > 0 ? (
          <div className="flex flex-wrap items-center gap-1.5">
            {serves.source ? <SourceBadge source={serves.source} /> : null}
          </div>
        ) : null}
      </div>
      {serves.total === 0 ? <p className="text-sm text-muted">{NO_SERVES_SHORT}</p> : null}
      {vsLastWeek || vs4Weeks ? (
        <div className="flex flex-col gap-0.5 text-sm font-medium">
          {vsLastWeek ? <p data-testid="serves-vs-last-week">{vsLastWeek}</p> : null}
          {vs4Weeks ? <p data-testid="serves-vs-4-weeks">{vs4Weeks}</p> : null}
        </div>
      ) : null}
      <ol className="grid grid-cols-7 gap-1" aria-label="Serves by day">
        {serves.by_day.map((day) => {
          const height = day.total > 0 ? Math.max(6, Math.round((day.total / max) * 100)) : 0;
          return (
            <li key={day.date} className="flex min-w-0 flex-col items-center gap-1" data-testid="serve-day">
              <span className="sr-only">{`${dayShort(day.date)}: ${formatServes(day.total)}`}</span>
              <span className="text-xs text-muted" aria-hidden="true">
                {weekdayShort(day.date)}
              </span>
              <span className="flex h-12 w-full items-end justify-center" aria-hidden="true">
                <span className={cn("w-4 rounded-t", day.total > 0 ? "bg-primary" : "h-1 bg-surface-muted")} style={day.total > 0 ? { height: `${String(height)}%` } : undefined} />
              </span>
              {/* The count carries its unit, so it is never read as AU (medical-biomechanics review 2.1). */}
              <span className="flex flex-col items-center text-xs font-semibold tabular-nums" aria-hidden="true" data-testid="serve-day-value">
                <span>{day.total}</span>{" "}
                <span className="text-[10px] font-normal text-muted">{day.total === 1 ? SERVE_UNIT.one : SERVE_UNIT.other}</span>
              </span>
            </li>
          );
        })}
      </ol>
      {tennis ? <MatchPlay tennis={tennis} inProgress={inProgress} /> : null}
    </Card>
  );
}

/** One count with what it rests on: "Sets played", "5 sets", "Stated · from the scores of your matches". */
function CountRow({ label, value, basis, notes, testId }: { label: string; value: string; basis: string; notes: (string | null)[]; testId: string }) {
  return (
    <div className="flex flex-col gap-0.5" data-testid={testId}>
      <dt className="text-xs font-semibold tracking-wide text-muted uppercase">{label}</dt>
      <dd className="flex flex-col gap-0.5">
        <span className="text-lg font-bold tabular-nums">{value}</span>
        <span className="text-[13px] leading-[18px] text-muted">{basis}</span>
        {notes
          .filter((note): note is string => note !== null)
          .map((note) => (
            <span key={note} className="text-[13px] leading-[18px] text-muted">
              {note}
            </span>
          ))}
      </dd>
    </div>
  );
}

/**
 * Sets, match minutes, games played (when entered) and the sets-based serve estimate. Plain counts: no limit, no target, no
 * level. Renders nothing in a week without any match. Last week's counts appear only for a
 * completed week (a part-week is not compared with a full one).
 */
function MatchPlay({ tennis, inProgress }: { tennis: WeeklyTennisCounts; inProgress: boolean }) {
  const hasMatchPlay = tennis.matches > 0 || tennis.match_minutes > 0 || tennis.match_activities_without_minutes > 0;
  if (!hasMatchPlay) return null;
  const lastWeek = inProgress ? null : describeLastWeekMatchPlay(tennis.previous_week_sets, tennis.previous_week_match_minutes);
  const minutesStated = tennis.match_minutes_source === null || tennis.match_minutes_source === "reported";
  return (
    <section aria-labelledby="match-play-heading" className="flex flex-col gap-2 border-t border-border pt-3" data-testid="match-play">
      <h3 id="match-play-heading" className="text-base font-bold">
        {MATCH_PLAY_HEADING}
      </h3>
      <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <CountRow
          testId="match-sets"
          label={SETS_LABEL}
          value={formatSets(tennis.sets)}
          basis={`${STATED_LABEL} · ${SETS_BASIS}`}
          notes={[describeMatchesWithoutScore(tennis.matches_without_score)]}
        />
        <CountRow
          testId="match-minutes"
          label={MATCH_TIME_LABEL}
          value={formatMatchMinutes(tennis.match_minutes)}
          basis={minutesStated ? `${STATED_LABEL} · ${MATCH_TIME_BASIS}` : `${MATCH_TIME_NOT_STATED} · ${MATCH_TIME_BASIS}`}
          notes={[describeMatchesWithoutMinutes(tennis.match_activities_without_minutes)]}
        />
        {/* Games the athlete entered on the week's matches (2026-12-04): a stated count, shown once any are
            entered. Last week's count sits beside it for a completed week only. */}
        {(tennis.games_played ?? 0) > 0 ? (
          <CountRow
            testId="match-games"
            label={GAMES_PLAYED_LABEL}
            value={formatGames(tennis.games_played)}
            basis={`${STATED_LABEL} · ${GAMES_BASIS}`}
            notes={[inProgress ? null : describeLastWeekGames(tennis.previous_week_games_played), describeMatchesWithoutGames(tennis.matches_without_games)]}
          />
        ) : null}
        {tennis.serves_estimated_from_sets > 0 ? (
          <CountRow
            testId="match-serves-estimate"
            label={ESTIMATED_SERVES_LABEL}
            value={`about ${formatServes(tennis.serves_estimated_from_sets)}`}
            // The per-set assumption is printed once: the API's own fixed note (engine 0.8.0), shown as
            // sent. The client sentence with the same assumption is used only when the API sends no note.
            basis={
              tennis.serves_estimate_note
                ? `${ESTIMATE_LABEL} · ${describeServeEstimateSets(tennis.sets_behind_serve_estimate)}`
                : `${ESTIMATE_LABEL} · ${describeServeEstimateAssumption(tennis.serves_per_set_assumed, tennis.sets_behind_serve_estimate)}`
            }
            notes={[tennis.serves_estimate_note || null, ESTIMATE_NOT_ADDED_SHORT]}
          />
        ) : null}
      </dl>
      {lastWeek ? (
        <p className="text-sm" data-testid="match-play-last-week">
          {lastWeek}
        </p>
      ) : null}
    </section>
  );
}
