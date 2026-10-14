"use client";

import Link from "next/link";
import { useState } from "react";
import { Button, ErrorMessage, PageTitle, SegmentedControl, Skeleton, SkeletonCard, SkeletonGroup, ViewToggle, type SegmentOption } from "@/components/ui";
import type { WeeklySummary } from "@/lib/api/types";
import { explainWeekStat, type WeekStatKey } from "@/lib/load/explain";
import { formatAu, formatSessionCount } from "@/lib/load/format";
import { useRecompute, useRegionHistory, useWeeklyLoad, type RegionHistory } from "@/lib/load/hooks";
import { biggestChanges, hasPreviousWeek, rankRegions, regionValueOf, type RegionValue } from "@/lib/load/regionValues";
import { regionShortName } from "@/lib/load/regions";
import { useViewMode } from "@/lib/load/useViewMode";
import { useWeekStart } from "@/lib/load/useWeekStart";
import { dayMonthShort, dayShort, weekdayLong, weekdayShort } from "@/lib/load/week";
import { regionHref, weekAsideLabel } from "@/lib/load/weekLabel";
import { ServesCard } from "@/components/tennis/ServesCard";
import { SurfaceAdjustedNote } from "@/components/tennis/SurfaceAdjustedNote";
import { BiggestChanges } from "./BiggestChanges";
import { AboutEstimates } from "./AboutEstimates";
import { ExplainPanel } from "./ExplainPanel";
import { Heatmap, type HeatmapColumn, type HeatmapRow } from "./Heatmap";
import { NarrativeCard } from "./NarrativeCard";
import { MoreFromYourData } from "@/components/insights/MoreFromYourData";
import { OverallLoadCard } from "./OverallLoadCard";
import { StaleNotice } from "./StaleNotice";
import { WeekSelector } from "./WeekSelector";
import { WeekSessionsList } from "./WeekSessionsList";
import { WeekStrip } from "./WeekStrip";
import { WeekSummary } from "./WeekSummary";

const PANEL_ID = "trends-panel";

/** The heatmap's period (docs/DESIGN.md section 6): the shown week by day, or the four weeks ending with it. */
export type TrendsPeriod = "week" | "4weeks";

export const PERIOD_OPTIONS: ReadonlyArray<SegmentOption<TrendsPeriod>> = [
  { value: "week", label: "Week" },
  { value: "4weeks", label: "4 weeks" },
];

export const HEATMAP_HEADING = "Estimated exposure by region";
export const HISTORY_LOADING_NOTICE = "Fetching the earlier weeks\u2026";

/** Rows = the 16 regions sorted by this week's total, columns = Mon..Sun of `week.days`. */
export function weekHeatmap(week: WeeklySummary, ranked: RegionValue[]): { rows: HeatmapRow[]; columns: HeatmapColumn[] } {
  const columns = week.days.map((day) => ({ key: day.date, label: weekdayShort(day.date), name: weekdayLong(day.date) }));
  const rows = ranked.map((row) => ({
    id: row.id,
    name: row.name,
    shortName: regionShortName(row.id),
    values: week.days.map((day, index) => row.region.by_day.find((entry) => entry.date === day.date)?.total ?? row.region.by_day[index]?.total ?? 0),
  }));
  return { rows, columns };
}

/** Rows = the same regions, columns = the four weeks (oldest first); a week that did not load is null. */
export function fourWeekHeatmap(history: RegionHistory, ranked: RegionValue[]): { rows: HeatmapRow[]; columns: HeatmapColumn[] } {
  const columns = history.weeks.map((slot) => ({
    key: slot.start,
    label: dayMonthShort(slot.start),
    name: `week of ${dayShort(slot.start)}`,
  }));
  const rows = ranked.map((row) => ({
    id: row.id,
    name: row.name,
    shortName: regionShortName(row.id),
    values: history.weeks.map((slot) =>
      slot.data ? regionValueOf(slot.data.regions.find((region) => region.region_id === row.id), null) : null,
    ),
  }));
  return { rows, columns };
}

/** The one-line notice under the 4-weeks grid: loading, or how many weeks failed. */
export function describeHistoryNotice(history: RegionHistory): string | null {
  if (history.weeks.length === 0 || history.loading) return HISTORY_LOADING_NOTICE;
  if (history.failed > 0) return `${String(history.failed)} of the 4 weeks couldn't be fetched.`;
  return null;
}

/**
 * /trends (docs/DESIGN.md section 6): the week's overall load with its change vs last week,
 * the heatmap (this week by day, or the four weeks ending with it), the biggest regional
 * changes, and under "Detailed" the former Week screen (day strip, sessions, comparisons,
 * monotony and strain, rolling averages, sport mix).
 */
