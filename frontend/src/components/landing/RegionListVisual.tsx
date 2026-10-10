import { ConfidenceDots } from "@/components/ui";
import {
  EXAMPLE_LABEL,
  EXAMPLE_SHORT_NAMES,
  exampleWeek,
  formatExampleAu,
  formatExampleDelta,
  previousWeek,
} from "@/lib/demo";
import { ESTIMATED_LABEL } from "@/lib/load/format";
import { rankRegions } from "@/lib/load/regionValues";
import { isBodyRegionId } from "@/lib/load/regions";
import { VISUAL_COPY } from "./copy";
import { PhoneFrame, ScreenHeader } from "./PhoneFrame";

const RANKED = rankRegions(exampleWeek.regions, { previous: previousWeek.regions });
const MAX = Math.max(1, ...RANKED.map((row) => row.value));

/**
 * Static markup of the Body screen's "All 16 regions" list (docs/DESIGN.md section 5): name,
 * bar relative to the largest region, "Estimated 1,240 AU" with confidence dots, and the
 * change vs last week in neutral text.
 */
export function RegionListVisual() {
  const { regionList } = VISUAL_COPY;
  return (
    <PhoneFrame label={VISUAL_COPY.frames.regionList}>
      <ScreenHeader title={regionList.title} aside={EXAMPLE_LABEL} />
      <p className="mb-2 text-xs font-semibold tracking-wide text-muted uppercase">{regionList.listTitle}</p>
      <ol className="flex flex-col gap-1" aria-label={regionList.listTitle}>
        {RANKED.map((row) => {
          const shortName = isBodyRegionId(row.id) ? EXAMPLE_SHORT_NAMES[row.id] : row.name;
          const delta = formatExampleDelta(row.deltaPct);
          return (
            <li key={row.id} className="flex min-h-14 items-center justify-between gap-3 rounded-chip bg-surface px-2 py-1.5">
              <div className="flex min-w-0 flex-1 flex-col gap-1">
                <p className="truncate text-xs font-bold">{shortName}</p>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-muted" aria-hidden="true">
                  <div className="h-full rounded-full bg-primary" style={{ width: `${String((row.value / MAX) * 100)}%` }} />
                </div>
                {delta ? <p className="text-[10px] text-muted">{delta}</p> : null}
              </div>
              <div className="flex shrink-0 flex-col items-end gap-0.5">
                <p className="text-xs font-semibold tabular-nums">
                  <span className="text-[10px] font-medium text-muted">{ESTIMATED_LABEL} </span>
                  {formatExampleAu(row.value)}
                </p>
                <ConfidenceDots value={row.region.confidence} />
              </div>
            </li>
          );
        })}
      </ol>
    </PhoneFrame>
  );
}
