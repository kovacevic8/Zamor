"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Button, ErrorMessage, PageTitle, Spinner, ViewToggle } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { patchActivity } from "@/lib/api/endpoints";
import { explainRegion } from "@/lib/load/explain";
import { usePreviousWeek, useRecompute, useRegionHistory, useWeeklyLoad } from "@/lib/load/hooks";
import { emptyRegion, pickHighlights, rankRegions } from "@/lib/load/regionValues";
import { WHOLE_BODY_ID, isBodyRegionId } from "@/lib/load/regions";
import { useViewMode } from "@/lib/load/useViewMode";
import { useWeekStart } from "@/lib/load/useWeekStart";
import { regionHref, weekAsideLabel } from "@/lib/load/weekLabel";
import type { KBActivityOut, RegionSummary, UnmappedActivityRef } from "@/lib/api/types";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { BodyMap } from "./BodyMap";
import { ExplainPanel } from "./ExplainPanel";
import { LoadTypeFilter } from "./LoadTypeFilter";
import { RegionDetail } from "./RegionDetail";
import { RegionList } from "./RegionList";
import { RegionStatCards } from "./RegionStatCards";
import { StaleNotice } from "./StaleNotice";
import { UnmappedList } from "./UnmappedList";
import { WeekSelector } from "./WeekSelector";

export { emptyRegion };

export const PICK_SAVE_ERROR = "Couldn't save that match. Please try again.";
export const BODY_TITLE = "Body load";
export const ALL_REGIONS_HEADING = "All 16 regions";

const PANEL_ID = "body-panel";

/** A `?region=` value worth opening: a drawn region id (never the whole-body stat). */
function regionParamOf(value: string | null): string | null {
  if (!value || value === WHOLE_BODY_ID || !isBodyRegionId(value)) return null;
  return value;
}

/**
 * /body (docs/DESIGN.md section 5): load-type filter chips, the body map coloured by level,
 * the three stat cards (Simple) or "All 16 regions" (Detailed), the unmatched activities (AC2.6)
 * and the stale notice. `/body?region=<id>` opens the region detail in place.
 */
export function BodyScreen() {
  const start = useWeekStart();
  const router = useRouter();
  const searchParams = useSearchParams();
  const regionParam = regionParamOf(searchParams.get("region"));
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const week = useWeeklyLoad(start);
  const { data, loading, error, reload } = week;
  const previous = usePreviousWeek(start);
  const [mode, setMode] = useViewMode("body");
  const [selectedRegion, setSelectedRegion] = useState<string | null>(regionParam);
  // The two older weeks are only requested while a region detail is open.
  const history = useRegionHistory(selectedRegion && start ? start : null, { current: week, previous });
  const [loadType, setLoadType] = useState<string | null>(null);
  const [explaining, setExplaining] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [pickNotice, setPickNotice] = useState<string | null>(null);
  const [pickError, setPickError] = useState<string | null>(null);
  const { recomputing, error: recomputeError, recompute } = useRecompute(reload);

  // The URL is the source of truth for the open region (deep links, back button); the local
  // state only lets the detail open before the navigation lands.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSelectedRegion(regionParam);
  }, [regionParam]);

  const previousRegions = previous.data?.regions ?? null;
  const ranked = data ? rankRegions(data.regions, { previous: previousRegions, start: data.start }) : [];
  const rankedFiltered = data && loadType ? rankRegions(data.regions, { previous: previousRegions, loadType, start: data.start }) : ranked;

  const regionById = (regionId: string | null): RegionSummary | null => {
    if (!data || !regionId) return null;
    return data.regions.find((region) => region.region_id === regionId) ?? emptyRegion(regionId, data.start);
  };
  const selected = regionById(selectedRegion);
  const selectedRow = ranked.find((row) => row.id === selectedRegion) ?? null;
  const explained = regionById(explaining);

  function hrefFor(regionId: string): string {
    return regionHref(start, regionId);
  }

  function openRegion(regionId: string) {
    setSelectedRegion(regionId);
    router.push(hrefFor(regionId));
  }

  function closeRegion() {
    setSelectedRegion(null);
    router.push(start ? `/body?start=${start}` : "/body");
  }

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

  const explainPanel = data ? (
    <ExplainPanel
      open={explained !== null}
      content={explained ? explainRegion(data, explained) : null}
      onClose={() => setExplaining(null)}
    />
  ) : null;

  if (data && !loading && !error && selected && selectedRow && start) {
    return (
      <div className="flex flex-col gap-4">
        <RegionDetail
          region={selected}
          row={selectedRow}
          source={data.source}
          weekStart={start}
          history={history}
          onBack={closeRegion}
          onExplain={() => setExplaining(selected.region_id)}
        />
        <p className="text-xs text-muted">
          Knowledge base version {data.kb_version} · Engine version {data.engine_version}
        </p>
        {explainPanel}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <PageTitle aside={start ? weekAsideLabel(start) : undefined}>{BODY_TITLE}</PageTitle>
      {start ? <WeekSelector start={start} basePath="/body" /> : null}
      <ViewToggle mode={mode} onChange={setMode} panelId={PANEL_ID} />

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
        <div id={PANEL_ID} role="tabpanel" aria-label={mode === "simple" ? "Simple view" : "Detailed view"} className="flex flex-col gap-4">
          <StaleNotice
            count={data.stale_estimates}
            onRecompute={recompute}
            recomputing={recomputing}
            error={recomputeError}
          />

          <LoadTypeFilter value={loadType} onChange={setLoadType} />

          <section aria-labelledby="body-map-heading" className="flex flex-col gap-2">
            <h2 id="body-map-heading" className="text-lg font-bold">
              Estimated exposure by region
            </h2>
            <BodyMap
              regions={data.regions}
              selectedRegion={selectedRegion}
              onSelect={openRegion}
              onExplainWholeBody={() => setExplaining(WHOLE_BODY_ID)}
              loadType={loadType}
            />
          </section>

          {mode === "simple" ? (
            <RegionStatCards highlights={pickHighlights(rankedFiltered)} hrefFor={hrefFor} />
          ) : (
            <section aria-labelledby="region-list-heading" className="flex flex-col gap-2">
              <h2 id="region-list-heading" className="text-lg font-bold">
                {ALL_REGIONS_HEADING}
              </h2>
              <RegionList
                regions={data.regions}
                previousRegions={previousRegions}
                loadType={loadType}
                selectedRegion={selectedRegion}
                onSelect={openRegion}
              />
            </section>
          )}

          {pickNotice ? (
            <p role="status" className="rounded-card bg-primary-soft px-4 py-3 text-sm">
              {pickNotice}
            </p>
          ) : null}
          {pickError ? <ErrorMessage>{pickError}</ErrorMessage> : null}
          <UnmappedList items={data.unmapped} onPick={(item, choice) => void handlePick(item, choice)} busy={saving} />

          <p className="text-xs text-muted">
            Knowledge base version {data.kb_version} · Engine version {data.engine_version}
          </p>

          {explainPanel}
        </div>
      ) : null}
    </div>
  );
}
