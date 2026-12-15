"use client";

import { LoadInfo } from "@/components/load/LoadInfo";
import { EXPOSURE_HEADING, METHODS } from "@/lib/load/method";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { BodyMap } from "@/components/load/BodyMap";
import { ExplainPanel } from "@/components/load/ExplainPanel";
import { FourWeekTile, OverallLoadCard } from "@/components/load/OverallLoadCard";
import { RestDayControls } from "@/components/load/RestDayControls";
import { WEEK_BARS_LABEL, WeekBars } from "@/components/load/WeekBars";
import { BriefingCard } from "./BriefingCard";
import { CarryingMost } from "./CarryingMost";
import { RegionList } from "@/components/load/RegionList";
import { RecomputeNote, StaleNotice } from "@/components/load/StaleNotice";
import { Button, ErrorMessage, Spinner } from "@/components/ui";
import { explainWeekStat } from "@/lib/load/explain";
import { useRecompute, useWeeklyLoad } from "@/lib/load/hooks";
import { rankRegions } from "@/lib/load/regionValues";
import { MUSCLE_ESTIMATE_CAPTION, muscleWeek } from "@/lib/load/muscleView";
import { WeekBreakdown } from "@/components/load/WeekBreakdown";
import { describeRegionBasis, weekActivityCounts, weekAiEstimated } from "@/lib/load/basis";
import type { ViewMode } from "@/lib/load/useViewMode";
import { regionHref } from "@/lib/load/weekLabel";

type BodyThisWeekProps = {
  /** Monday of the current week (device timezone); null until the client knows it. */
  start: string | null;
  mode: ViewMode;
  /** Id of the element the Simple / Detailed tabs control. */
  panelId: string;
};

export const ALL_REGIONS_HEADING = "All 21 regions";

/**
 * "Your body this week" on Today (design/zamor-handoff-v3 app-today, app-detailed, web-today;
 * docs/DESIGN.md section 16.7), on the open layout: no cards. The weekly total (and in Detailed
 * the days as bars) form the left half, the live 3D body with "Carrying the most" (and in
 * Detailed the 4-week comparison and the briefing) the right half; from `lg` the two halves sit
 * side by side, on phones one after the other. Under them: every region as a control, the
 * legends and the full region list (Detailed). Every region links to its
 * detail on /body. The composer below never waits for this data. Each fact is stated once: the
 * logging completeness with the weekly total, the top regions in "Carrying the most"
 * (docs/research/app-data-audit.md, noise 1 to 3).
 */