export function TrendsScreen() {
  const start = useWeekStart();
  const week = useWeeklyLoad(start);
  const { data, loading, error, reload } = week;
  const [mode, setMode] = useViewMode("trends");
  const [period, setPeriod] = useState<TrendsPeriod>("week");
  // The two older weeks are only requested while the 4-weeks grid is shown.
  const history = useRegionHistory(period === "4weeks" ? start : null, { current: week });
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [explainStat, setExplainStat] = useState<WeekStatKey | null>(null);
  const { recomputing, error: recomputeError, recompute } = useRecompute(reload);

  const day = data?.days.find((candidate) => candidate.date === selectedDay) ?? null;
  const hadPrevious = data ? hasPreviousWeek(data) : false;
  const ranked = data ? rankRegions(data.regions, { hadPrevious, start: data.start }) : [];
  const hrefFor = (regionId: string) => regionHref(start, regionId);
  const grid = data ? (period === "week" ? weekHeatmap(data, ranked) : fourWeekHeatmap(history, ranked)) : null;
  const historyNotice = period === "4weeks" ? describeHistoryNotice(history) : null;

  return (
    <div data-wide className="flex flex-col gap-4 lg:gap-6">
      <PageTitle aside={start ? weekAsideLabel(start) : undefined}>Trends</PageTitle>
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between lg:gap-6">
        {start ? (
          <div className="lg:w-[26rem]">
            <WeekSelector start={start} basePath="/trends" />
          </div>
        ) : null}
        <div className="grid grid-cols-2 gap-2 lg:w-[26rem]">
          <ViewToggle mode={mode} onChange={setMode} panelId={PANEL_ID} />
          <SegmentedControl options={PERIOD_OPTIONS} value={period} onChange={setPeriod} label="Period" />
        </div>
      </div>

      {loading || start === null ? (
        <SkeletonGroup label="Fetching this week" className="gap-4">
          <span aria-hidden="true" className="flex flex-col gap-2 rounded-card bg-surface p-4 shadow-card">
            <Skeleton className="mb-2 h-4 w-48" />
            {Array.from({ length: 8 }, (_, row) => (
              <Skeleton key={row} className="h-6 w-full" />
            ))}
          </span>
          <SkeletonCard lines={3} />
        </SkeletonGroup>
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
        /*
          One column below 1024px (overall load, heatmap, changes, serves, ...). From 1024px the
          heatmap spans the full width first and the cards sit three across under it.
        */
        <div
          id={PANEL_ID}
          role="tabpanel"
          aria-label={mode === "simple" ? "Simple view" : "Detailed view"}
          className="flex flex-col gap-4 lg:grid lg:grid-cols-3 lg:items-start lg:gap-6"
        >
          <div className="empty:hidden lg:order-first lg:col-span-3">
          <StaleNotice
            count={data.stale_estimates}
            onRecompute={recompute}
            recomputing={recomputing}
            error={recomputeError}
          />
          </div>

          <OverallLoadCard week={data} onExplain={() => setExplainStat("total")} />

          {grid ? (
            <div className="lg:-order-1 lg:col-span-3">
            <Heatmap
              rows={grid.rows}
              columns={grid.columns}
              heading={HEATMAP_HEADING}
              confidence={data.confidence}
              source={data.source}
              caption={
                period === "week"
                  ? "Estimated exposure by region and day this week, in AU"
                  : "Estimated exposure by region over the four weeks ending with this one, in AU"
              }
              notice={
                historyNotice ? (
                  <div className="flex flex-wrap items-center gap-2" role="status">
                    <span>{historyNotice}</span>
                    {history.failed > 0 && !history.loading ? (
                      <Button variant="ghost" className="px-2 text-sm" onClick={history.retry}>
                        Try again
                      </Button>
                    ) : null}
                  </div>
                ) : null
              }
            />
            </div>
          ) : null}

          {/* Engine 0.3.1: some of this week's regional estimate includes a surface multiplier. */}
          <SurfaceAdjustedNote adjusted={data.surface_adjusted} className="px-1 lg:-order-1 lg:col-span-3" />

          <BiggestChanges rows={biggestChanges(ranked)} hadPrevious={hadPrevious} hrefFor={hrefFor} />

          <ServesCard serves={data.serves} />

          {mode === "detailed" ? (
            <div className="flex flex-col gap-4 lg:col-span-3 lg:grid lg:grid-cols-2 lg:items-start lg:gap-6">
              {start ? (
                <div className="lg:col-span-2">
                  <NarrativeCard key={start} start={start} sessions={data.sessions} />
                </div>
              ) : null}

              <section aria-labelledby="week-days-heading" className="flex flex-col gap-2">
                <h2 id="week-days-heading" className="text-lg font-bold">
                  Day by day
                </h2>
                <WeekStrip days={data.days} selectedDate={day?.date ?? null} onSelect={setSelectedDay} />
                {day ? (
                  <p role="status" className="rounded-card bg-surface px-3 py-2 text-sm shadow-card">
                    {day.logged ? (
                      <>
                        <span className="font-semibold">{dayShort(day.date)}</span>: {formatAu(day.session_rpe_load)}{" "}
                        estimated · {formatSessionCount(day.sessions)}
                      </>
                    ) : (
                      <>
                        <span className="font-semibold">{dayShort(day.date)}</span>: nothing logged.{" "}
                        <Link href="/today#log" className="font-semibold text-primary underline-offset-2 hover:underline">
                          Log a session
                        </Link>
                      </>
                    )}
                  </p>
                ) : null}
              </section>

              <WeekSessionsList sessions={data.sessions} />

              <div className="lg:col-span-2">
                <WeekSummary week={data} onExplain={setExplainStat} showTotal={false} />
              </div>
            </div>
          ) : null}

          <div className="lg:col-span-3">
            <MoreFromYourData />
          </div>

          <AboutEstimates kbVersion={data.kb_version} engineVersion={data.engine_version} className="lg:col-span-3" />

          <ExplainPanel
            open={explainStat !== null}
            content={explainStat ? explainWeekStat(data, explainStat) : null}
            onClose={() => setExplainStat(null)}
          />
        </div>
      ) : null}
    </div>
  );
}
