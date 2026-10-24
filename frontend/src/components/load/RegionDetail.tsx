import Link from "next/link";
import { useAthleteCapabilities, useAthleteHandedness } from "@/components/layout/AthleteProvider";
import { SideSplitCard } from "@/components/tennis/SideSplitCard";
import { SurfaceAdjustedNote } from "@/components/tennis/SurfaceAdjustedNote";
import { Button, Card } from "@/components/ui";
import { cn } from "@/lib/cn";
import type { RegionSummary, Source, WeeklySessionRef } from "@/lib/api/types";
import { SPORT_LABELS, labelFor } from "@/lib/labels";
import { formatAu, formatPct, formatSessionCount } from "@/lib/load/format";
import type { RegionHistory } from "@/lib/load/hooks";

import type { RegionValue } from "@/lib/load/regionValues";
import { LOAD_TYPE_DESCRIPTIONS, loadTypeLabel, regionName } from "@/lib/load/regions";
import { dayShort, formatWeekRange } from "@/lib/load/week";
import { LevelPill } from "./LevelPill";
import { LoadStat } from "./LoadStat";
import { RegionHistoryCard } from "./RegionHistoryCard";
import { describeRowDelta, describeRowFourWeek } from "./RegionList";

type RegionDetailProps = {
  region: RegionSummary;
  /** The region's rank row: level and delta relative to the rest of the week. */
  row: RegionValue;
  /** `WeeklySummary.source`, the least certain source among the week's sessions. */
  source: Source | null;
  weekStart: string;
  /** The four weeks behind the "Last 28 days" card (`useRegionHistory`); omit to leave it out. */
  history?: RegionHistory;
  /**
   * `WeeklySummary.sessions`: "What built it" lists, under each contributor, the sessions whose
   * `canonical_ids` hold its activity (launch final L4), each linking to the session. Omit it, or
   * pass refs with empty `canonical_ids` (the shared view), and no list is shown.
   */
  sessions?: WeeklySessionRef[];
  onBack: () => void;
  onExplain: () => void;
};

export const BACK_TO_REGIONS_LABEL = "Back to all regions";
export const TYPE_OF_LOAD_HEADING = "Type of load";
export const WHAT_BUILT_IT_HEADING = "What built it";
export const NO_CONTRIBUTORS_MESSAGE = "No matched activities contributed.";
export const NO_BREAKDOWN_MESSAGE = "No breakdown available.";

/**
 * Segment opacities of the primary colour for the stacked bar, largest share first. A share is
 * not a level, so the load palette is not used here; the legend carries the numbers.
 */
export const SEGMENT_OPACITY = [1, 0.75, 0.5, 0.3, 0.2] as const;

/** The week's sessions that contributed `canonicalId` (date order, as the API sends them). */
export function sessionsForContributor(sessions: readonly WeeklySessionRef[] | undefined, canonicalId: string): WeeklySessionRef[] {
  if (!sessions) return [];
  return sessions.filter((session) => session.canonical_ids?.includes(canonicalId) ?? false);
}

function segmentOpacity(index: number): number {
  return SEGMENT_OPACITY[Math.min(index, SEGMENT_OPACITY.length - 1)] ?? 0.2;
}

function Bar({ pct }: { pct: number }) {
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-surface-muted" aria-hidden="true">
      <div className={cn("h-full rounded-full bg-primary")} style={{ width: `${String(Math.min(100, Math.max(0, pct)))}%` }} />
    </div>
  );
}

/**
 * The region detail (docs/DESIGN.md section 5, `/body?region=<id>`): level pill, big number as
 * a `LoadStat`, delta vs last week, (Phase 4, shoulder/elbow/forearm) the dominant-side split,
 * "Type of load" bars and "What built it" stacked bar with its legend, then "How was this
 * calculated?". No AI tip of any kind.
 */
