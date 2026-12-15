import { areaWithSide } from "@/lib/phase3/copy";
import type { AreaGuidance } from "@/lib/phase3/types";
import { GuidanceBox } from "./GuidanceBox";

type GuidanceListProps = {
  /** `SorenessRangeResponse.guidance_by_area`: the API's guidance per body area and side, as of the range's end. */
  guidanceByArea: readonly AreaGuidance[] | null | undefined;
  /** A sentence before the boxes, only when at least one is shown (the grantee's view says whose entries these are). */
  leadIn?: string;
  className?: string;
};

/** The rows whose guidance the API says to show, in the API's order (area, then side). */
export function shownGuidance(guidanceByArea: readonly AreaGuidance[] | null | undefined): AreaGuidance[] {
  return (guidanceByArea ?? []).filter((row) => row.show && row.message);
}

/**
 * The persistent guidance: one `GuidanceBox` per body area and side where the API's
 * `guidance_by_area` row says `show`, so the sentence and its reasons stay reachable after the
 * save notice is gone (a reload, a back-filled entry, another device). The wording is the API's,
 * verbatim; this component adds only the area's name and side. It is a plain list under
 * "Soreness and pain": pain is never drawn on the muscle estimate.
 */
export function GuidanceList({ guidanceByArea, leadIn, className }: GuidanceListProps) {
  const rows = shownGuidance(guidanceByArea);
  if (rows.length === 0) return null;
  return (
    <div className={`flex flex-col gap-2 ${className ?? ""}`} data-testid="soreness-guidance">
      {leadIn ? (
        <p className="text-sm font-semibold" data-testid="guidance-lead-in">
          {leadIn}
        </p>
      ) : null}
      {rows.map((row) => (
        <GuidanceBox key={`${row.area}|${row.side ?? ""}`} guidance={row} regionName={areaWithSide(row.area_name, row.side)} live={false} />
      ))}
    </div>
  );
}
