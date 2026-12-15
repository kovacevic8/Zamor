"use client";

import { LoadInfo } from "./LoadInfo";
import { EXPOSURE_HEADING, METHODS } from "@/lib/load/method";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { todayIso } from "@/components/auth/validation";
import { GuidanceList } from "@/components/soreness/GuidanceList";
import { SorenessList } from "@/components/soreness/SorenessList";
import { SorenessLogControl } from "@/components/soreness/SorenessLogControl";
import { SorenessSheet } from "@/components/soreness/SorenessSheet";
import { Button, ErrorMessage, ScreenHead, Spinner } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { patchActivity } from "@/lib/api/endpoints";
import { explainRegion } from "@/lib/load/explain";
import { useRecompute, useWeeklyLoad } from "@/lib/load/hooks";
import { emptyRegion, rankRegions } from "@/lib/load/regionValues";
import { describeRegionBasis, weekActivityCounts, weekAiEstimated } from "@/lib/load/basis";
import { MUSCLES_HEADING, MUSCLE_ESTIMATE_CAPTION, NO_MUSCLE_VIEW_MESSAGE, muscleWeek } from "@/lib/load/muscleView";
import { WHOLE_BODY_ID, isBodyRegionId } from "@/lib/load/regions";
import { weekSites } from "@/lib/load/sites";
import { isMinorOn } from "@/lib/sharing/age";
import { describeSides } from "@/lib/tennis/sides";
import { useAthleteCapabilities, useOptionalAthlete } from "@/components/layout/AthleteProvider";
import { useViewMode } from "@/lib/load/useViewMode";
import { useWeekStart } from "@/lib/load/useWeekStart";
import { regionHref, weekAsideLabel } from "@/lib/load/weekLabel";
import type { KBActivityOut, RegionSummary, UnmappedActivityRef } from "@/lib/api/types";
import {
  lastDaysRange,
  useBodyAreas,
  useDeleteSoreness,
  useLogSoreness,
  useRememberPhrase,
  useSafetyNotes,
  useSoreness,
  type RememberOutcome,
} from "@/lib/phase3/hooks";
import type { SorenessCreateRequest, SorenessCreateResponse, SorenessEntry } from "@/lib/phase3/types";
import { useHydrated } from "@/lib/useHydrated";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { CarryingMostList } from "@/components/today/CarryingMost";
import { AnatomyBody } from "./AnatomyBody";
import { BodyMap } from "./BodyMap";
import { ExplainPanel } from "./ExplainPanel";
import { RegionDetail } from "./RegionDetail";
import { RegionList } from "./RegionList";
import { SitesList } from "./SitesList";
import { RecomputeNote } from "./StaleNotice";
import { UNMAPPED_HEADING_ID, UnmappedList } from "./UnmappedList";
import { WeekSelector } from "./WeekSelector";

export { emptyRegion };

export const PICK_SAVE_ERROR = "Couldn't save that match. Please try again.";

/**
 * The notice after a picker choice; says whether the phrase was remembered too (`remembered`:
 * null when "Remember this" was off). A reserved phrase shows the API's own message.
 */
export function describePickNotice(nameRaw: string, activityName: string, remembered: RememberOutcome | null): string {
  const base = `Matched "${nameRaw}" to ${activityName}.`;
  if (remembered === null) return base;
  if (remembered.ok) return `${base} Saved to your phrases.`;
  return `${base} ${remembered.message ?? "The phrase couldn't be saved for next time."}`;
}
export const BODY_TITLE = "Body load";
/** A week with no session: one short line; the way to log is the "+" in the navigation. */
export const EMPTY_WEEK_MESSAGE = "No sessions logged this week.";
export const ALL_REGIONS_HEADING = "All 21 regions";
export const SORENESS_HEADING = "Soreness and pain";
export const SORENESS_RECENT_LABEL = "Soreness and pain, last 14 days";
/** Detailed for an athlete under 18: why the drawn figure stands where the 3D muscles would be. */
export const MINOR_FIGURE_NOTE = "The 3D muscle view is for athletes aged 18 and over.";

const PANEL_ID = "body-panel";

/** A `?region=` value worth opening: a drawn region id (never the whole-body stat). */
function regionParamOf(value: string | null): string | null {
  if (!value || value === WHOLE_BODY_ID || !isBodyRegionId(value)) return null;
  return value;
}