export function RegionDetail({ region, row, source, weekStart, history, sessions, onBack, onExplain }: RegionDetailProps) {
  const handedness = useAthleteHandedness();
  // Phase 7: the "set your dominant hand" prompt needs the `asymmetry` capability; a split the
  // API did send is still shown as data.
  const { asymmetry } = useAthleteCapabilities();
  const name = regionName(region.region_id, region.name);
  const total = region.total > 0 ? region.total : 1;
  const byType = Object.entries(region.by_load_type).sort(([, a], [, b]) => b - a);
  const rowDelta = describeRowDelta(row);
  // A line of its own, so it starts with a capital ("About the same as last week").
  const delta = rowDelta ? `${rowDelta.charAt(0).toUpperCase()}${rowDelta.slice(1)}` : null;
  const rowFourWeek = describeRowFourWeek(row);
  const fourWeek = rowFourWeek ? `${rowFourWeek.charAt(0).toUpperCase()}${rowFourWeek.slice(1)}` : null;

  return (
    <section aria-labelledby="region-detail-heading" className="flex flex-col gap-4">
      <div>
        <Button variant="ghost" className="-ml-2 px-2" onClick={onBack}>
          <span aria-hidden="true">&larr;</span> {BACK_TO_REGIONS_LABEL}
        </Button>
        <p className="mt-1 text-sm text-muted">Detailed · {formatWeekRange(weekStart)}</p>
        <h1 id="region-detail-heading" className="mt-1 text-[28px] leading-tight font-black italic tracking-tight">
          {name}
        </h1>
        <LevelPill level={row.level} withLegend className="mt-2" />
      </div>

      <LoadStat
        label="Region total"
        value={region.total}
        confidence={region.confidence}
        source={source ?? undefined}
        size="lg"
        hint={`From ${formatSessionCount(region.sessions)} this week.`}
        onExplain={onExplain}
      />
      {delta || fourWeek ? (
        <div className="flex flex-col gap-0.5 text-sm font-medium">
          {delta ? <p data-testid="region-delta">{delta}</p> : null}
          {fourWeek ? <p data-testid="region-four-week">{fourWeek}</p> : null}
        </div>
      ) : null}
      <SurfaceAdjustedNote adjusted={region.surface_adjusted} />

      <SideSplitCard regionId={region.region_id} split={region.side_split} handedness={asymmetry ? handedness : undefined} />

      {history ? (
        <RegionHistoryCard regionId={region.region_id} history={history} weekStart={weekStart} confidence={region.confidence} />
      ) : null}

      <Card as="section" aria-labelledby="region-types-heading" className="flex flex-col gap-3">
        <h2 id="region-types-heading" className="text-lg font-bold">
          {TYPE_OF_LOAD_HEADING}
        </h2>
        {byType.length === 0 ? (
          <p className="text-sm text-muted">{NO_BREAKDOWN_MESSAGE}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {byType.map(([type, value]) => (
              <li key={type} className="flex flex-col gap-1 text-sm">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="font-medium" title={LOAD_TYPE_DESCRIPTIONS[type]}>
                    {loadTypeLabel(type)}
                  </span>
                  <span className="tabular-nums">
                    {formatAu(value)} · {formatPct((value / total) * 100)}
                  </span>
                </div>
                <Bar pct={(value / total) * 100} />
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card as="section" aria-labelledby="region-contributors-heading" className="flex flex-col gap-3">
        <h2 id="region-contributors-heading" className="text-lg font-bold">
          {WHAT_BUILT_IT_HEADING}
        </h2>
        {region.top_contributors.length === 0 ? (
          <p className="text-sm text-muted">{NO_CONTRIBUTORS_MESSAGE}</p>
        ) : (
          <>
            <div className="flex h-3 w-full overflow-hidden rounded-full bg-surface-muted" aria-hidden="true">
              {region.top_contributors.map((contributor, index) => (
                <span
                  key={contributor.canonical_id}
                  className="block h-full bg-primary"
                  style={{ width: `${String(Math.min(100, Math.max(0, contributor.pct)))}%`, opacity: segmentOpacity(index) }}
                />
              ))}
            </div>
            <ol className="flex flex-col gap-2" aria-label="Contributing activities">
              {region.top_contributors.map((contributor, index) => (
                <li key={contributor.canonical_id} className="flex items-start gap-2 text-sm">
                  <span
                    aria-hidden="true"
                    className="mt-1 inline-block h-3 w-3 shrink-0 rounded-sm bg-primary"
                    style={{ opacity: segmentOpacity(index) }}
                  />
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span className="flex items-baseline justify-between gap-2">
                      <span className="min-w-0 truncate font-medium">{contributor.name}</span>
                      <span className="shrink-0 tabular-nums">
                        {formatAu(contributor.value)} · {formatPct(contributor.pct)}
                      </span>
                    </span>
                    <span className="text-xs text-muted">{formatSessionCount(contributor.sessions)}</span>
                    <ContributorSessions sessions={sessionsForContributor(sessions, contributor.canonical_id)} activityName={contributor.name} />
                  </span>
                </li>
              ))}
            </ol>
          </>
        )}
      </Card>
    </section>
  );
}

/** Links to the sessions behind one contributor ("Mon · Tennis"); nothing when none are known. */
function ContributorSessions({ sessions, activityName }: { sessions: WeeklySessionRef[]; activityName: string }) {
  if (sessions.length === 0) return null;
  return (
    <ul className="mt-1 flex flex-wrap gap-1.5" aria-label={`Sessions with ${activityName}`} data-testid="contributor-sessions">
      {sessions.map((session) => (
        <li key={session.session_id}>
          <Link
            href={`/sessions/${encodeURIComponent(session.session_id)}`}
            className="inline-flex min-h-11 items-center gap-1 rounded-chip border border-border bg-surface px-3 text-xs font-semibold"
          >
            {dayShort(session.session_date)} · {labelFor(SPORT_LABELS, session.sport)}
            <span aria-hidden="true">›</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
