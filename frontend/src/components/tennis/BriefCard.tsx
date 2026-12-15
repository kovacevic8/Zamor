import Link from "next/link";
import { Card, ScienceLink, SourceBadge } from "@/components/ui";
import { LoadInfo } from "@/components/load/LoadInfo";
import { METHODS } from "@/lib/load/method";
import type { BriefWindow, Surface, TournamentBrief } from "@/lib/api/types";
import {
  describeAsOf,
  describeMatchesOnSurface,
  describePreviousTournament,
  describeSessionsWithLoad,
  describeStaleEstimates,
  describeStart,
  describeSurfaceExposure,
  describeWindow,
  formatDateRange,
} from "@/lib/tennis/brief";
import { BRIEF_HEADING, BRIEF_INTRO, BRIEF_NO_SESSIONS } from "@/lib/tennis/copy";

function WindowRow({ label, window, testId }: { label: string; window: BriefWindow; testId: string }) {
  const withLoad = describeSessionsWithLoad(window);
  return (
    <li className="flex flex-col gap-1 border-t border-border pt-2 first:border-t-0 first:pt-0" data-testid={testId}>
      <p className="text-sm font-semibold">{describeWindow(label, window)}</p>
      <p className="text-xs text-muted">{formatDateRange(window.start, window.end)}</p>
      <div className="flex flex-wrap items-center gap-1.5" data-load-info-scope="">
        {window.source ? <SourceBadge source={window.source} /> : null}
        <LoadInfo name={label} method={METHODS.brief} confidence="logged" source={window.source ?? null} />
      </div>
      {withLoad ? <p className="text-xs text-muted">{withLoad}</p> : null}
    </li>
  );
}

/**
 * The deterministic pre-tournament brief (docs/API.md "Tournaments and brief"): sessions,
 * estimated session-RPE load and matches over the last 7 and 28 days before the tournament,
 * minutes per surface, matches on the tournament's surface and the previous tournament. Plain
 * facts with the source on the estimate; no advice and no AI text.
 */
export function BriefCard({ brief, surface }: { brief: TournamentBrief; surface: Surface | null }) {
  const surfaceLines = describeSurfaceExposure(brief.surface_exposure_28d);
  const onSurface = describeMatchesOnSurface(brief.matches_on_this_surface_28d, surface);
  const stale = describeStaleEstimates(brief.stale_estimates);
  const previous = brief.previous_tournament;
  const empty = brief.last_28_days.sessions === 0;
  return (
    <Card as="section" aria-labelledby="brief-heading" className="flex flex-col gap-3" data-testid="tournament-brief">
      <div className="flex flex-col gap-0.5">
        <h2 id="brief-heading" className="text-lg font-bold">
          {BRIEF_HEADING}
        </h2>
        <p className="text-sm font-semibold" data-testid="brief-start">
          {describeStart(brief.days_until_start)}
        </p>
        <p className="text-sm text-muted" data-testid="brief-intro">
          {BRIEF_INTRO} {describeAsOf(brief)}
        </p>
      </div>
      {empty ? <p className="text-sm text-muted">{BRIEF_NO_SESSIONS}</p> : null}
      <ul className="flex flex-col gap-2" aria-label="Recent training">
        <WindowRow label="Last 7 days" window={brief.last_7_days} testId="brief-7" />
        <WindowRow label="Last 28 days" window={brief.last_28_days} testId="brief-28" />
      </ul>
      {surfaceLines.length > 0 || onSurface ? (
        <ul className="flex flex-col gap-1 text-sm" aria-label="Surfaces" data-testid="brief-surfaces">
          {surfaceLines.map((line) => (
            <li key={line}>{line}</li>
          ))}
          {onSurface ? <li>{onSurface}</li> : null}
        </ul>
      ) : null}
      {previous ? (
        <p className="text-sm" data-testid="brief-previous">
          Previous tournament:{" "}
          <Link href={`/tournaments/${encodeURIComponent(previous.id)}`} className="inline-flex min-h-11 items-center font-semibold text-primary underline-offset-2 hover:underline">
            {previous.name}
          </Link>{" "}
          ({formatDateRange(previous.start_date, previous.end_date)}): {describePreviousTournament(previous)}
        </p>
      ) : null}
      {stale ? <p className="text-xs text-muted">{stale}</p> : null}
      <ScienceLink anchor="session-load" />
    </Card>
  );
}
