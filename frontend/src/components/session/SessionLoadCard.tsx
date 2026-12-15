"use client";

import { LoadInfo } from "@/components/load/LoadInfo";
import { METHODS } from "@/lib/load/method";
import { MUSCLE_ESTIMATE_CAPTION, MUSCLE_ESTIMATE_EYEBROW, NO_SESSION_MUSCLE_VIEW_MESSAGE, sessionMuscles } from "@/lib/load/muscleView";
import Link from "next/link";
import { useState } from "react";
import { ExplainPanel } from "@/components/load/ExplainPanel";
import { LoadStat } from "@/components/load/LoadStat";
import { EXPERT_WEIGHTS_BASIS, describeRegionBasis } from "@/lib/load/basis";
import { RECOMPUTE_LABEL, RecomputeNote, StaleNotice } from "@/components/load/StaleNotice";
import { Button, Card, ErrorMessage, ScienceLink, Spinner } from "@/components/ui";
import type { SessionLoadExplanation } from "@/lib/api/types";
import { countAiAdjusted, explainSession } from "@/lib/load/explain";
import { canRequestAiEstimate } from "@/lib/load/format";
import { formatShare, hasEarlierWeeks } from "@/lib/load/reference";
import { useRecompute, type AsyncState } from "@/lib/load/hooks";
import { mondayOf } from "@/lib/load/week";
import { parseIsoDate } from "@/lib/format";

type SessionLoadCardProps = {
  /** From `useSessionLoad(id)`, owned by the screen so it can reload after a correction. */
  state: AsyncState<SessionLoadExplanation>;
};

export const SESSION_LOAD_HEADING = "Load";
export const NO_SESSION_LOAD_HINT = "Add duration and RPE to see the load.";
/** Beside the session load: what it is made of. */
export const SESSION_LOAD_BASIS = "From the duration and effort rating logged";
export const NO_REGIONS_MESSAGE = "No matched activities yet.";
/** Beside Recompute when an activity of the session has no AI estimate yet and one can be requested. */
export const REQUEST_ESTIMATE_MESSAGE = "An activity here has no AI estimate yet.";

/** What the percentages on a session's muscle groups are shares of, as a short label beside the heading. */
export function sessionRegionsNote(weeks: number | null): string {
  return hasEarlierWeeks(weeks) ? "% of your highest muscle group, last 4 weeks" : "% of this week's highest muscle group";
}

/** How many regions are listed before "Show all". */
export const REGIONS_PREVIEW = 5;

/**
 * The session's stored estimate (AC2.4): session load with what it is made of and its source,
 * the regions
 * it touched (shares, never colour; what they rest on said once for the group), a stale notice with Recompute, and "How was this
 * calculated?" with the engine's factors, formula, assumptions and versions (the versions are
 * shown there only).
 */
