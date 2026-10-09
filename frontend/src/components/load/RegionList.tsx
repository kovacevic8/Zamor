import { cn } from "@/lib/cn";
import { formatAu, formatSessionCount } from "@/lib/load/format";
import { MAPPED_REGION_IDS, WHOLE_BODY_ID, regionName } from "@/lib/load/regions";
import type { RegionSummary } from "@/lib/load/types";
import { ConfidenceOrUnknown } from "./LoadStat";

type RegionListProps = {
  regions: RegionSummary[];
  selectedRegion: string | null;
  onSelect: (regionId: string) => void;
};

/** Regions with an estimate this week, largest first; the whole-body stat is shown elsewhere. */
export function sortedRegions(regions: RegionSummary[]): RegionSummary[] {
  return regions
    .filter((region) => region.region_id !== WHOLE_BODY_ID)
    .sort((a, b) => b.total - a.total || a.region_id.localeCompare(b.region_id));
}

export function RegionList({ regions, selectedRegion, onSelect }: RegionListProps) {
  const listed = sortedRegions(regions);
  const listedIds = new Set(listed.map((region) => region.region_id));
  const without = MAPPED_REGION_IDS.filter((id) => !listedIds.has(id)).map((id) => regionName(id));

  return (
    <div className="flex flex-col gap-2">
      {listed.length === 0 ? (
        <p className="text-sm text-muted">No matched activities this week, so no region estimates yet.</p>
      ) : (
        <ol className="flex flex-col gap-1" aria-label="Regions by estimated exposure">
          {listed.map((region) => {
            const selected = region.region_id === selectedRegion;
            const name = regionName(region.region_id, region.name);
            return (
              <li key={region.region_id}>
                <button
                  type="button"
                  aria-pressed={selected}
                  onClick={() => onSelect(region.region_id)}
                  className={cn(
                    "flex min-h-11 w-full items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left",
                    selected ? "border-primary bg-primary-soft" : "border-border bg-surface hover:bg-surface-muted",
                  )}
                >
                  <span className="flex min-w-0 flex-col">
                    <span className="truncate text-sm font-medium">{name}</span>
                    <span className="text-xs text-muted">{formatSessionCount(region.sessions)}</span>
                  </span>
                  <span className="flex shrink-0 flex-col items-end gap-1">
                    <span className="text-sm font-semibold tabular-nums">{formatAu(region.total)}</span>
                    <ConfidenceOrUnknown value={region.confidence} />
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
      )}
      {without.length > 0 ? (
        <p className="text-xs text-muted">No estimated exposure this week: {without.join(", ")}.</p>
      ) : null}
    </div>
  );
}
