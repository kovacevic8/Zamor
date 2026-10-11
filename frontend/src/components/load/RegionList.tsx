import { cn } from "@/lib/cn";
import { formatDeltaVs4WeekAverage, formatDeltaVsLastWeek } from "@/lib/load/format";
import { rankRegions, type RegionValue } from "@/lib/load/regionValues";
import { WHOLE_BODY_ID } from "@/lib/load/regions";
import type { RegionSummary } from "@/lib/api/types";
import { SurfaceAdjustedNote } from "@/components/tennis/SurfaceAdjustedNote";
import { CompactLoadValue } from "./LoadStat";

type RegionListProps = {
  regions: RegionSummary[];
  selectedRegion: string | null;
  onSelect: (regionId: string) => void;
  /**
   * Whether the previous week was logged (`hasPreviousWeek`), so a region without a delta reads
   * "no estimate last week"; defaults to "some region has a delta".
   */
  hadPrevious?: boolean;
  /** Show one load type instead of the totals. */
  loadType?: string | null;
  /** The week's start, for the placeholders of regions the engine produced nothing for. */
  weekStart?: string | null;
};

export const NO_PREVIOUS_ESTIMATE = "no estimate last week";

/** Regions with an estimate this week, largest first; the whole-body stat is shown elsewhere. */
export function sortedRegions(regions: RegionSummary[]): RegionSummary[] {
  return regions
    .filter((region) => region.region_id !== WHOLE_BODY_ID)
    .sort((a, b) => b.total - a.total || a.region_id.localeCompare(b.region_id));
}

/**
 * Engine 0.3.0 lists a region that had load last week and none this week with `total: 0` and a
 * change of -100% (docs/LOAD_MODEL.md section 6.9). Its rows say so in neutral words
 * ("down from last week, no logged load this week"), never "recovered" or "rested".
 */
export const DROPPED_TO_ZERO = "down from last week, no logged load this week";
/** The same under a load-type filter (engine 0.3.2): the region may still have other load types. */
export const DROPPED_TO_ZERO_LOAD_TYPE = "down from last week, none of this load type this week";

/** A region (or, under a filter, one of its load types) with nothing this week and some last week. */
export function droppedToZero(row: Pick<RegionValue, "value" | "deltaPct">): boolean {
  return row.value === 0 && row.deltaPct !== null && row.deltaPct < 0;
}

/**
 * The delta line of one row: a neutral "+40% vs last week", or why there is none. Under a
 * load-type filter the change is that load type's; a null change there is simply left out.
 */
export function describeRowDelta(row: RegionValue): string | null {
  if (droppedToZero(row)) return row.loadType ? DROPPED_TO_ZERO_LOAD_TYPE : DROPPED_TO_ZERO;
  const text = formatDeltaVsLastWeek(row.deltaPct);
  if (text) return text;
  if (row.hadPrevious && row.value > 0) return NO_PREVIOUS_ESTIMATE;
  return null;
}

/** The second line (engine 0.2.4): "about 20% above your average of the last 4 weeks", or null without a baseline. */
export function describeRowFourWeek(row: RegionValue): string | null {
  // A region that dropped to zero reads "about 100% below ..." here, which repeats the first line.
  if (droppedToZero(row)) return null;
  return formatDeltaVs4WeekAverage(row.fourWeekPct);
}

/**
 * "All 16 regions" (docs/DESIGN.md section 5): every mapped region, largest first, each row a
 * 56px button with the name, a bar relative to the largest region, the compact estimate with
 * confidence dots and the change vs last week in the neutral text colour; a region total that
 * includes a surface multiplier (engine 0.3.1) says so in a small neutral line.
 */
export function RegionList({
  regions,
  selectedRegion,
  onSelect,
  hadPrevious,
  loadType = null,
  weekStart = null,
}: RegionListProps) {
  const ranked = rankRegions(regions, { hadPrevious, loadType, start: weekStart });
  const max = Math.max(0, ...ranked.map((row) => row.value));
  const anyValue = max > 0;

  return (
    <div className="flex flex-col gap-2">
      {!anyValue ? (
        <p className="text-sm text-muted">No matched activities this week, so no region estimates yet.</p>
      ) : null}
      <ol className="flex flex-col gap-1" aria-label="Regions by estimated exposure">
        {ranked.map((row) => {
          const selected = row.id === selectedRegion;
          const width = max > 0 ? Math.round((row.value / max) * 100) : 0;
          const delta = describeRowDelta(row);
          const fourWeek = describeRowFourWeek(row);
          return (
            <li key={row.id}>
              <button
                type="button"
                aria-pressed={selected}
                onClick={() => onSelect(row.id)}
                data-region-row={row.id}
                className={cn(
                  "flex min-h-14 w-full items-center justify-between gap-3 rounded-card px-3 py-2 text-left",
                  selected ? "bg-primary-soft" : "bg-surface shadow-card hover:bg-surface-muted",
                )}
              >
                <span className="flex min-w-0 flex-1 flex-col gap-1.5">
                  <span className="truncate text-sm font-semibold">{row.name}</span>
                  <span className="h-1.5 w-full overflow-hidden rounded-full bg-surface-muted" aria-hidden="true">
                    <span className="block h-full rounded-full bg-primary" style={{ width: `${String(width)}%` }} />
                  </span>
                  {delta ? <span className="text-xs text-muted">{delta}</span> : null}
                  {fourWeek ? (
                    <span className="text-xs text-muted" data-testid="region-four-week">
                      {fourWeek}
                    </span>
                  ) : null}
                  {/* The flag is per region total, so it is left out under a load-type filter. */}
                  {loadType === null ? <SurfaceAdjustedNote adjusted={row.region.surface_adjusted} /> : null}
                </span>
                <CompactLoadValue value={row.value} confidence={row.region.confidence} className="shrink-0" />
              </button>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
