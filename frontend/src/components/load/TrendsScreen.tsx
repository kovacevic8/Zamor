"use client";

import Link from "next/link";
import { useState } from "react";
import { useAthleteCapabilities } from "@/components/layout/AthleteProvider";
import { Button, ErrorMessage, ScreenHead, SegmentedControl, Spinner, type SegmentOption } from "@/components/ui";
import type { WeeklySummary } from "@/lib/api/types";
import { explainWeekStat, type WeekStatKey } from "@/lib/load/explain";
import { formatAu, formatSessionCount } from "@/lib/load/format";
import { useRegionHistory, useWeeklyLoad, type RegionHistory } from "@/lib/load/hooks";
import { rankRegions, regionValueOf, type RegionValue } from "@/lib/load/regionValues";
import { regionShortName } from "@/lib/load/regions";
import { useViewMode } from "@/lib/load/useViewMode";
import { useWeekStart } from "@/lib/load/useWeekStart";
import { dayMonthShort, dayShort, isCurrentWeek, weekdayLong, weekdayShort } from "@/lib/load/week";
import { weekAsideLabel } from "@/lib/load/weekLabel";
import { ServesCard } from "@/components/tennis/ServesCard";
import { ExplainPanel } from "./ExplainPanel";
import { Heatmap, type HeatmapColumn, type HeatmapRow } from "./Heatmap";
import { scaleOf } from "@/lib/load/reference";
import { muscleWeek } from "@/lib/load/muscleView";
import { WeekBreakdown } from "./WeekBreakdown";
import { describeRegionBasis, weekActivityCounts, weekAiEstimated } from "@/lib/load/basis";
import { NarrativeCard } from "./NarrativeCard";
import { RestDayControls } from "./RestDayControls";
import { dayStateOf, dayStateWords } from "@/lib/load/coverage";
import { MoreFromYourData } from "@/components/insights/MoreFromYourData";
import { OverallLoadCard } from "./OverallLoadCard";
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

export const HEATMAP_HEADING = "Muscle groups, estimated";
export const WEEK_GRID_CAPTION = "Estimated muscle-group involvement by day this week, as a level against your highest group day";
export const FOUR_WEEK_GRID_CAPTION = "Estimated muscle-group involvement over the four weeks ending with this one, as a level against your highest group week";

/** Under the grid when the shown week has no session: the grid is then all zeros. */
export const EMPTY_GRID_NOTE = "No sessions this week.";
export const HISTORY_LOADING_NOTICE = "Fetching the earlier weeks\u2026";

/**
 * Rows = the 21 regions sorted by this week's total, columns = Mon..Sun of `week.days`. A day
 * without a session (rest day, not logged, still to come) says so on its column, so its cells
 * print that mark instead of a "0" that would read as a trained day with no load.
 */
