import Link from "next/link";
import { METHODS } from "@/lib/load/method";
import { Button, Card, SourceBadge } from "@/components/ui";
import type { RegionSummary, Source, WeeklySessionRef } from "@/lib/api/types";
import { SPORT_LABELS, labelFor } from "@/lib/labels";
import { formatSessionCount } from "@/lib/load/format";
import { formatCoarsePct, formatShare } from "@/lib/load/reference";
import { EXPERT_WEIGHTS_BASIS } from "@/lib/load/basis";
import type { RegionValue } from "@/lib/load/regionValues";
import { regionName } from "@/lib/load/regions";
import { dayShort, formatWeekRange } from "@/lib/load/week";
import { LevelPill } from "./LevelPill";
import { LoadStat } from "./LoadStat";
import { ScienceLink } from "./ScienceLink";

type RegionDetailProps = {
  region: RegionSummary;
  /** The region's rank row: its level and share relative to the athlete's reference. */
  row: RegionValue;
  /** `WeeklySummary.source`, the least certain source among the week's sessions. */
  source: Source | null;
  weekStart: string;
  /**
   * `WeeklySummary.sessions`: "What built it" lists, under each contributor, the sessions whose
   * `canonical_ids` hold its activity (launch final L4), each linking to the session. Omit it, or
   * pass refs with empty `canonical_ids` (the shared view), and no list is shown.
   */
  sessions?: WeeklySessionRef[];
  onBack: () => void;
  onExplain: () => void;
  /** What the week's region estimates rest on (`describeRegionBasis`). */
  basis?: string;
  /**
   * False under the muscle view (docs/DESIGN.md 16.20): the API's contributor percentages are
   * shares of the region's all-types total, not of its muscular estimate, so the activities are
   * listed in the API's order with no percentage and no bar.
   */
  contributorShares?: boolean;
};

export const BACK_TO_REGIONS_LABEL = "Back to all regions";
export const WHAT_BUILT_IT_HEADING = "What built it";
export const NO_CONTRIBUTORS_MESSAGE = "No matched activities contributed.";

function capitalise(text: string): string {
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}`;
}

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

/**
 * The region detail (docs/DESIGN.md section 5, `/body?region=<id>`): level pill, the region's
 * share of the athlete's reference as a `LoadStat` (no AU figure, docs/DESIGN.md 16.9), the
 * "What built it" stacked bar with its legend, then the link to the Science page. No explanatory
 * sentences (owner, 2026-12-03) and no AI tip of any kind. Not shown since the
 * medical-biomechanics review (4.2, 2026-12-04; docs/DESIGN.md 16.18): the change vs last week
 * and vs the 4-week average, the "Last 28 days" chart, the "Type of load" block, the
 * surface-adjustment note and the single dominant-side percentage.
 */
export function RegionDetail({ region, row, source, weekStart, sessions, onBack, onExplain, basis = EXPERT_WEIGHTS_BASIS, contributorShares = true }: RegionDetailProps) {
  const name = regionName(region.region_id, region.name);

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
        <LevelPill level={row.level} className="mt-2" />
      </div>

      <LoadStat
        label="Region this week"
        method={METHODS.region}
        value={region.total}
        // The share of the athlete's reference, to the nearest 5%; never an AU figure.
        format={() => capitalise(formatShare(row.share))}
        confidence={region.confidence}
        basis={basis}
        source={source ?? undefined}
        size="lg"
        detail={
          <p className="font-mono text-[11px] leading-[16px] tracking-[.06em] text-muted uppercase" data-testid="region-sessions">
            {formatSessionCount(region.sessions)} this week
          </p>
        }
        onExplain={onExplain}
      />
      <Card as="section" aria-labelledby="region-contributors-heading" className="flex flex-col gap-3">
        <h2 id="region-contributors-heading" className="text-lg font-bold">
          {WHAT_BUILT_IT_HEADING}
        </h2>
        {region.top_contributors.length === 0 ? (
          <p className="text-sm text-muted">{NO_CONTRIBUTORS_MESSAGE}</p>
        ) : (
          <>
            {contributorShares ? (
            <div className="flex h-3 w-full overflow-hidden rounded-full bg-surface-muted" aria-hidden="true" data-testid="contributor-bar">
              {region.top_contributors.map((contributor, index) => (
                <span
                  key={contributor.canonical_id}
                  className="block h-full bg-primary"
                  style={{ width: `${String(Math.min(100, Math.max(0, contributor.pct)))}%`, opacity: segmentOpacity(index) }}
                />
              ))}
            </div>
            ) : null}
            <ol className="flex flex-col gap-2" aria-label="Contributing activities">
              {region.top_contributors.map((contributor, index) => (
                <li key={contributor.canonical_id} className="flex items-start gap-2 text-sm">
                  {contributorShares ? (
                  <span
                    aria-hidden="true"
                    className="mt-1 inline-block h-3 w-3 shrink-0 rounded-sm bg-primary"
                    style={{ opacity: segmentOpacity(index) }}
                  />
                  ) : null}
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span className="flex items-baseline justify-between gap-2">
                      {/* An AI contributor shows the backend's generic name; its `ai:` id is never resolved or shown. */}
                      <span className="flex min-w-0 flex-wrap items-center gap-1.5">
                        <span className="min-w-0 truncate font-medium">{contributor.name}</span>
                        {contributor.provenance === "ai" ? <SourceBadge source="ai_estimated" /> : null}
                      </span>
                      {contributorShares ? <span className="shrink-0 tabular-nums">{formatCoarsePct(contributor.pct)}</span> : null}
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
      <ScienceLink anchor="body-regions" />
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
