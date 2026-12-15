import { cn } from "@/lib/cn";
import { rankRegions } from "@/lib/load/regionValues";
import { WHOLE_BODY_ID } from "@/lib/load/regions";
import type { RegionSummary, RegionalReference, Source } from "@/lib/api/types";
import { formatShare } from "@/lib/load/reference";
import { METHODS } from "@/lib/load/method";
import { LoadInfo } from "./LoadInfo";
import { CompactLoadValue } from "./LoadStat";

type RegionListProps = {
  /** The week's `source`, shown in each value's info control (regions carry no source of their own). */
  source?: Source | null;
  regions: RegionSummary[];
  selectedRegion: string | null;
  onSelect: (regionId: string) => void;
  /** Show one load type instead of the totals. */
  loadType?: string | null;
  /** The week's start, for the placeholders of regions the engine produced nothing for. */
  weekStart?: string | null;
  /**
   * What the region estimates rest on, said once above the rows ("From expert-set weights · 3
   * of 4 activities matched", `describeRegionBasis`), in place of confidence dots on every row.
   */
  basis?: string;
  /** `WeeklySummary.regional_reference`: what each row's bar and percentage are compared with. */
  reference?: RegionalReference | null;
};

/** Regions with an estimate this week, largest first; the whole-body stat is shown elsewhere. */
export function sortedRegions(regions: RegionSummary[]): RegionSummary[] {
  return regions
    .filter((region) => region.region_id !== WHOLE_BODY_ID)
    .sort((a, b) => b.total - a.total || a.region_id.localeCompare(b.region_id));
}

/**
 * "All 21 regions" (docs/DESIGN.md section 5): every mapped region, largest first, each row a
 * 56px button with the name, a bar and a percentage (its share of the athlete's reference,
 * `lib/load/reference.ts`; never an AU figure). No change vs last week or vs the 4-week average
 * is printed for a region, and no surface-adjustment note (medical-biomechanics review 4.2,
 * 2026-12-04): a percentage change of an unvalidated estimate invites a reading the app
 * disclaims. From the `lg` width the rows sit in two columns, the larger half on the left. What
 * the estimates rest on is said once for the group, above the rows.
 */
export function RegionList({
  regions,
  selectedRegion,
  onSelect,
  loadType = null,
  weekStart = null,
  source = null,
  basis,
  reference = null,
}: RegionListProps) {
  const ranked = rankRegions(regions, { loadType, start: weekStart, reference });
  const max = Math.max(0, ...ranked.map((row) => row.value));
  const anyValue = max > 0;

  return (
    <div className="flex flex-col gap-2">
      {!anyValue ? (
        <p className="text-sm text-muted">No region estimates yet.</p>
      ) : null}
      {basis ? (
        <p className="text-[13px] leading-[18px] text-muted" data-testid="region-group-basis">
          {basis}
        </p>
      ) : null}
      {/* Wide screens: two columns side by side, read down the left one first (owner 2026-12-04). */}
      <ol
        className="flex flex-col gap-1 lg:grid lg:grid-flow-col lg:grid-cols-2 lg:items-start lg:gap-x-6"
        style={{ gridTemplateRows: `repeat(${String(Math.ceil(ranked.length / 2))}, auto)` }}
        aria-label="Regions by exposure"
      >
        {ranked.map((row) => {
          const selected = row.id === selectedRegion;
          // The bar is the share of the athlete's reference, like the percentage beside it.
          const width = Math.round(Math.min(1, row.share) * 100);
          return (
            <li
              key={row.id}
              className={cn("flex flex-wrap items-center rounded-card pr-1", selected ? "bg-primary-soft" : "bg-surface shadow-card")}
              data-load-info-scope=""
            >
              <button
                type="button"
                aria-pressed={selected}
                onClick={() => onSelect(row.id)}
                data-region-row={row.id}
                className="flex min-h-14 min-w-0 flex-1 items-center justify-between gap-3 rounded-card px-3 py-2 text-left hover:bg-surface-muted"
              >
                <span className="flex min-w-0 flex-1 flex-col gap-1.5">
                  <span className="truncate text-sm font-semibold">{row.name}</span>
                  <span className="h-1.5 w-full overflow-hidden rounded-full bg-surface-muted" aria-hidden="true">
                    <span className="block h-full rounded-full bg-primary" style={{ width: `${String(width)}%` }} />
                  </span>
                </span>
                <CompactLoadValue value={row.value} display={formatShare(row.share)} confidence={row.region.confidence} className="min-w-[5.5rem] shrink-0" />
              </button>
              <LoadInfo name={row.name} method={METHODS.region} confidence={row.region.confidence} basis={basis} source={source ?? null} panelClassName="m-2 mt-0" />
            </li>
          );
        })}
      </ol>
    </div>
  );
}