export function BodyThisWeek({ start, mode, panelId }: BodyThisWeekProps) {
  const router = useRouter();
  const { data, loading, error, reload } = useWeeklyLoad(start);
  const [explaining, setExplaining] = useState<"total" | null>(null);
  const { recomputing, error: recomputeError, note: recomputeNote, recompute } = useRecompute(reload);

  const counts = data ? weekActivityCounts(data.sessions) : null;
  const aiEstimated = data ? weekAiEstimated(data.sessions) : 0;
  const regionBasis = describeRegionBasis(counts?.matched, counts?.total, aiEstimated);
  // The body on Today paints the muscle view (muscular estimate only), like Body.
  const muscles = muscleWeek(data);
  const ranked = data ? rankRegions(muscles.regions, { start: data.start, reference: muscles.reference }) : [];
  const hrefFor = (regionId: string) => regionHref(start, regionId);

  const explainContent = data && explaining ? explainWeekStat(data, "total") : null;

  const mapInfo = data ? (
    <LoadInfo name={EXPOSURE_HEADING} method={METHODS.region} confidence="per-value" source={data.source ?? null} className="-mr-3" />
  ) : null;
  const mapProps = data
    ? {
        regions: muscles.regions,
        reference: muscles.reference,
        selectedRegion: null,
        onSelect: (regionId: string) => router.push(hrefFor(regionId)),
        compact: mode === "simple",
        showStats: false,
        layout: "tile" as const,
      }
    : null;

  return (
    <div id={panelId} role="tabpanel" aria-label={mode === "simple" ? "Simple view" : "Detailed view"} className="app-today-panel">
      {loading || start === null ? (
        <div className="flex justify-center py-6">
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

      {data && mapProps && !loading && !error ? (
        <>
          {/* Left from `lg` (handoff web-today): the total, then the days as bars. */}
          <div className="app-today-left">
            <div className="app-today-overall">
              <OverallLoadCard week={data} onExplain={() => setExplaining("total")} fourWeek="none" />
            </div>
            <hr aria-hidden="true" className="app-sep app-detail-only" />
            <section aria-label={WEEK_BARS_LABEL} className="app-today-bars app-detail-only flex flex-col gap-3" data-load-info-scope="">
              <div className="app-bars-box flex flex-wrap items-center justify-between gap-x-3">
                <p className="font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase" aria-hidden="true">
                  {WEEK_BARS_LABEL}
                </p>
                <LoadInfo name={WEEK_BARS_LABEL} method={METHODS.daily} confidence="logged" source={data.source ?? null} className="-my-3 -mr-3" />
              </div>
              <WeekBars days={data.days} />
            </section>
            {/* In Simple as well as Detailed (medical-biomechanics review 2.1): a day off is said in one tap. */}
            <div className="app-today-rest empty:hidden" data-testid="today-rest-days">
              <RestDayControls week={data} onChanged={reload} />
            </div>
          </div>

          {/* Right from `lg`: the body with "Carrying the most", then the two stats. On phones, Detailed shows the stats first. */}
          <div className="app-today-right">
            <section aria-labelledby="today-map-heading" className="app-today-map" data-load-info-scope="">
              <h2 id="today-map-heading" className="sr-only">
                {EXPOSURE_HEADING}
              </h2>
              <p className="sr-only" data-testid="muscle-caption">
                {MUSCLE_ESTIMATE_CAPTION}
              </p>
              <BodyMap {...mapProps} sections="figure" aside={<CarryingMost ranked={ranked} matched={counts?.matched} activities={counts?.total} aiEstimated={aiEstimated} bodyHref={start ? `/body?start=${start}` : "/body"} info={mapInfo} />} />
            </section>
            <hr aria-hidden="true" className="app-sep app-detail-only" />
            <div className="app-today-tiles app-detail-only">
              <FourWeekTile week={data} className="app-today-fourweek" />
              <BriefingCard week={data} className="app-today-briefing" />
            </div>
          </div>

          {/* Below the handoff's content: every region as a control, the legends and the full list. */}
          <BodyMap {...mapProps} sections="details" />

          {/* After the week's numbers and the body: the page opens on what was done, not on housekeeping. */}
          <StaleNotice
            count={data.stale_estimates}
            onRecompute={recompute}
            recomputing={recomputing}
            error={recomputeError}
          />
          <RecomputeNote note={recomputeNote} />

          {mode === "detailed" ? (
            <section aria-labelledby="today-regions-heading" className="flex flex-col gap-2">
              <h2 id="today-regions-heading" className="text-lg font-bold">
                {ALL_REGIONS_HEADING}
              </h2>
              <RegionList
                regions={muscles.regions}
                selectedRegion={null}
                onSelect={(regionId) => router.push(hrefFor(regionId))}
                source={muscles.source ?? data.source ?? null}
                basis={regionBasis}
                reference={muscles.reference}
              />
            </section>
          ) : null}

          {/* Detailed: by session type, hard and rest days, strength as logged (own view only). */}
          {mode === "detailed" ? <WeekBreakdown week={data} idPrefix="today" /> : null}

          <ExplainPanel open={explainContent !== null} content={explainContent} onClose={() => setExplaining(null)} />
        </>
      ) : null}
    </div>
  );
}