export function weekHeatmap(week: WeeklySummary, ranked: RegionValue[]): { rows: HeatmapRow[]; columns: HeatmapColumn[] } {
  const columns = week.days.map((day) => {
    const state = dayStateOf(day);
    return { key: day.date, label: weekdayShort(day.date), name: weekdayLong(day.date), ...(state && state !== "logged" ? { state } : {}) };
  });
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
      // Each week's muscle view, like the shown week's: never the all-types totals.
      slot.data ? regionValueOf(muscleWeek(slot.data).regions.find((region) => region.region_id === row.id), null) : null,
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
 * the heatmap (this week by day, or the four weeks ending with it, level shades only), and under
 * "Detailed" the former Week screen (day strip, sessions, comparisons,
 * rolling averages, sport mix). While the shown week is the current one, nothing is compared
 * with a full week (docs/research/app-data-audit.md B2). The rule-set versions are in "How was
 * this calculated?".
 */
export function TrendsScreen() {
  const start = useWeekStart();
  const capabilities = useAthleteCapabilities();
  const week = useWeeklyLoad(start);
  const { data, loading, error, reload } = week;
  const [mode, setMode] = useViewMode("trends");
  const [period, setPeriod] = useState<TrendsPeriod>("week");
  // The two older weeks are only requested while the 4-weeks grid is shown.
  const history = useRegionHistory(period === "4weeks" ? start : null, { current: week });
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [explainStat, setExplainStat] = useState<WeekStatKey | null>(null);

  const day = data?.days.find((candidate) => candidate.date === selectedDay) ?? null;
  // A part-week is not compared with full weeks: no change line for the serves.
  const inProgress = data ? isCurrentWeek(data.start) : false;
  // The heat map reads the muscle view (muscular estimate only), on its own reference.
  const muscles = muscleWeek(data);
  const ranked = data ? rankRegions(muscles.regions, { start: data.start, reference: muscles.reference }) : [];
  const scale = data ? scaleOf(muscles.regions, muscles.reference) : null;
  const counts = data ? weekActivityCounts(data.sessions) : null;
  const aiEstimated = data ? weekAiEstimated(data.sessions) : 0;
  const regionBasis = describeRegionBasis(counts?.matched, counts?.total, aiEstimated);
  const grid = data ? (period === "week" ? weekHeatmap(data, ranked) : fourWeekHeatmap(history, ranked)) : null;
  const historyNotice = period === "4weeks" ? describeHistoryNotice(history) : null;

  return (
    <div className="app-wide flex flex-col gap-4 lg:gap-7" data-view={mode}>
      {/* The title, then Simple / Detailed as the first control of the page (docs/DESIGN.md 16.18); the week and the period come after it. */}
      <ScreenHead aside={start ? weekAsideLabel(start) : undefined} mode={mode} onModeChange={setMode} panelId={PANEL_ID}>
        Trends
      </ScreenHead>
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between lg:gap-10" data-testid="trends-controls">
        {start ? (
          <div className="lg:w-[440px] lg:shrink-0">
            <WeekSelector start={start} basePath="/trends" />
          </div>
        ) : null}
        <SegmentedControl options={PERIOD_OPTIONS} value={period} onChange={setPeriod} label="Period" />
      </div>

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
        <div id={PANEL_ID} role="tabpanel" aria-label={mode === "simple" ? "Simple view" : "Detailed view"} className="app-bento">
          {/* The "older rule set" notice and Recompute are on Today only (owner 2026-12-04: one place). */}
          <div className="app-span-5 app-stretch [&>*]:h-full">
            <OverallLoadCard week={data} onExplain={() => setExplainStat("total")} />
          </div>

          {grid ? (
            <div className="app-span-7 app-stretch [&>*]:h-full">
            <Heatmap
              rows={grid.rows}
              columns={grid.columns}
              heading={HEATMAP_HEADING}
              confidence={data.confidence}
              source={data.source}
              basis={regionBasis}
              reference={scale ? (period === "week" ? scale.regionDay : scale.region) : undefined}
              caption={period === "week" ? WEEK_GRID_CAPTION : FOUR_WEEK_GRID_CAPTION}
              notice={
                data.sessions.length === 0 && !historyNotice ? (
                  <p className="text-muted" data-testid="heatmap-empty">
                    {EMPTY_GRID_NOTE}
                  </p>
                ) : historyNotice ? (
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

          {/*
            Region percentage changes ("Biggest changes") and the surface-adjustment note are not
            shown (medical-biomechanics review 4.2, 2026-12-04).
          */}

          {/* Phase 7: the weekly serve count is a tennis measure (`serve_counts` capability). */}
          {capabilities.serve_counts ? (
            <div className="app-span-6 empty:hidden">
              <ServesCard serves={data.serves} inProgress={inProgress} baselineWeeks={data.four_week_logged_weeks} tennis={data.tennis ?? null} />
            </div>
          ) : null}

          {/* Simple: the rest-day control on its own (in Detailed it sits under "Day by day"); review 2.1. */}
          {mode === "simple" ? (
            <div className="app-span-6 empty:hidden" data-testid="trends-rest-days">
              <RestDayControls week={data} onChanged={reload} />
            </div>
          ) : null}

          {mode === "detailed" ? (
            <>
              {start ? <NarrativeCard key={start} start={start} sessions={data.sessions} /> : null}

              <section aria-labelledby="week-days-heading" className="app-span-6 flex flex-col gap-2">
                <h2 id="week-days-heading" className="text-lg font-bold">
                  Day by day
                </h2>
                <WeekStrip days={data.days} selectedDate={day?.date ?? null} onSelect={setSelectedDay} source={data.source ?? null} />
                {day ? (
                  <p role="status" className="rounded-card bg-surface px-3 py-2 text-sm shadow-card">
                    {day.logged ? (
                      <>
                        <span className="font-semibold">{dayShort(day.date)}</span>: {formatAu(day.session_rpe_load)} ·{" "}
                        {formatSessionCount(day.sessions)}
                      </>
                    ) : (
                      <>
                        <span className="font-semibold">{dayShort(day.date)}</span>: {dayStateWords(day)}.{" "}
                        {day.state === "upcoming" ? null : (
                          <Link href="/today#log" className="font-semibold text-primary underline-offset-2 hover:underline">
                            Log a session
                          </Link>
                        )}
                      </>
                    )}
                  </p>
                ) : null}
                <RestDayControls week={data} onChanged={reload} />
              </section>

              <div className="app-span-6 empty:hidden">
                <WeekSessionsList sessions={data.sessions} />
              </div>

              <WeekSummary week={data} onExplain={setExplainStat} showTotal={false} />

              {/* By session type, hard and rest days, strength as logged: own view only. */}
              <div className="app-span-6 empty:hidden">
                <WeekBreakdown week={data} idPrefix="trends" />
              </div>
            </>
          ) : null}

          <MoreFromYourData />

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
