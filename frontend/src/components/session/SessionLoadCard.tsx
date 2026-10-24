"use client";

import Link from "next/link";
import { useState } from "react";
import { useAthleteCapabilities, useAthleteHandedness } from "@/components/layout/AthleteProvider";
import { ExplainPanel } from "@/components/load/ExplainPanel";
import { SessionSideSplit } from "@/components/tennis/SessionSideSplit";
import { ConfidenceOrUnknown, LoadStat } from "@/components/load/LoadStat";
import { StaleNotice } from "@/components/load/StaleNotice";
import { Button, Card, ErrorMessage, Spinner } from "@/components/ui";
import type { SessionLoadExplanation } from "@/lib/api/types";
import { explainSession, regionTotals } from "@/lib/load/explain";
import { formatAu } from "@/lib/load/format";
import { useRecompute, type AsyncState } from "@/lib/load/hooks";
import { regionName } from "@/lib/load/regions";
import { mondayOf } from "@/lib/load/week";
import { parseIsoDate } from "@/lib/format";

type SessionLoadCardProps = {
  /** From `useSessionLoad(id)`, owned by the screen so it can reload after a correction. */
  state: AsyncState<SessionLoadExplanation>;
};

export const SESSION_LOAD_HEADING = "Estimated load";
export const NO_SESSION_LOAD_HINT = "Add a duration and a session RPE to estimate the session load.";
export const SESSION_LOAD_HINT = "Duration x session RPE, as you logged them.";
export const NO_REGIONS_MESSAGE =
  "No matched activities, so no region estimates yet. Edit an activity or use the body map's \"Help us understand this drill\".";
/** Recompute refreshes every stale estimate of the athlete, not only this session's. */
export const SESSION_STALE_DETAIL = "This session's estimate (and any other out-of-date ones) will be refreshed.";

/** How many regions are listed before "Show all". */
export const REGIONS_PREVIEW = 5;

/**
 * The session's stored estimate (AC2.4): session load with its own confidence
 * (`session_rpe_confidence`) and source, the regions
 * it touched (numbers, never colour), the dominant-side split of its upper-limb regions, a stale notice with Recompute, and "How was this
 * calculated?" with the engine's factors, formula, assumptions and versions.
 */
export function SessionLoadCard({ state }: SessionLoadCardProps) {
  const { data, loading, error, reload } = state;
  const [explaining, setExplaining] = useState(false);
  const [showAllRegions, setShowAllRegions] = useState(false);
  const { recomputing, error: recomputeError, recompute } = useRecompute(reload);
  const handedness = useAthleteHandedness();
  // Phase 7: without the `asymmetry` capability the "set your dominant hand" prompt never shows
  // (an unknown hand shows nothing); a split the API did send is still shown as data.
  const { asymmetry } = useAthleteCapabilities();

  const regions = data ? regionTotals(data.estimate.regional.exposures) : [];
  const listed = showAllRegions ? regions : regions.slice(0, REGIONS_PREVIEW);
  const weekStart = data ? mondayOfIso(data.estimate.session_date) : null;

  return (
    <Card as="section" aria-labelledby="session-load-heading" className="flex flex-col gap-3">
      <h2 id="session-load-heading" className="text-lg font-semibold">
        {SESSION_LOAD_HEADING}
      </h2>

      {loading ? (
        <div className="flex justify-center py-4">
          <Spinner label="Fetching the estimate" />
        </div>
      ) : null}

      {error ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{error}</ErrorMessage>
          <div>
            <Button variant="secondary" onClick={reload}>
              Try again
            </Button>
          </div>
        </div>
      ) : null}

      {data && !loading && !error ? (
        <>
          <StaleNotice
            count={data.estimate.stale ? 1 : 0}
            detail={SESSION_STALE_DETAIL}
            onRecompute={recompute}
            recomputing={recomputing}
            error={recomputeError}
          />

          {/* Engine 0.3.2: the session load's own confidence (the parse's, when duration and RPE
              are both logged); `estimate.confidence` qualifies the regional estimate instead. */}
          <LoadStat
            label="Session load"
            value={data.estimate.session_rpe_load}
            confidence={data.estimate.session_rpe_confidence ?? null}
            source={data.estimate.source}
            size="lg"
            hint={data.estimate.session_rpe_load === null ? NO_SESSION_LOAD_HINT : SESSION_LOAD_HINT}
            onExplain={() => setExplaining(true)}
          />

          <section aria-labelledby="session-regions-heading" className="flex flex-col gap-2">
            <h3 id="session-regions-heading" className="text-sm font-semibold">
              Estimated exposure by region
            </h3>
            {regions.length === 0 ? (
              <p className="text-sm text-muted">{NO_REGIONS_MESSAGE}</p>
            ) : (
              <>
                <ol className="flex flex-col gap-1" aria-label="Regions this session">
                  {listed.map((region) => (
                    <li
                      key={region.regionId}
                      className="flex items-center justify-between gap-2 rounded-lg border border-border px-3 py-2 text-sm"
                      data-region-id={region.regionId}
                    >
                      <span className="min-w-0 truncate font-medium">{regionName(region.regionId)}</span>
                      <span className="flex shrink-0 flex-col items-end gap-1">
                        <span className="font-semibold tabular-nums">{formatAu(region.value)} estimated</span>
                        <ConfidenceOrUnknown value={region.confidence} />
                      </span>
                    </li>
                  ))}
                </ol>
                {regions.length > REGIONS_PREVIEW ? (
                  <Button
                    variant="ghost"
                    className="self-start px-2 text-sm"
                    aria-expanded={showAllRegions}
                    onClick={() => setShowAllRegions((value) => !value)}
                  >
                    {showAllRegions ? "Show fewer regions" : `Show all ${String(regions.length)} regions`}
                  </Button>
                ) : null}
              </>
            )}
          </section>

          <SessionSideSplit explanation={data} handedness={asymmetry ? handedness : undefined} />

          {weekStart ? (
            <Link
              href={`/body?start=${weekStart}`}
              className="inline-flex min-h-11 items-center self-start text-sm font-semibold text-primary underline-offset-2 hover:underline"
            >
              See this week on the body map
            </Link>
          ) : null}

          <p className="text-xs text-muted">
            Knowledge base version {data.kb_version} · Engine version {data.engine_version}
          </p>

          <ExplainPanel open={explaining} content={explainSession(data)} onClose={() => setExplaining(false)} />
        </>
      ) : null}
    </Card>
  );
}

/** Monday of the week containing an ISO date, for the body-map link; null for an unparsable date. */
function mondayOfIso(iso: string): string | null {
  const date = parseIsoDate(iso);
  return date ? mondayOf(date) : null;
}
