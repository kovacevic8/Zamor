"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { BodyMap } from "@/components/load/BodyMap";
import { ExplainPanel } from "@/components/load/ExplainPanel";
import { OverallLoadCard } from "@/components/load/OverallLoadCard";
import { RegionList } from "@/components/load/RegionList";
import { RegionStatCards } from "@/components/load/RegionStatCards";
import { StaleNotice } from "@/components/load/StaleNotice";
import { Button, ErrorMessage, Spinner } from "@/components/ui";
import { explainRegion, explainWeekStat } from "@/lib/load/explain";
import { usePreviousWeek, useRecompute, useWeeklyLoad } from "@/lib/load/hooks";
import { pickHighlights, rankRegions, wholeBodyOf } from "@/lib/load/regionValues";
import { WHOLE_BODY_ID } from "@/lib/load/regions";
import type { ViewMode } from "@/lib/load/useViewMode";
import { regionHref } from "@/lib/load/weekLabel";

type BodyThisWeekProps = {
  /** Monday of the current week (device timezone); null until the client knows it. */
  start: string | null;
  mode: ViewMode;
  /** Id of the element the Simple / Detailed tabs control. */
  panelId: string;
};

export const ALL_REGIONS_HEADING = "All 16 regions";

/**
 * "Your body this week" on Today (docs/DESIGN.md section 4): the overall-load card, the body
 * map coloured by level, the three stat cards, and (Detailed) the full region list. Every
 * region links to its detail on /body. The composer below never waits for this data.
 */
export function BodyThisWeek({ start, mode, panelId }: BodyThisWeekProps) {
  const router = useRouter();
  const { data, loading, error, reload } = useWeeklyLoad(start);
  const previous = usePreviousWeek(start);
  const [explaining, setExplaining] = useState<"total" | "whole_body" | null>(null);
  const { recomputing, error: recomputeError, recompute } = useRecompute(reload);

  const previousRegions = previous.data?.regions ?? null;
  const ranked = data ? rankRegions(data.regions, { previous: previousRegions, start: data.start }) : [];
  const hrefFor = (regionId: string) => regionHref(start, regionId);

  const explainContent = (() => {
    if (!data || !explaining) return null;
    if (explaining === "total") return explainWeekStat(data, "total");
    return explainRegion(data, wholeBodyOf(data.regions, data.start));
  })();

  return (
    <div
      id={panelId}
      role="tabpanel"
      aria-label={mode === "simple" ? "Simple view" : "Detailed view"}
      className="flex flex-col gap-4"
    >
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

      {data && !loading && !error ? (
        <>
          <StaleNotice
            count={data.stale_estimates}
            onRecompute={recompute}
            recomputing={recomputing}
            error={recomputeError}
          />

          <OverallLoadCard week={data} onExplain={() => setExplaining("total")} />

          <section aria-labelledby="today-map-heading" className="flex flex-col gap-2">
            <h2 id="today-map-heading" className="sr-only">
              Estimated exposure by region
            </h2>
            <BodyMap
              regions={data.regions}
              selectedRegion={null}
              onSelect={(regionId) => router.push(hrefFor(regionId))}
              onExplainWholeBody={() => setExplaining(WHOLE_BODY_ID)}
            />
          </section>

          <RegionStatCards highlights={pickHighlights(ranked)} hrefFor={hrefFor} />

          {mode === "detailed" ? (
            <section aria-labelledby="today-regions-heading" className="flex flex-col gap-2">
              <h2 id="today-regions-heading" className="text-lg font-bold">
                {ALL_REGIONS_HEADING}
              </h2>
              <RegionList
                regions={data.regions}
                previousRegions={previousRegions}
                selectedRegion={null}
                onSelect={(regionId) => router.push(hrefFor(regionId))}
              />
            </section>
          ) : null}

          <ExplainPanel open={explainContent !== null} content={explainContent} onClose={() => setExplaining(null)} />
        </>
      ) : null}
    </div>
  );
}
