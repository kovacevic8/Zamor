import { ConfidenceDots, SourceBadge } from "@/components/ui";
import { cn } from "@/lib/cn";
import { DAY_LABELS, EXAMPLE_SHORT_NAMES, exampleWeek, formatExampleNumber } from "@/lib/demo";
import { HEATMAP_CONFIDENCE_NOTE } from "@/components/load/Heatmap";
import { LOAD_LEVELS, LOAD_LEVEL_CLASSES, LOAD_LEVEL_SHORT_LABELS, loadLevel } from "@/lib/load/levels";
import { rankRegions } from "@/lib/load/regionValues";
import { isBodyRegionId } from "@/lib/load/regions";
import { VISUAL_COPY } from "./copy";
import { PhoneFrame, ScreenHeader } from "./PhoneFrame";

/** The 16 regions largest first, each row the region's `by_day` totals (engine 0.2.3). */
const ROWS = rankRegions(exampleWeek.regions).map((row) => ({
  regionId: row.id,
  shortName: isBodyRegionId(row.id) ? EXAMPLE_SHORT_NAMES[row.id] : row.name,
  values: row.region.by_day.map((day) => day.total),
}));
const MAX_CELL = Math.max(0, ...ROWS.flatMap((row) => row.values));

/**
 * Static markup of the Trends heatmap (docs/DESIGN.md section 6): rows are the 16 regions
 * sorted by weekly total, columns Mon-Sun from `RegionSummary.by_day`, each cell coloured by
 * its level relative to the largest cell and printing its number, so colour is never the only
 * signal.
 */
export function HeatmapVisual() {
  const { heatmap } = VISUAL_COPY;
  return (
    <PhoneFrame label={VISUAL_COPY.frames.heatmap}>
      <ScreenHeader title={heatmap.title} aside={heatmap.segment} />
      <table className="w-full border-separate border-spacing-0.5 text-[10px] tabular-nums">
        <caption className="sr-only">Estimated exposure by region and day, in AU</caption>
        <thead>
          <tr>
            <th scope="col" className="pr-1 text-left font-semibold text-muted">
              Region
            </th>
            {DAY_LABELS.map((day) => (
              <th key={day} scope="col" className="font-semibold text-muted">
                {day}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ROWS.map((row) => (
            <tr key={row.regionId}>
              <th scope="row" className="pr-1 text-left font-semibold whitespace-nowrap">
                {row.shortName}
              </th>
              {row.values.map((value, index) => {
                const level = loadLevel(value, MAX_CELL);
                return (
                  <td
                    key={DAY_LABELS[index]}
                    className={cn("h-5 rounded-[4px] text-center", LOAD_LEVEL_CLASSES[level])}
                    data-level={level}
                  >
                    {formatExampleNumber(value)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-3 flex flex-col gap-1 text-[10px] text-muted">
        <ul className="flex flex-wrap gap-x-2 gap-y-1" aria-label="Load levels">
          {LOAD_LEVELS.map((level) => (
            <li key={level} className="inline-flex items-center gap-1">
              <span aria-hidden="true" className={cn("inline-block h-2.5 w-2.5 rounded-sm", LOAD_LEVEL_CLASSES[level])} />
              <span>{LOAD_LEVEL_SHORT_LABELS[level]}</span>
            </li>
          ))}
        </ul>
        <p>{heatmap.legend}</p>
        <p className="flex flex-wrap items-center gap-1.5" data-testid="heatmap-confidence">
          <span>{HEATMAP_CONFIDENCE_NOTE}:</span>
          <ConfidenceDots value={exampleWeek.confidence} />
          {exampleWeek.source ? <SourceBadge source={exampleWeek.source} /> : null}
        </p>
      </div>
    </PhoneFrame>
  );
}
