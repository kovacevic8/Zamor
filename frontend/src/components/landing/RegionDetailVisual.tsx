import { LevelPill } from "@/components/load/LevelPill";
import { LoadStat } from "@/components/load/LoadStat";
import {
  EXAMPLE_FEATURED_REGION,
  EXAMPLE_LABEL,
  EXAMPLE_SOURCE,
  exampleDeltaPct,
  exampleRegion,
  exampleWeek,
  formatExampleAu,
  formatExampleDelta,
  formatExamplePct,
  previousWeek,
} from "@/lib/demo";
import { formatSessionCount } from "@/lib/load/format";
import { loadLevel } from "@/lib/load/levels";
import { loadTypeLabel } from "@/lib/load/regions";
import { VISUAL_COPY } from "./copy";
import { PhoneFrame } from "./PhoneFrame";

const REGION = exampleRegion(EXAMPLE_FEATURED_REGION);
const PREVIOUS = exampleRegion(EXAMPLE_FEATURED_REGION, previousWeek);
const MAX_REGION = Math.max(1, ...exampleWeek.regions.filter((r) => r.region_id !== "whole_body").map((r) => r.total));
const LEVEL = loadLevel(REGION.total, MAX_REGION);
const DELTA = formatExampleDelta(exampleDeltaPct(REGION.total, PREVIOUS.total));
const BY_TYPE = Object.entries(REGION.by_load_type).sort(([, a], [, b]) => b - a);
const MAX_TYPE = Math.max(1, ...BY_TYPE.map(([, value]) => value));
/** Contributor segments as opacities of the primary colour; the legend prints the numbers. */
const SEGMENT_OPACITY = [1, 0.75, 0.5, 0.3];

/**
 * Static markup of the region detail (docs/DESIGN.md section 5) for the shoulder: level pill,
 * the big number as a `LoadStat` with confidence and source, the change vs last week, the
 * split by load type and what built it. No AI tip (section 1.5).
 */
export function RegionDetailVisual() {
  const { regionDetail } = VISUAL_COPY;
  return (
    <PhoneFrame label={VISUAL_COPY.frames.regionDetail}>
      <p className="text-xs text-muted">
        {regionDetail.eyebrow} · {EXAMPLE_LABEL}
      </p>
      <div className="mt-1 flex items-center justify-between gap-2">
        <p className="text-xl font-black italic tracking-tight">{REGION.name}</p>
        <LevelPill level={LEVEL} />
      </div>
      <LoadStat
        label={REGION.name}
        value={REGION.total}
        format={formatExampleAu}
        confidence={REGION.confidence}
        source={EXAMPLE_SOURCE}
        size="lg"
        className="mt-3"
      />
      {DELTA ? <p className="mt-2 text-sm">{DELTA}</p> : null}

      <div className="mt-3 rounded-card bg-surface p-3 shadow-card">
        <p className="text-sm font-semibold">{regionDetail.typeOfLoad}</p>
        <ul className="mt-2 flex flex-col gap-1.5">
          {BY_TYPE.map(([type, value]) => (
            <li key={type} className="flex flex-col gap-0.5 text-xs">
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-medium">{loadTypeLabel(type)}</span>
                <span className="tabular-nums">{formatExampleAu(value)}</span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-muted" aria-hidden="true">
                <div className="h-full rounded-full bg-primary" style={{ width: `${String((value / MAX_TYPE) * 100)}%` }} />
              </div>
            </li>
          ))}
        </ul>
      </div>

      <div className="mt-3 rounded-card bg-surface p-3 shadow-card">
        <p className="text-sm font-semibold">{regionDetail.whatBuiltIt}</p>
        <div className="mt-2 flex h-2.5 w-full overflow-hidden rounded-full bg-surface-muted" aria-hidden="true">
          {REGION.top_contributors.map((contributor, index) => (
            <div
              key={contributor.canonical_id}
              className="h-full bg-primary"
              style={{ width: `${String(contributor.pct)}%`, opacity: SEGMENT_OPACITY[index] ?? 0.3 }}
            />
          ))}
        </div>
        <ol className="mt-2 flex flex-col gap-1 text-xs">
          {REGION.top_contributors.map((contributor, index) => (
            <li key={contributor.canonical_id} className="flex items-center justify-between gap-2">
              <span className="flex min-w-0 items-center gap-2">
                <span
                  aria-hidden="true"
                  className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm bg-primary"
                  style={{ opacity: SEGMENT_OPACITY[index] ?? 0.3 }}
                />
                <span className="truncate font-medium">{contributor.name}</span>
              </span>
              <span className="shrink-0 tabular-nums">
                {formatExampleAu(contributor.value)} · {formatExamplePct(contributor.pct)}
              </span>
            </li>
          ))}
        </ol>
        <p className="mt-2 text-[11px] text-muted">From {formatSessionCount(REGION.sessions)} this week.</p>
      </div>
    </PhoneFrame>
  );
}
