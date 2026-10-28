"use client";

import { useState } from "react";
import { BodyMap } from "@/components/load/BodyMap";
import { LevelPill } from "@/components/load/LevelPill";
import { ConfidenceOrUnknown, LoadStat } from "@/components/load/LoadStat";
import { SourceBadge } from "@/components/ui";
import {
  EXAMPLE_FEATURED_REGION,
  EXAMPLE_SOURCE,
  EXAMPLE_DECODED_CARD,
  describeExampleOverall,
  exampleWeek,
  formatExampleAu,
  formatExampleDelta,
} from "@/lib/demo";
import { ESTIMATED_LABEL } from "@/lib/load/format";
import { rankRegions, type RegionValue } from "@/lib/load/regionValues";
import { useHydrated } from "@/lib/useHydrated";
import { VISUAL_COPY } from "./copy";
import { PhoneFrame, ScreenHeader } from "./PhoneFrame";

const RANKED = rankRegions(exampleWeek.regions);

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

/** The selected region's estimate, level, change, confidence and source. */
function RegionCard({ row }: { row: RegionValue }) {
  const delta = formatExampleDelta(row.deltaPct);
  return (
    <div
      data-testid="hero-load"
      className="flex flex-col gap-2 rounded-[20px] border border-border bg-background p-4"
      aria-live="polite"
    >
      <p className="site-label text-[11px] text-muted">{row.name}</p>
      <p className="text-[32px] leading-none font-light tracking-[-0.03em] tabular-nums">
        <span className="mr-1 text-sm font-normal tracking-normal text-muted">{ESTIMATED_LABEL} </span>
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

/** The example session that built most of the week, as the decode screen reads it. */
function DecodedCard() {
  return (
    <div className="flex flex-col gap-1 rounded-[20px] border border-border bg-background p-4">
      <p className="site-label text-[11px] text-muted">{EXAMPLE_DECODED_CARD.eyebrow}</p>
      <p className="text-base font-medium">&lsquo;{EXAMPLE_DECODED_CARD.quote}&rsquo;</p>
      <p className="text-sm text-muted">{EXAMPLE_DECODED_CARD.regions}</p>
    </div>
  );
}

/**
 * The interactive body map (docs/DESIGN.md section 8): the real `BodyMap` and weekly `LoadStat`
 * with the example week inside a phone frame, and beside it the selected region's card and the
 * decoded example. Tapping a region on the map moves the card to that region; it starts on the
 * shoulder.
 */
export function BodyMapDemo() {
  const hydrated = useHydrated();
  const [selected, setSelected] = useState<string>(EXAMPLE_FEATURED_REGION);
  const row = rowFor(selected);
  const overall = describeExampleOverall(exampleWeek.change_vs_previous_week_pct);

  return (
    <div className="grid items-start gap-6 md:grid-cols-[minmax(0,1fr)_320px] md:gap-8">
      <PhoneFrame label={VISUAL_COPY.frames.bodyMap} className="md:order-2">
        <ScreenHeader title={VISUAL_COPY.today.title} />
        <div className="flex flex-col gap-2 rounded-card bg-surface p-3 shadow-card">
          <p className="text-xs font-semibold tracking-wide text-muted uppercase">{VISUAL_COPY.today.overallLoad}</p>
          {overall ? (
            <p className="self-start rounded-full bg-accent px-3 py-1 text-sm font-medium text-accent-foreground">{overall}</p>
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
      <div className="flex flex-col gap-3 md:order-1 md:pt-2">
        <RegionCard row={row} />
        <DecodedCard />
      </div>
    </div>
  );
}