export function SessionLoadCard({ state }: SessionLoadCardProps) {
  const { data, loading, error, reload } = state;
  const [explaining, setExplaining] = useState(false);
  const [showAllRegions, setShowAllRegions] = useState(false);
  const { recomputing, error: recomputeError, note: recomputeNote, recompute } = useRecompute(reload);

  // The session's muscle view (engine 0.8.0): per region the muscular estimate only, on the
  // reference of the session's week; without one, this session's own largest group. Never an AU
  // figure, and nothing from the tendon, joint or impact load types.
  const muscles = sessionMuscles(data);
  const regions = muscles.rows;
  const listed = showAllRegions ? regions : regions.slice(0, REGIONS_PREVIEW);
  const regionsNote = sessionRegionsNote(muscles.weeks);
  // "N of M activities matched": the explanation has one row per activity, matched or not.
  // An activity estimated by AI is counted on its own: not matched from the table, not left out.
  const aiEstimated = data ? data.activities.filter((activity) => activity.estimate_state === "ai_estimated").length : 0;
  const regionBasis = data
    ? describeRegionBasis(
        data.activities.filter((activity) => activity.unmapped_reason === null && activity.estimate_state !== "ai_estimated" && activity.estimate_state !== "ai_pending").length,
        data.activities.length,
        aiEstimated,
        countAiAdjusted(data.activities),
      )
    : EXPERT_WEIGHTS_BASIS;
  // Recompute is what requests an AI estimate again, so it is offered when a sentence names it.
  const canRequestEstimate = data
    ? data.estimate.regional.unmapped.some((item) => canRequestAiEstimate(item.ai_state, item.ai_reason_code))
    : false;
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
            onRecompute={recompute}
            recomputing={recomputing}
            error={recomputeError}
          />
          <RecomputeNote note={recomputeNote} />
          {canRequestEstimate && !data.estimate.stale ? (
            <div className="flex flex-col gap-1 text-sm" data-testid="request-ai-estimate">
              <div className="flex flex-wrap items-center justify-between gap-x-4">
                <p>{REQUEST_ESTIMATE_MESSAGE}</p>
                <Button variant="secondary" onClick={recompute} loading={recomputing}>
                  {RECOMPUTE_LABEL}
                </Button>
              </div>
              {recomputeError ? <ErrorMessage>{recomputeError}</ErrorMessage> : null}
            </div>
          ) : null}

          {/* Engine 0.3.2: the session load's own confidence (the parse's, when duration and RPE
              are both logged); `estimate.confidence` qualifies the regional estimate instead. */}
          <LoadStat
            label="Session load"
            method={METHODS.session}
            value={data.estimate.session_rpe_load}
            confidence="logged"
            basis={data.estimate.session_rpe_load === null ? undefined : SESSION_LOAD_BASIS}
            source={data.estimate.source}
            size="lg"
            hint={data.estimate.session_rpe_load === null ? NO_SESSION_LOAD_HINT : undefined}
            onExplain={() => setExplaining(true)}
          />

          <section aria-labelledby="session-regions-heading" className="flex flex-col gap-2" data-load-info-scope="">
            <div className="flex flex-wrap items-center justify-between">
              <h3 id="session-regions-heading" className="text-sm font-semibold">
                {MUSCLE_ESTIMATE_EYEBROW}
              </h3>
              <LoadInfo name={MUSCLE_ESTIMATE_EYEBROW} method={METHODS.sessionRegions} confidence={data.estimate.confidence} basis={regionBasis} source={data.estimate.source} />
            </div>
            {/* The one qualifier the percentages need, as a label; what they rest on is in the info control. */}
            {regions.length > 0 ? (
              <p className="font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase" data-testid="session-regions-note">
                {regionsNote}
              </p>
            ) : null}
            {regions.length === 0 ? (
              <p className="text-sm text-muted">{muscles.available ? NO_REGIONS_MESSAGE : NO_SESSION_MUSCLE_VIEW_MESSAGE}</p>
            ) : (
              <>
                <ol className="flex flex-col gap-1" aria-label="Muscle groups this session">
                  {listed.map((region) => (
                    <li
                      key={region.regionId}
                      className="flex items-center justify-between gap-2 rounded-lg border border-border px-3 py-2 text-sm"
                      data-region-id={region.regionId}
                    >
                      <span className="min-w-0 truncate font-medium">{region.name}</span>
                      <span className="shrink-0 font-semibold tabular-nums" data-load-number="">
                        {formatShare(region.share)}
                      </span>
                    </li>
                  ))}
                </ol>
                <p className="text-xs text-muted" data-testid="muscle-caption">
                  {MUSCLE_ESTIMATE_CAPTION}
                </p>
                {regions.length > REGIONS_PREVIEW ? (
                  <Button
                    variant="ghost"
                    className="self-start px-2 text-sm"
                    aria-expanded={showAllRegions}
                    onClick={() => setShowAllRegions((value) => !value)}
                  >
                    {showAllRegions ? "Show fewer muscle groups" : `Show all ${String(regions.length)} muscle groups`}
                  </Button>
                ) : null}
              </>
            )}
          </section>

          {weekStart ? (
            <Link
              href={`/body?start=${weekStart}`}
              className="inline-flex min-h-11 items-center self-start text-sm font-semibold text-primary underline-offset-2 hover:underline"
            >
              See this week on the body map
            </Link>
          ) : null}
          <ScienceLink anchor="session-load" />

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