/**
 * /body (docs/DESIGN.md sections 5 and 16.20). Two layers, never mixed.
 *
 * 1. Muscles: the body paints only the muscle view (`WeeklySummary.muscle_view`, the muscular
 *    estimate), in the one-hue load scale, captioned as an estimate. Simple: the 21-region figure
 *    with "Carrying the most". Detailed: the anatomy model shaded by muscle group
 *    (`AnatomyBody`), where `?region=<id>` zooms in on a group and opens its detail under the
 *    body. An athlete under 18 is not offered the 3D muscle model: Detailed keeps the region
 *    figure.
 * 2. Joints, tendons and bone (Detailed, own view): named sites with plain counts and last
 *    week's value (`SitesList`). No colour scale and no levels.
 *
 * There is no load-type filter (removed 2026-12-04). Soreness and pain is its own plain list
 * below, entered from a sheet of body areas; pain is never drawn on the muscle estimate.
 */
export function BodyScreen() {
  const start = useWeekStart();
  const router = useRouter();
  const searchParams = useSearchParams();
  const regionParam = regionParamOf(searchParams.get("region"));
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const { data, loading, error, reload } = useWeeklyLoad(start);
  const [mode, setMode] = useViewMode("body");
  // The Detailed body plays its opening reveal on each switch from Simple, not on every re-fetch.
  const [revealShown, setRevealShown] = useState(false);
  const [selectedRegion, setSelectedRegion] = useState<string | null>(regionParam);
  const [explaining, setExplaining] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const { rememberPhrase } = useRememberPhrase();
  const [pickNotice, setPickNotice] = useState<string | null>(null);
  const [pickError, setPickError] = useState<string | null>(null);
  const { recomputing, error: recomputeError, note: recomputeNote, recompute } = useRecompute(reload);

  // Soreness and pain (Phase 3): the last 14 days ending today, in the device timezone.
  const hydrated = useHydrated();
  const today = hydrated ? todayIso() : null;
  const sorenessState = useSoreness(today ? lastDaysRange(today) : null);
  const { logSoreness, saving: loggingSoreness, error: logError, clearError: clearLogError } = useLogSoreness();
  const { deleteSoreness, deleting: deletingSoreness, error: deleteError } = useDeleteSoreness();
  const [logOpen, setLogOpen] = useState(false);
  const [lastLogged, setLastLogged] = useState<SorenessCreateResponse | null>(null);
  const guidanceByArea = sorenessState.data?.guidance_by_area ?? null;
  // The pain log's fixed lists and the two static notes: the API's labels and text, verbatim.
  const bodyAreas = useBodyAreas();
  const safetyNotes = useSafetyNotes();
  // Under 18: the 3D muscle model is not offered (medical-biomechanics review 4.2).
  const athlete = useOptionalAthlete();
  const capabilities = useAthleteCapabilities();
  const minor = athlete ? isMinorOn(athlete, today) : false;

  // The URL is the source of truth for the open region (deep links, back button); the local
  // state only lets the detail open before the navigation lands.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSelectedRegion(regionParam);
  }, [regionParam]);

  // Everything drawn or ranked on this screen reads the muscle view, never the all-types totals.
  const muscles = muscleWeek(data);
  const reference = muscles.reference;
  const sites = weekSites(data);
  const sidesSentence = capabilities.asymmetry && athlete ? describeSides(athlete.handedness, athlete.backhand) : null;
  const counts = data ? weekActivityCounts(data.sessions) : null;
  const aiEstimated = data ? weekAiEstimated(data.sessions) : 0;
  const regionBasis = describeRegionBasis(counts?.matched, counts?.total, aiEstimated);
  // Beside the figure: how many of the week's activities the picture rests on, when some are
  // missing, as a link to the "Not included yet" list further down.
  const matchedProps = { matched: counts?.matched, activities: counts?.total, aiEstimated, noteHref: `#${UNMAPPED_HEADING_ID}` };
  const ranked = data ? rankRegions(muscles.regions, { start: data.start, reference }) : [];

  const regionById = (regionId: string | null): RegionSummary | null => {
    if (!data || !regionId) return null;
    return muscles.regions.find((region) => region.region_id === regionId) ?? emptyRegion(regionId, data.start);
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

  function openLog() {
    clearLogError();
    setLogOpen(true);
  }

  async function handleLogSoreness(body: SorenessCreateRequest) {
    const entry = await logSoreness(body);
    if (!entry) return;
    setLastLogged(entry);
    setLogOpen(false);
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
      content={explained ? explainRegion(data, explained, { allTypes: true }) : null}
      onClose={() => setExplaining(null)}
    />
  ) : null;

  const detailed = mode === "detailed";
  // The 3D muscles: Detailed, and only for an adult athlete.
  const anatomy = detailed && !minor;
  // Detailed: the region detail opens under the body, which stays and zooms in on the region.
  const regionOpen = Boolean(detailed && data && selected && selectedRow && start);

  if (data && !loading && !error && selected && selectedRow && start && !detailed) {
    return (
      <div className="flex flex-col gap-4">
        <RegionDetail
          region={selected}
          row={selectedRow}
          source={data.source}
          weekStart={start}
          sessions={data.sessions}
          onBack={closeRegion}
          onExplain={() => setExplaining(selected.region_id)}
          basis={regionBasis}
          contributorShares={false}
        />
        {explainPanel}
      </div>
    );
  }

  // The week: under the body on phones, in the left column from `lg` in Simple; under the head
  // while there is no week to show. The view toggle is not here: it is in the head, the first
  // control of the page (docs/DESIGN.md 16.18).
  const controls = start ? (
    <div className="app-body-controls flex flex-col gap-3">
      <WeekSelector start={start} basePath="/body" />
    </div>
  ) : null;
  const ready = Boolean(data && !loading && !error);

  return (
    <div className="app-wide app-body" data-view={mode}>
      {/* With a region open in Detailed, the region's own heading is the page's title. */}
      {regionOpen ? null : (
        <ScreenHead
          className="app-body-title"
          aside={start ? weekAsideLabel(start) : undefined}
          mode={mode}
          onModeChange={(next) => {
            if (next === "simple") setRevealShown(false);
            setMode(next);
          }}
          panelId={PANEL_ID}
        >
          Body <span className="dim">load</span>
        </ScreenHead>
      )}
      {ready ? null : controls}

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
        <div id={PANEL_ID} role="tabpanel" aria-label={mode === "simple" ? "Simple view" : "Detailed view"} className="app-body-panel">
          {/* The "older rule set" notice is on Today only (owner 2026-12-04: one place); Recompute here is offered by the "Not included yet" list when it applies. */}
          <RecomputeNote note={recomputeNote} />

          <section aria-labelledby="body-map-heading" className="app-body-map" data-load-info-scope="">
            {/* The eyebrow above the title (handoff app-body), with the map's info control. */}
            <div className="app-body-eyebrow flex flex-wrap items-center justify-between">
              <h2 id="body-map-heading" className="font-mono text-[11px] leading-[14px] font-normal tracking-[.08em] text-muted uppercase">
                {EXPOSURE_HEADING}
              </h2>
              <LoadInfo name={EXPOSURE_HEADING} method={METHODS.region} confidence="per-value" source={muscles.source ?? data.source ?? null} anchor={detailed ? "muscles-tendons" : "body-regions"} className="-my-3.5 -mr-3" />
            </div>
            {anatomy ? (
              <>
                {/* Detailed: the anatomy body; the drawn figure stands in where 3D cannot run. */}
                <AnatomyBody
                  groups={ranked}
                  source={muscles.source}
                  region={selectedRegion}
                  onRegionChange={(regionId) => (regionId ? openRegion(regionId) : closeRegion())}
                  basis={regionBasis}
                  intro={!revealShown}
                  onShown={() => setRevealShown(true)}
                  fallback={
                    <BodyMap
                      regions={muscles.regions}
                      selectedRegion={selectedRegion}
                      onSelect={openRegion}
                      reference={reference}
                      figure="flat"
                      sections="figure"
                    />
                  }
                />
                {regionOpen ? null : (
                  <div className="app-anatomy-below">
                    <BodyMap
                      regions={muscles.regions}
                      selectedRegion={selectedRegion}
                      onSelect={openRegion}
                      reference={reference}
                      // The regions are already controls here (the zoom chips, the list below).
                      figure="flat"
                      sections="details"
                      carrying={<CarryingMostList ranked={ranked} id="body-carrying-label" {...matchedProps} />}
                    />
                  </div>
                )}
              </>
            ) : (
              <BodyMap
                regions={muscles.regions}
                selectedRegion={selectedRegion}
                onSelect={openRegion}
                reference={reference}
                compact
                carrying={<CarryingMostList ranked={ranked} id="body-carrying-label" {...matchedProps} />}
              />
            )}
            {/* What the picture is, said once under it, in both views. */}
            <p className="app-body-caption text-[13px] leading-[18px] text-muted" data-testid="muscle-caption">
              {muscles.available ? MUSCLE_ESTIMATE_CAPTION : NO_MUSCLE_VIEW_MESSAGE}
            </p>
            {detailed && minor ? (
              <p className="text-[13px] leading-[18px] text-muted" data-testid="minor-figure-note">
                {MINOR_FIGURE_NOTE}
              </p>
            ) : null}
            {detailed && sidesSentence && !regionOpen ? (
              <p className="text-sm" data-testid="sides-sentence">
                {sidesSentence}
              </p>
            ) : null}
          </section>

          {/* Below the handoff's content: the week, the view and everything else about the regions. */}
          <div className="app-body-side flex flex-col gap-3.5 lg:w-full lg:gap-5">
          {regionOpen && selected && selectedRow && start ? (
            <>
              <RegionDetail
                region={selected}
                row={selectedRow}
                source={data.source}
                weekStart={start}
                sessions={data.sessions}
                onBack={closeRegion}
                onExplain={() => setExplaining(selected.region_id)}
                basis={regionBasis}
                contributorShares={false}
              />
            </>
          ) : (
          <>
          {/* From `lg` in Simple these sit in the left column under the title (`.app-body-aside`), not under the figure. */}
          <div className="app-body-aside flex flex-col gap-3.5 lg:gap-5">
            {controls}
            <SorenessLogControl onOpen={openLog} lastLogged={lastLogged} disabled={today === null} />
          </div>
          {logOpen && today ? (
            <SorenessSheet
              options={bodyAreas.data}
              optionsError={bodyAreas.error}
              onRetryOptions={bodyAreas.reload}
              safetyNotes={safetyNotes.data?.items ?? []}
              defaultDate={today}
              maxDate={today}
              saving={loggingSoreness}
              error={logError}
              onClose={() => setLogOpen(false)}
              onSubmit={(body) => void handleLogSoreness(body)}
            />
          ) : null}

          {/*
            Simple names the top regions once: "Carrying the most" sits beside the body from `lg`
            (in the map above) and here on phones, where the map has no room for it. It replaces
            the three stat cards (2026-12-02; "Least loaded" was usually a trivial value).
          */}
          {mode === "simple" ? (
            <CarryingMostList ranked={ranked} id="body-carrying-phone-label" className="lg:hidden" {...matchedProps} />
          ) : (
            <>
              <section aria-labelledby="region-list-heading" className="flex flex-col gap-2">
                <h2 id="region-list-heading" className="text-lg font-bold">
                  {MUSCLES_HEADING} <span className="font-normal text-muted">· {ALL_REGIONS_HEADING}</span>
                </h2>
                <RegionList
                  regions={muscles.regions}
                  selectedRegion={selectedRegion}
                  onSelect={openRegion}
                  source={muscles.source ?? data.source ?? null}
                  basis={regionBasis}
                  reference={reference}
                />
              </section>
              {/* The second layer: counts, never a shade. Own view only; hidden when the API sends none. */}
              <SitesList sites={sites} />
            </>
          )}

          {pickNotice ? (
            <p role="status" className="rounded-card bg-primary-soft px-4 py-3 text-sm">
              {pickNotice}
            </p>
          ) : null}
          {pickError ? <ErrorMessage>{pickError}</ErrorMessage> : null}
          {data.sessions.length === 0 && data.unmapped.length === 0 ? (
            // An empty week has no activities to match or miss: say what the screen is waiting for instead.
            <p className="text-sm text-muted" data-testid="body-empty-week">
              {EMPTY_WEEK_MESSAGE}
            </p>
          ) : (
            <UnmappedList items={data.unmapped} onPick={(item, choice, remember) => void handlePick(item, choice, remember)} busy={saving} onRecompute={recompute} recomputing={recomputing} recomputeError={recomputeError} />
          )}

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
            <GuidanceList guidanceByArea={guidanceByArea} />
            {sorenessState.data ? (
              <SorenessList
                items={sorenessState.data.items}
                options={bodyAreas.data}
                label={SORENESS_RECENT_LABEL}
                deleting={deletingSoreness}
                onDelete={(entry) => void handleDeleteSoreness(entry)}
              />
            ) : null}
          </section>
          </>
          )}
          </div>

          {explainPanel}
        </div>
      ) : null}
    </div>
  );
}
