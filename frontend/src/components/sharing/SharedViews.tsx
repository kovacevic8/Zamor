"use client";

import { useEffect, useState, type ReactNode } from "react";
import { CompletenessIndicator } from "@/components/load/CompletenessIndicator";
import { CompactLoadValue, LoadStat } from "@/components/load/LoadStat";
import { GuidanceList, regionNamesOf } from "@/components/soreness/GuidanceList";
import { SorenessList } from "@/components/soreness/SorenessList";
import { Button, Card, ConfidenceBadge, ErrorMessage, SourceBadge, Spinner } from "@/components/ui";
import { WellnessTable } from "@/components/you/WellnessTable";
import type { ActivityOut, MatchOut, SharedSessionOut, WeeklySummary } from "@/lib/api/types";
import { formatCount, formatDate, formatDuration } from "@/lib/format";
import { SPORT_LABELS, SURFACE_LABELS, humanize, labelFor } from "@/lib/labels";
import type { AsyncState } from "@/lib/load/hooks";
import { formatDeltaVsLastWeek } from "@/lib/load/format";
import { WHOLE_BODY_ID, regionName } from "@/lib/load/regions";
import { addDays, formatWeekRange, mondayOf } from "@/lib/load/week";
import { lastDaysRange } from "@/lib/phase3/hooks";
import {
  NEXT_WEEK_LABEL,
  PREVIOUS_WEEK_LABEL,
  SHARED_MATCHES_EMPTY,
  SHARED_NO_REGIONS,
  SHARED_SESSIONS_EMPTY,
  SHARED_GUIDANCE_LEAD_IN,
  SHARED_SORENESS_LABEL,
  UNMATCHED_ACTIVITY,
  selfRatingText,
} from "@/lib/sharing/copy";
import {
  useSharedMatches,
  useSharedSessions,
  useSharedSoreness,
  useSharedWeeklyLoad,
  useSharedWellness,
  type SharedResult,
} from "@/lib/sharing/hooks";
import { summarizeMatch } from "@/lib/tennis/matchForm";

type ViewProps = {
  athleteId: string;
  /** Today (`YYYY-MM-DD`) once hydrated, else null (nothing date-dependent is fetched yet). */
  today: string | null;
  /** The API said 404: the sharing ended (or never covered this). The screen shows its calm state. */
  onNotShared: () => void;
};

/**
 * Renders a shared read: a spinner, an error with retry, or the data. A `notShared` result is
 * handed to the screen once (the same 404 the API gives for every kind of denial).
 */
function SharedRead<T>({ state, onNotShared, children }: { state: AsyncState<SharedResult<T>>; onNotShared: () => void; children: (data: T) => ReactNode }) {
  const notShared = state.data?.notShared === true;
  useEffect(() => {
    if (notShared) onNotShared();
  }, [notShared, onNotShared]);
  if (state.error) {
    return (
      <div className="flex flex-col gap-2">
        <ErrorMessage>{state.error}</ErrorMessage>
        <div>
          <Button variant="secondary" onClick={state.reload}>
            Try again
          </Button>
        </div>
      </div>
    );
  }
  if (state.loading || !state.data) return <Spinner label="Fetching what they share" />;
  if (state.data.notShared) return null;
  return <>{children(state.data.data)}</>;
}

// --- Training ----------------------------------------------------------------------------------

/** The knowledge-base name only; the athlete's own words (`name_raw`) are not shown in a shared view. */
function activityLine(activity: ActivityOut): string {
  const parts = [activity.canonical_id ? humanize(activity.canonical_id) : UNMATCHED_ACTIVITY];
  if (activity.duration_min !== null && activity.duration_min !== undefined) parts.push(formatDuration(activity.duration_min));
  if (activity.sets !== null && activity.sets !== undefined) parts.push(`${String(activity.sets)} x ${String(activity.reps ?? "?")}`);
  if (activity.load_kg !== null && activity.load_kg !== undefined) parts.push(`${String(activity.load_kg)} kg`);
  if (activity.count !== null && activity.count !== undefined) parts.push(formatCount(activity.count, activity.count_unit));
  if (activity.rpe !== null && activity.rpe !== undefined) parts.push(`RPE ${String(activity.rpe)}`);
  return parts.join(" · ");
}

function sessionMeta(session: SharedSessionOut): string {
  const parts = [formatDuration(session.duration_min)];
  if (session.session_rpe !== null) parts.push(`Session RPE ${String(session.session_rpe)}`);
  if (session.surface) parts.push(labelFor(SURFACE_LABELS, session.surface));
  return parts.join(" · ");
}

export function SharedSessionsView({ athleteId, onNotShared }: ViewProps) {
  const state = useSharedSessions(athleteId);
  return (
    <SharedRead state={state} onNotShared={onNotShared}>
      {(data) =>
        data.items.length === 0 ? (
          <p className="text-sm text-muted">{SHARED_SESSIONS_EMPTY}</p>
        ) : (
          <ul className="flex flex-col gap-2" aria-label="Sessions, newest first">
            {data.items.map((session) => (
              <Card as="li" key={session.id} className="flex flex-col gap-2" data-testid="shared-session">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="font-semibold">{formatDate(session.session_date)}</span>
                  <span className="text-sm text-muted">{labelFor(SPORT_LABELS, session.sport)}</span>
                </div>
                <p className="text-sm text-muted">{sessionMeta(session)}</p>
                <ul className="flex flex-col gap-1 text-sm" aria-label={`Activities on ${formatDate(session.session_date)}`}>
                  {session.activities.map((activity) => (
                    <li key={activity.id}>{activityLine(activity)}</li>
                  ))}
                </ul>
                <div className="flex flex-wrap items-center gap-1.5">
                  <ConfidenceBadge value={session.overall_confidence} />
                  <SourceBadge source={session.source} />
                </div>
              </Card>
            ))}
          </ul>
        )
      }
    </SharedRead>
  );
}

