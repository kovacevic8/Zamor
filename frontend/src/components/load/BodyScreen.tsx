"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { todayIso } from "@/components/auth/validation";
import { GuidanceList, regionNamesOf, shownGuidanceRegions } from "@/components/soreness/GuidanceList";
import { SorenessList } from "@/components/soreness/SorenessList";
import { SorenessLogControl } from "@/components/soreness/SorenessLogControl";
import { SorenessSheet } from "@/components/soreness/SorenessSheet";
import { Button, Card, ErrorMessage, PageTitle, Spinner, ViewToggle } from "@/components/ui";
import { WeekSkeleton } from "@/components/today/BodyThisWeek";
import { isApiError } from "@/lib/api/client";
import { patchActivity } from "@/lib/api/endpoints";
import { explainRegion } from "@/lib/load/explain";
import { useRecompute, useRegionHistory, useWeeklyLoad } from "@/lib/load/hooks";
import { emptyRegion, hasPreviousWeek, pickHighlights, rankRegions } from "@/lib/load/regionValues";
import { BODY_REGION_NAMES, WHOLE_BODY_ID, isBodyRegionId, regionName } from "@/lib/load/regions";
import { useViewMode } from "@/lib/load/useViewMode";
import { useWeekStart } from "@/lib/load/useWeekStart";
import { regionHref, weekAsideLabel } from "@/lib/load/weekLabel";
import type { KBActivityOut, RegionSummary, UnmappedActivityRef } from "@/lib/api/types";
import {
  lastDaysRange,
  useDeleteSoreness,
  useLogSoreness,
  useRememberPhrase,
  useSoreness,
  type RememberOutcome,
} from "@/lib/phase3/hooks";
import type { SorenessCreateRequest, SorenessCreateResponse, SorenessEntry } from "@/lib/phase3/types";
import { useHydrated } from "@/lib/useHydrated";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { BodyMap } from "./BodyMap";
import { AboutEstimates } from "./AboutEstimates";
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

/**
 * The notice after a picker choice; says whether the phrase was remembered too (`remembered`:
 * null when "Remember this" was off). A reserved phrase shows the API's own message.
 */
export function describePickNotice(nameRaw: string, activityName: string, remembered: RememberOutcome | null): string {
  const base = `Matched "${nameRaw}" to ${activityName}. The estimates for that session are being refreshed.`;
  if (remembered === null) return base;
  if (remembered.ok) return `${base} Saved to your phrases, so next time it's matched straight away.`;
  return `${base} ${remembered.message ?? "The phrase couldn't be saved for next time."}`;
}
export const BODY_TITLE = "Body load";
export const ALL_REGIONS_HEADING = "All 16 regions";
export const SORENESS_HEADING = "Soreness and pain";
export const SORENESS_RECENT_LABEL = "Soreness and pain, last 14 days";
/**
 * The marker's accessible text on regions with active guidance (text, not colour only). Neutral
 * on purpose: it points to the note in "Soreness and pain" below, with no alarm framing.
 */
