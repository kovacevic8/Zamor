"use client";

import { useState } from "react";
import { Button, ErrorMessage, Spinner } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { patchActivity } from "@/lib/api/endpoints";
import { explainRegion } from "@/lib/load/explain";
import { useRecompute, useWeeklyLoad } from "@/lib/load/hooks";
import { WHOLE_BODY_ID, regionName } from "@/lib/load/regions";
import type { KBActivityOut, RegionSummary, UnmappedActivityRef } from "@/lib/api/types";
import { useWeekStart } from "@/lib/load/useWeekStart";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { BodyMap } from "./BodyMap";
import { ExplainPanel } from "./ExplainPanel";
import { RegionBreakdown } from "./RegionBreakdown";
import { RegionList } from "./RegionList";
import { StaleNotice } from "./StaleNotice";
import { UnmappedList } from "./UnmappedList";
import { WeekSelector } from "./WeekSelector";

export const PICK_SAVE_ERROR = "Couldn't save that match. Please try again.";

/** A region the engine produced nothing for this week, so the breakdown can still open. */
export function emptyRegion(regionId: string): RegionSummary {
  return {
    region_id: regionId,
    name: regionName(regionId),
    total: 0,
    confidence: null,
    by_load_type: {},
    top_contributors: [],
    sessions: 0,
  };
}

/** /body: the body map, the selected region's breakdown, all regions, and unmatched activities. */
export function BodyScreen() {
  const start = useWeekStart();
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const { data, loading, error, reload } = useWeeklyLoad(start);
  const [selectedRegion, setSelectedRegion] = useState<string | null>(null);
  const [explaining, setExplaining] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [pickNotice, setPickNotice] = useState<string | null>(null);
  const [pickError, setPickError] = useState<string | null>(null);
  const { recomputing, error: recomputeError, recompute } = useRecompute(reload);

  const regionById = (regionId: string | null): RegionSummary | null => {
    if (!data || !regionId) return null;
    return data.regions.find((region) => region.region_id === regionId) ?? emptyRegion(regionId);
  };
  const selected = regionById(selectedRegion);
  const explained = regionById(explaining);

  /**
   * "Help us understand this drill": saves the choice as a `canonical_id` correction through
   * `PATCH /sessions/{id}/activities/{position}`. The backend recomputes the estimate
   * synchronously, so the week is simply re-fetched afterwards.
   */
  async function handlePick(item: UnmappedActivityRef, choice: KBActivityOut) {
    setSaving(true);
    setPickError(null);
    setPickNotice(null);
    try {
      await patchActivity(item.session_id, item.activity_position, { canonical_id: choice.id });
    } catch (cause) {
      if (redirectIfUnauthorized(cause)) return;
      setPickError(isApiError(cause) ? cause.message : PICK_SAVE_ERROR);
      setSaving(false);
      return;
    }
    setSaving(false);
    setPickNotice(`Matched "${item.name_raw}" to ${choice.name}. The estimates for that session are being refreshed.`);
    reload();
  }

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-2xl font-bold tracking-tight">Body</h1>
      {start ? <WeekSelector start={start} basePath="/body" /> : null}

      {loading || start === null ? (
        <div className="flex justify-center py-10">
          <Spinner label="Fetching this week" />
        </div>
      ) : null}

      {error ? (
        <div className="flex flex-col gap-3">
          <ErrorMessage>{error}</ErrorMessage>
          <Button variant="secondary" onClick={reload}>
            Try again
          </Button>
        </div>
      ) : null}

      {data && !loading && !error ? (
        <>
          <StaleNotice
            count={data.stale_estimates}
            onRecompute={recompute}
            recomputing={recomputing}
            error={recomputeError}
          />

          <section aria-labelledby="body-map-heading" className="flex flex-col gap-2">
            <h2 id="body-map-heading" className="text-base font-semibold">
              Estimated exposure by region
            </h2>
            <BodyMap
              regions={data.regions}
              selectedRegion={selectedRegion}
              onSelect={setSelectedRegion}
              onExplainWholeBody={() => setExplaining(WHOLE_BODY_ID)}
            />
          </section>

          <RegionBreakdown region={selected} onExplain={() => setExplaining(selectedRegion)} />

          <section aria-labelledby="region-list-heading" className="flex flex-col gap-2">
            <h2 id="region-list-heading" className="text-base font-semibold">
              All regions
            </h2>
            <RegionList regions={data.regions} selectedRegion={selectedRegion} onSelect={setSelectedRegion} />
          </section>

          {pickNotice ? (
            <p role="status" className="rounded-lg border border-primary bg-primary-soft px-4 py-3 text-sm">
              {pickNotice}
            </p>
          ) : null}
          {pickError ? <ErrorMessage>{pickError}</ErrorMessage> : null}
          <UnmappedList items={data.unmapped} onPick={(item, choice) => void handlePick(item, choice)} busy={saving} />

          <p className="text-xs text-muted">
            Knowledge base version {data.kb_version} · Engine version {data.engine_version}
          </p>

          <ExplainPanel
            open={explained !== null}
            content={explained ? explainRegion(data, explained) : null}
            onClose={() => setExplaining(null)}
          />
        </>
      ) : null}
    </div>
  );
}
