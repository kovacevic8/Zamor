"use client";

import { useState } from "react";
import { BodyMap } from "@/components/load/BodyMap";
import { LevelPill } from "@/components/load/LevelPill";
import { ConfidenceOrUnknown, LoadStat } from "@/components/load/LoadStat";
import { SourceBadge } from "@/components/ui";
import {
  EXAMPLE_FEATURED_REGION,
  EXAMPLE_SOURCE,
  HERO_DECODED,
  describeExampleOverall,
  exampleWeek,
  formatExampleAu,
  formatExampleDelta,
  previousWeek,
} from "@/lib/demo";
import { ESTIMATED_LABEL } from "@/lib/load/format";
import { rankRegions, type RegionValue } from "@/lib/load/regionValues";
import { useHydrated } from "@/lib/useHydrated";
import { VISUAL_COPY } from "./copy";
import { PhoneFrame, ScreenHeader } from "./PhoneFrame";

const RANKED = rankRegions(exampleWeek.regions, { previous: previousWeek.regions });

function rowFor(regionId: string): RegionValue {
  const row = RANKED.find((candidate) => candidate.id === regionId);
  if (!row) throw new Error(`No example region ${regionId}`);
  return row;
}

/**
 * Keeps the frame's height while the real map waits for hydration: the body map formats its
 * numbers for the device locale, so it is only rendered in the browser (`useHydrated`, the
 * same rule as the app screens).
 */
function MapPlaceholder() {
  return (
    <div aria-hidden="true" className="flex flex-col gap-3">
      <div className="aspect-[360/366] w-full rounded-card bg-surface" />
      <div className="h-2 w-full rounded-full bg-surface-muted" />
      <div className="h-24 w-full rounded-card bg-surface" />
    </div>
  );
}

/** The hero's first floating card: the selected region's estimate, level and change (section 8.2). */
function RegionCard({ row }: { row: RegionValue }) {
  const delta = formatExampleDelta(row.deltaPct);
  return (
    <div
      data-testid="hero-load"
      className="flex flex-col gap-2 rounded-card bg-surface p-4 shadow-float"
      aria-live="polite"
    >
      <p className="text-xs font-bold tracking-wider text-muted uppercase">{row.name}</p>
      <p className="text-2xl font-black tabular-nums">
        <span className="text-sm font-semibold text-muted">{ESTIMATED_LABEL} </span>
        {formatExampleAu(row.value)}
      </p>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        <LevelPill level={row.level} />
        {delta ? <span>{delta}</span> : null}
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        <ConfidenceOrUnknown value={row.region.confidence} />
        <SourceBadge source={EXAMPLE_SOURCE} />
      </div>
    </div>
  );
}

/** The hero's second floating card, verbatim from the design. */
function DecodedCard() {
  return (
    <div className="flex flex-col gap-1 rounded-card bg-surface p-4 shadow-float">
      <p className="text-xs font-bold tracking-wider text-muted uppercase">{HERO_DECODED.eyebrow}</p>
      <p className="text-base font-semibold">&lsquo;{HERO_DECODED.quote}&rsquo;</p>
      <p className="text-sm text-muted">{HERO_DECODED.regions}</p>
    </div>
  );
}

/**
 * The hero visual (docs/DESIGN.md section 8.2): the real body map and weekly `LoadStat` with the
 * example week inside a phone frame, and two floating cards. Tapping a region on the map moves
 * the first card to that region; it starts on the shoulder.
 */
export function HeroVisual() {
  const hydrated = useHydrated();
  const [selected, setSelected] = useState<string>(EXAMPLE_FEATURED_REGION);
  const row = rowFor(selected);
  const overall = describeExampleOverall(exampleWeek.change_vs_previous_week_pct);

  return (
    <div className="relative flex flex-col gap-4 lg:block lg:min-h-[640px]">
      <PhoneFrame label={VISUAL_COPY.frames.bodyMap} className="lg:mr-0">
        <ScreenHeader title={VISUAL_COPY.today.title} />
        <div className="flex flex-col gap-2 rounded-card bg-surface p-3 shadow-card">
          <p className="text-xs font-semibold tracking-wide text-muted uppercase">{VISUAL_COPY.today.overallLoad}</p>
          {overall ? (
            <p className="self-start rounded-full bg-accent px-3 py-1 text-sm font-bold text-accent-foreground">{overall}</p>
          ) : null}
          <LoadStat
            bare
            label={VISUAL_COPY.today.weeklyTotal}
            value={exampleWeek.total_session_rpe_load}
            format={formatExampleAu}
            confidence={exampleWeek.confidence}
            source={exampleWeek.source ?? undefined}
          />
        </div>
        <div className="mt-3">
          {hydrated ? (
            <BodyMap regions={exampleWeek.regions} selectedRegion={selected} onSelect={setSelected} />
          ) : (
            <MapPlaceholder />
          )}
        </div>
      </PhoneFrame>
      <div className="flex flex-col gap-3 lg:absolute lg:top-96 lg:left-0 lg:w-60">
        <RegionCard row={row} />
        <DecodedCard />
      </div>
    </div>
  );
}