export const GUIDANCE_MARKER = "see note below";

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
  const [mode, setMode] = useViewMode("body");
  const [selectedRegion, setSelectedRegion] = useState<string | null>(regionParam);
  // The two older weeks are only requested while a region detail is open.
  const history = useRegionHistory(selectedRegion && start ? start : null, { current: week });
  const [loadType, setLoadType] = useState<string | null>(null);
  const [explaining, setExplaining] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const { rememberPhrase } = useRememberPhrase();
  const [pickNotice, setPickNotice] = useState<string | null>(null);
  const [pickError, setPickError] = useState<string | null>(null);
  const { recomputing, error: recomputeError, recompute } = useRecompute(reload);

  // Soreness and pain (Phase 3): the last 14 days ending today, in the device timezone.
  const hydrated = useHydrated();
  const today = hydrated ? todayIso() : null;
  const sorenessState = useSoreness(today ? lastDaysRange(today) : null);
  const { logSoreness, saving: loggingSoreness, error: logError, clearError: clearLogError } = useLogSoreness();
  const { deleteSoreness, deleting: deletingSoreness, error: deleteError } = useDeleteSoreness();
  const [logMode, setLogMode] = useState(false);
  const [logRegion, setLogRegion] = useState<string | null>(null);
  const [lastLogged, setLastLogged] = useState<SorenessCreateResponse | null>(null);
  const guidanceByRegion = sorenessState.data?.guidance_by_region ?? null;
  const guidanceNames = regionNamesOf(sorenessState.data?.items ?? []);
  const markers: Record<string, string> = {};
  for (const regionId of shownGuidanceRegions(guidanceByRegion)) markers[regionId] = GUIDANCE_MARKER;

  // The URL is the source of truth for the open region (deep links, back button); the local
  // state only lets the detail open before the navigation lands.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSelectedRegion(regionParam);
  }, [regionParam]);

  const hadPrevious = data ? hasPreviousWeek(data) : false;
  const ranked = data ? rankRegions(data.regions, { hadPrevious, start: data.start }) : [];
  const rankedFiltered = data && loadType ? rankRegions(data.regions, { hadPrevious, loadType, start: data.start }) : ranked;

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

  /** In log mode a tap on a region opens the soreness sheet instead of the region detail. */
  function handleMapSelect(regionId: string) {
    if (logMode) {
      clearLogError();
      setLogRegion(regionId);
      return;
    }
    openRegion(regionId);
  }

  function toggleLogMode() {
    setLogMode((current) => !current);
    setLogRegion(null);
  }

  async function handleLogSoreness(body: SorenessCreateRequest) {
    const entry = await logSoreness(body);
    if (!entry) return;
    setLastLogged(entry);
    setLogRegion(null);
    setLogMode(false);
    sorenessState.reload();
  }

  async function handleDeleteSoreness(entry: SorenessEntry) {
    const result = await deleteSoreness(entry.id);
    if (result === null) return;
    if (lastLogged?.id === entry.id) setLastLogged(null);
    sorenessState.reload();
  }

  function closeRegion() {
    setSelectedRegion(null);
    router.push(start ? `/body?start=${start}` : "/body");
  }

  /**
   * "Help us understand this drill": saves the choice as a `canonical_id` correction through
   * `PATCH /sessions/{id}/activities/{position}`. The backend recomputes the estimate
   * synchronously, so the week is simply re-fetched afterwards. With "Remember this" on, the
   * phrase is then saved as the athlete's vocabulary (`POST /vocabulary`).
   */
  async function handlePick(item: UnmappedActivityRef, choice: KBActivityOut, remember: boolean) {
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
    // "Remember this": after the match is saved; a failure never undoes it.
    const remembered = remember ? await rememberPhrase(item.name_raw.trim(), choice.id) : null;
    setSaving(false);
    setPickNotice(describePickNotice(item.name_raw, choice.name, remembered));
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
          sessions={data.sessions}
          onBack={closeRegion}
          onExplain={() => setExplaining(selected.region_id)}
        />
        <GuidanceList guidanceByRegion={guidanceByRegion} names={guidanceNames} regionId={selected.region_id} />
        <AboutEstimates kbVersion={data.kb_version} engineVersion={data.engine_version} />
        {explainPanel}
      </div>
    );
  }

  return (
    <div data-wide className="flex flex-col gap-4 lg:gap-6">
      <PageTitle aside={start ? weekAsideLabel(start) : undefined}>{BODY_TITLE}</PageTitle>
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between lg:gap-6">
        {start ? (
          <div className="lg:w-[26rem]">
            <WeekSelector start={start} basePath="/body" />
          </div>
        ) : null}
        <ViewToggle mode={mode} onChange={setMode} panelId={PANEL_ID} className="lg:w-56" />
      </div>

      {loading || start === null ? <WeekSkeleton /> : null}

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

          {/* Two columns from 1024px (map | numbers); below that the wrappers are `contents`. */}
          <div className="contents lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-start lg:gap-6">
          <div className="contents lg:flex lg:min-w-0 lg:flex-col lg:gap-4">
          <Card as="section" aria-labelledby="body-map-heading" className="flex flex-col gap-2">
            <h2 id="body-map-heading" className="text-lg leading-snug font-bold tracking-tight">
              Estimated exposure by region
            </h2>
            <BodyMap
              regions={data.regions}
              selectedRegion={selectedRegion}
              onSelect={handleMapSelect}
              onExplainWholeBody={() => setExplaining(WHOLE_BODY_ID)}
              loadType={loadType}
              markers={markers}
              inCard
            />
          </Card>

          <SorenessLogControl logMode={logMode} onToggleLogMode={toggleLogMode} lastLogged={lastLogged} disabled={today === null} />
          {logRegion && today ? (
            <SorenessSheet
              key={logRegion}
              regionId={logRegion}
              regionName={regionName(logRegion, isBodyRegionId(logRegion) ? BODY_REGION_NAMES[logRegion] : null)}
              defaultDate={today}
              maxDate={today}
              saving={loggingSoreness}
              error={logError}
              onClose={() => setLogRegion(null)}
              onSubmit={(body) => void handleLogSoreness(body)}
            />
          ) : null}
          </div>

          <div className="contents lg:flex lg:min-w-0 lg:flex-col lg:gap-4">
          {mode === "simple" ? (
            <RegionStatCards highlights={pickHighlights(rankedFiltered)} hrefFor={hrefFor} />
          ) : (
            <section aria-labelledby="region-list-heading" className="flex flex-col gap-2">
              <h2 id="region-list-heading" className="text-lg font-bold">
                {ALL_REGIONS_HEADING}
              </h2>
              <RegionList
                hadPrevious={hadPrevious}
                regions={data.regions}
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
          <UnmappedList items={data.unmapped} onPick={(item, choice, remember) => void handlePick(item, choice, remember)} busy={saving} />

          <section aria-labelledby="soreness-heading" className="flex flex-col gap-2">
            <h2 id="soreness-heading" className="text-base font-semibold">
              {SORENESS_HEADING}
            </h2>
            {sorenessState.loading ? (
              <div className="flex justify-center py-2">
                <Spinner label="Fetching your entries" />
              </div>
            ) : null}
            {sorenessState.error ? (
              <div className="flex flex-col gap-2">
                <ErrorMessage>{sorenessState.error}</ErrorMessage>
                <div>
                  <Button variant="secondary" onClick={sorenessState.reload}>
                    Try again
                  </Button>
                </div>
              </div>
            ) : null}
            {deleteError ? <ErrorMessage>{deleteError}</ErrorMessage> : null}
            <GuidanceList guidanceByRegion={guidanceByRegion} names={guidanceNames} />
            {sorenessState.data ? (
              <SorenessList
                items={sorenessState.data.items}
                label={SORENESS_RECENT_LABEL}
                deleting={deletingSoreness}
                onDelete={(entry) => void handleDeleteSoreness(entry)}
              />
            ) : null}
          </section>
          </div>
          </div>

          <AboutEstimates kbVersion={data.kb_version} engineVersion={data.engine_version} />

          {explainPanel}
        </div>
      ) : null}
    </div>
  );
}