// --- Load ------------------------------------------------------------------------------------

function SharedWeek({ week }: { week: WeeklySummary }) {
  const delta = formatDeltaVsLastWeek(week.change_vs_previous_week_pct);
  const regions = week.regions
    .filter((region) => region.region_id !== WHOLE_BODY_ID && region.total > 0)
    .sort((a, b) => b.total - a.total || a.region_id.localeCompare(b.region_id));
  return (
    <div className="flex flex-col gap-4">
      <LoadStat
        label="Weekly total"
        value={week.total_session_rpe_load}
        confidence={week.confidence}
        source={week.source ?? undefined}
        size="lg"
        hint="All session loads this week, added up."
      />
      {delta ? <p className="text-sm">{delta}</p> : null}
      <CompletenessIndicator daysLogged={week.days_logged} completeness={week.completeness} />
      <section aria-labelledby="shared-regions-heading" className="flex flex-col gap-2">
        <h3 id="shared-regions-heading" className="text-base font-bold">
          Body regions
        </h3>
        {regions.length === 0 ? (
          <p className="text-sm text-muted">{SHARED_NO_REGIONS}</p>
        ) : (
          <ol className="flex flex-col gap-1" aria-label="Regions by estimated exposure">
            {regions.map((region) => {
              const regionDelta = formatDeltaVsLastWeek(region.change_vs_previous_week_pct);
              return (
                <li key={region.region_id} className="flex min-h-14 items-center justify-between gap-3 rounded-card bg-surface px-3 py-2 shadow-card" data-testid="shared-region">
                  <span className="flex min-w-0 flex-col">
                    <span className="truncate text-sm font-semibold">{regionName(region.region_id, region.name)}</span>
                    {regionDelta ? <span className="text-xs text-muted">{regionDelta}</span> : null}
                  </span>
                  <CompactLoadValue value={region.total} confidence={region.confidence} className="shrink-0" />
                </li>
              );
            })}
          </ol>
        )}
      </section>
    </div>
  );
}

export function SharedLoadView({ athleteId, today, onNotShared }: ViewProps) {
  const current = today ? mondayOf(new Date(`${today}T12:00:00`)) : null;
  const [start, setStart] = useState<string | null>(null);
  const shown = start ?? current;
  const state = useSharedWeeklyLoad(athleteId, shown);
  return (
    <div className="flex flex-col gap-3">
      {shown ? (
        <div className="flex items-center justify-between gap-2">
          <Button variant="ghost" className="px-2" onClick={() => setStart(addDays(shown, -7))} aria-label={PREVIOUS_WEEK_LABEL}>
            <span aria-hidden="true">‹</span>
          </Button>
          <p className="text-sm font-semibold" aria-live="polite">
            {formatWeekRange(shown)}
          </p>
          <Button
            variant="ghost"
            className="px-2"
            disabled={current === null || shown >= current}
            onClick={() => setStart(addDays(shown, 7))}
            aria-label={NEXT_WEEK_LABEL}
          >
            <span aria-hidden="true">›</span>
          </Button>
        </div>
      ) : null}
      <SharedRead state={state} onNotShared={onNotShared}>
        {(week) => <SharedWeek week={week} />}
      </SharedRead>
    </div>
  );
}

// --- Wellness and soreness -------------------------------------------------------------------

export function SharedWellnessView({ athleteId, today, onNotShared }: ViewProps) {
  const state = useSharedWellness(athleteId, today ? lastDaysRange(today) : null);
  return (
    <SharedRead state={state} onNotShared={onNotShared}>
      {(data) => <WellnessTable items={data.items} baselines={data.baselines} caption="Check-ins, last 14 days" />}
    </SharedRead>
  );
}

export function SharedSorenessView({ athleteId, today, onNotShared }: ViewProps) {
  const state = useSharedSoreness(athleteId, today ? lastDaysRange(today) : null);
  return (
    <SharedRead state={state} onNotShared={onNotShared}>
      {(data) => (
        <div className="flex flex-col gap-2">
          <GuidanceList guidanceByRegion={data.guidance_by_region} names={regionNamesOf(data.items)} leadIn={SHARED_GUIDANCE_LEAD_IN} />
          <SorenessList items={data.items} label={SHARED_SORENESS_LABEL} />
        </div>
      )}
    </SharedRead>
  );
}

// --- Matches ---------------------------------------------------------------------------------

function MatchRow({ match }: { match: MatchOut }) {
  return (
    <Card as="li" className="flex flex-col gap-0.5 py-3" data-testid="shared-match">
      <span className="text-sm font-semibold">{formatDate(match.session_date)}</span>
      <span className="text-sm">{summarizeMatch(match, null, selfRatingText)}</span>
    </Card>
  );
}

export function SharedMatchesView({ athleteId, onNotShared }: ViewProps) {
  const state = useSharedMatches(athleteId);
  return (
    <SharedRead state={state} onNotShared={onNotShared}>
      {(data) =>
        data.items.length === 0 ? (
          <p className="text-sm text-muted">{SHARED_MATCHES_EMPTY}</p>
        ) : (
          <ul className="flex flex-col gap-2" aria-label="Matches, newest first">
            {data.items.map((match) => (
              <MatchRow key={match.id} match={match} />
            ))}
          </ul>
        )
      }
    </SharedRead>
  );
}
