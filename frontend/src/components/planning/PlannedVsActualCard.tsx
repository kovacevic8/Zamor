"use client";

import { useState } from "react";
import { ConfidenceOrUnknown, LoadStat } from "@/components/load/LoadStat";
import { Button, Card, ErrorMessage, Spinner } from "@/components/ui";
import type { PlannedVsActual } from "@/lib/api/types";
import { ESTIMATED_LABEL, formatAu } from "@/lib/load/format";
import { regionName } from "@/lib/load/regions";
import {
  PVA_HEADING,
  PVA_INTRO,
  PVA_LOGGED_LABEL,
  PVA_LOGGED_WORD,
  PVA_NO_REGIONS,
  PVA_NO_SESSION_LOAD,
  PVA_NOT_AVAILABLE,
  PVA_PLANNED_LABEL,
  PVA_PLANNED_WORD,
  PVA_REGIONS_HEADING,
  PVA_SHOW_FEWER,
  PVA_SHOW_MORE,
  PVA_STALE_NOTE,
  describePlanChange,
  describeRegionChange,
} from "@/lib/planning/copy";
import { usePlanComparison, useSessionPlan } from "@/lib/planning/hooks";

/** How many regions are listed before "Show all regions". */
export const PVA_REGIONS_PREVIEW = 3;

/**
 * The comparison itself (docs/LOAD_MODEL.md section 10.2): planned and logged session load, each
 * "Estimated" in AU with its own confidence and source, the change in words, then the top
 * regions with both numbers and both confidences. Describes, never judges.
 */
export function PlannedVsActualView({ comparison, idPrefix }: { comparison: PlannedVsActual; idPrefix: string }) {
  const [showAll, setShowAll] = useState(false);
  const change = describePlanChange(comparison.session_rpe_load_change_pct);
  const regions = showAll ? comparison.regions : comparison.regions.slice(0, PVA_REGIONS_PREVIEW);
  const headingId = `${idPrefix}-regions-heading`;
  return (
    <div className="flex flex-col gap-3" data-testid="planned-vs-actual">
      <p className="text-sm text-muted">{PVA_INTRO}</p>
      {comparison.actual_stale ? (
        <p className="rounded-card bg-surface-muted px-3 py-2 text-sm" data-testid="pva-stale">
          {PVA_STALE_NOTE}
        </p>
      ) : null}
      <div className="grid grid-cols-1 gap-2 min-[360px]:grid-cols-2">
        <LoadStat
          bare
          className="rounded-card border border-border p-3"
          label={PVA_PLANNED_LABEL}
          value={comparison.planned_session_rpe_load}
          confidence={comparison.planned_session_rpe_confidence}
          source={comparison.planned_source}
        />
        <LoadStat
          bare
          className="rounded-card border border-border p-3"
          label={PVA_LOGGED_LABEL}
          value={comparison.actual_session_rpe_load}
          confidence={comparison.actual_session_rpe_confidence}
          source={comparison.actual_source}
        />
      </div>
      <p className="text-sm font-semibold" data-testid="pva-change">
        {change ?? PVA_NO_SESSION_LOAD}
      </p>

      <section aria-labelledby={headingId} className="flex flex-col gap-2">
        <h3 id={headingId} className="text-sm font-semibold">
          {PVA_REGIONS_HEADING}
        </h3>
        {comparison.regions.length === 0 ? <p className="text-sm text-muted">{PVA_NO_REGIONS}</p> : null}
        {regions.length > 0 ? (
          <ol className="flex flex-col gap-1.5" aria-label={PVA_REGIONS_HEADING}>
            {regions.map((region) => (
              <li key={region.region_id} className="flex flex-col gap-1 rounded-lg border border-border px-3 py-2 text-sm" data-region-id={region.region_id}>
                <span className="font-medium">{region.name || regionName(region.region_id)}</span>
                <span className="grid grid-cols-2 gap-2">
                  <span className="flex flex-col gap-0.5">
                    <span className="text-xs text-muted">{PVA_PLANNED_WORD}</span>
                    <span className="font-semibold tabular-nums">
                      <span className="text-xs font-medium text-muted">{ESTIMATED_LABEL} </span>
                      {formatAu(region.planned)}
                    </span>
                    {region.planned > 0 ? <ConfidenceOrUnknown value={region.planned_confidence} /> : null}
                  </span>
                  <span className="flex flex-col gap-0.5">
                    <span className="text-xs text-muted">{PVA_LOGGED_WORD}</span>
                    <span className="font-semibold tabular-nums">
                      <span className="text-xs font-medium text-muted">{ESTIMATED_LABEL} </span>
                      {formatAu(region.actual)}
                    </span>
                    {region.actual > 0 ? <ConfidenceOrUnknown value={region.actual_confidence} /> : null}
                  </span>
                </span>
                <span className="text-muted">{describeRegionChange(region)}</span>
              </li>
            ))}
          </ol>
        ) : null}
        {comparison.regions.length > PVA_REGIONS_PREVIEW ? (
          <Button variant="ghost" className="self-start px-2 text-sm" aria-expanded={showAll} onClick={() => setShowAll((value) => !value)}>
            {showAll ? PVA_SHOW_FEWER : PVA_SHOW_MORE}
          </Button>
        ) : null}
      </section>
      <p className="text-xs text-muted">
        {comparison.label} · {comparison.unit} · Knowledge base version {comparison.kb_version} · Engine version {comparison.engine_version}
      </p>
    </div>
  );
}

/** Fetches and shows the comparison for one accepted plan (athlete or proposing coach). */
export function PlannedVsActualPanel({ planId, idPrefix }: { planId: string; idPrefix: string }) {
  const comparison = usePlanComparison(planId);
  if (comparison.loading) return <Spinner label="Fetching planned vs logged" />;
  if (comparison.error) {
    return (
      <div className="flex flex-col gap-2">
        <ErrorMessage>{comparison.error}</ErrorMessage>
        <div>
          <Button variant="secondary" onClick={comparison.reload}>
            Try again
          </Button>
        </div>
      </div>
    );
  }
  if (!comparison.data) return null;
  if (comparison.data.notShared) return <p className="text-sm">{PVA_NOT_AVAILABLE}</p>;
  return <PlannedVsActualView comparison={comparison.data.data} idPrefix={idPrefix} />;
}

/** The session-detail card for a session logged from a plan. */
export function PlannedVsActualCard({ planId, title }: { planId: string; title: string }) {
  return (
    <Card as="section" aria-labelledby="pva-heading" className="flex flex-col gap-2" data-testid="pva-card">
      <h2 id="pva-heading" className="text-lg font-semibold">
        {PVA_HEADING}
      </h2>
      <p className="text-sm font-medium">{title}</p>
      <PlannedVsActualPanel planId={planId} idPrefix="pva" />
    </Card>
  );
}

/**
 * On a session's detail: when the session was logged by accepting a plan, the planned vs logged
 * card; otherwise nothing (a failed lookup stays quiet: the session itself is what matters here).
 */
export function SessionPlanComparison({ sessionId, sessionDate }: { sessionId: string; sessionDate: string }) {
  const plan = useSessionPlan(sessionId, sessionDate);
  if (!plan.data) return null;
  return <PlannedVsActualCard planId={plan.data.id} title={plan.data.title} />;
}
