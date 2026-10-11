import { regionName } from "@/lib/load/regions";
import type { SorenessGuidance } from "@/lib/phase3/types";
import { GuidanceBox } from "./GuidanceBox";

type GuidanceListProps = {
  /** `SorenessRangeResponse.guidance_by_region`: the API's guidance per region as of today. */
  guidanceByRegion: Readonly<Record<string, SorenessGuidance>> | null | undefined;
  /** Region names from the entries (`SorenessEntry.region_name`), preferred over the local table. */
  names?: Readonly<Record<string, string>>;
  /** Only this region (the region detail); every region when omitted. */
  regionId?: string;
  /** A sentence before the boxes, only when at least one is shown (the grantee's view says whose entries these are). */
  leadIn?: string;
  className?: string;
};

/** The region ids whose guidance the API says to show, in the API's order. */
export function shownGuidanceRegions(guidanceByRegion: Readonly<Record<string, SorenessGuidance>> | null | undefined): string[] {
  return Object.entries(guidanceByRegion ?? {})
    .filter(([, guidance]) => guidance.show && guidance.message)
    .map(([regionId]) => regionId);
}

/**
 * The persistent guidance (AC3.4): one `GuidanceBox` per region where the API's
 * `guidance_by_region[region].show` is true, so the message stays reachable after the save
 * notice is gone (a reload, a back-filled entry, another device). The wording is the API's,
 * verbatim; this component adds only the region name and the reasons line.
 */
export function GuidanceList({ guidanceByRegion, names = {}, regionId, leadIn, className }: GuidanceListProps) {
  const regions = shownGuidanceRegions(guidanceByRegion).filter((id) => regionId === undefined || id === regionId);
  if (regions.length === 0 || !guidanceByRegion) return null;
  return (
    <div className={`flex flex-col gap-2 ${className ?? ""}`} data-testid="soreness-guidance">
      {leadIn ? (
        <p className="text-sm font-semibold" data-testid="guidance-lead-in">
          {leadIn}
        </p>
      ) : null}
      {regions.map((id) => {
        const guidance = guidanceByRegion[id];
        if (!guidance) return null;
        return <GuidanceBox key={id} guidance={guidance} regionName={regionName(id, names[id])} live={false} />;
      })}
    </div>
  );
}

/** `region_id -> region_name` from the entries the API returned. */
export function regionNamesOf(items: ReadonlyArray<{ region_id: string; region_name: string }>): Record<string, string> {
  const names: Record<string, string> = {};
  for (const item of items) names[item.region_id] = item.region_name;
  return names;
}
