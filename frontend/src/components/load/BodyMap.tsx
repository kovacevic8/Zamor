"use client";

import { useId, type KeyboardEvent } from "react";
import { cn } from "@/lib/cn";
import { describeEstimate, formatAuNumber } from "@/lib/load/format";
import { LOAD_LEVEL_FILL, LOAD_LEVEL_LABELS } from "@/lib/load/levels";
import { rankRegions, regionValueOf, wholeBodyOf } from "@/lib/load/regionValues";
import { BODY_REGION_NAMES, WHOLE_BODY_ID, loadTypeLabel, type BodyRegionId } from "@/lib/load/regions";
import type { RegionSummary } from "@/lib/api/types";
import { LevelLegend } from "./LevelPill";
import { LoadStat } from "./LoadStat";

type BodyMapProps = {
  regions: RegionSummary[];
  selectedRegion: string | null;
  onSelect: (regionId: string) => void;
  /** "How was this calculated?" for the whole-body stat. */
  onExplainWholeBody?: () => void;
  /** Show one load type instead of the totals (docs/DESIGN.md section 5). */
  loadType?: string | null;
  /** The whole-body stat under the map; on by default. */
  showWholeBody?: boolean;
  /**
   * Regions to mark with a small neutral "i" (Phase 3: active soreness/pain guidance). The value
   * is the marker's accessible text ("see note below"); it is also appended to the region's name.
   */
  markers?: Readonly<Record<string, string>>;
};

type Shape =
  | { kind: "ellipse"; dx: number; cy: number; rx: number; ry: number }
  | { kind: "rect"; dx: number; y: number; w: number; h: number; r: number; rotate?: number };

type RegionShape = {
  view: "front" | "back";
  /** Drawn at +dx and mirrored at -dx when true (one region, two shapes). */
  mirrored: boolean;
  shapes: Shape[];
  /** Position of the number label relative to the figure centre. */
  label: { dx: number; y: number };
};

const FIGURE_WIDTH = 180;
const VIEW_HEIGHT = 366;
const FRONT_CX = 90;
const BACK_CX = 270;

/**
 * Simplified geometry: a front and a back silhouette, 16 regions as rounded shapes. Symmetric
 * regions are one region id drawn twice. The label sits on the viewer's right-hand shape, and
 * so does the centre of the control's bounding box (see the mirrored copy below), so a tap on
 * the centre of any region always hits the shape.
 */
const REGION_SHAPES: Record<Exclude<BodyRegionId, "whole_body">, RegionShape> = {
  shoulder: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "ellipse", dx: 40, cy: 66, rx: 13, ry: 10 }],
    label: { dx: 40, y: 66 },
  },
  chest: {
    view: "front",
    mirrored: false,
    shapes: [{ kind: "rect", dx: -27, y: 62, w: 54, h: 30, r: 6 }],
    label: { dx: 0, y: 77 },
  },
  trunk_obliques: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "rect", dx: 12, y: 98, w: 20, h: 50, r: 5 }],
    label: { dx: 22, y: 123 },
  },
  forearm_wrist: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "rect", dx: 57, y: 128, w: 13, h: 60, r: 6, rotate: -10 }],
    label: { dx: 64, y: 158 },
  },
  hip_flexors: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "rect", dx: 6, y: 152, w: 22, h: 20, r: 5 }],
    label: { dx: 17, y: 162 },
  },
  quadriceps: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "rect", dx: 15, y: 182, w: 18, h: 66, r: 6 }],
    label: { dx: 29, y: 228 },
  },
  hip_adductors: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "rect", dx: 3, y: 182, w: 11, h: 50, r: 4 }],
    label: { dx: 7, y: 207 },
  },
  knee: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "ellipse", dx: 19, cy: 260, rx: 13, ry: 10 }],
    label: { dx: 19, y: 260 },
  },
  ankle_foot: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "rect", dx: 8, y: 318, w: 24, h: 26, r: 6 }],
    label: { dx: 20, y: 331 },
  },
  upper_back: {
    view: "back",
    mirrored: false,
    shapes: [{ kind: "rect", dx: -32, y: 60, w: 64, h: 44, r: 8 }],
    label: { dx: 0, y: 82 },
  },
  elbow: {
    view: "back",
    mirrored: true,
    shapes: [{ kind: "ellipse", dx: 58, cy: 126, rx: 10, ry: 10 }],
    label: { dx: 58, y: 126 },
  },
  lumbar: {
    view: "back",
    mirrored: false,
    shapes: [{ kind: "rect", dx: -22, y: 110, w: 44, h: 36, r: 6 }],
    label: { dx: 0, y: 128 },
  },
  hip_glutes: {
    view: "back",
    mirrored: true,
    shapes: [{ kind: "rect", dx: 2, y: 150, w: 32, h: 32, r: 10 }],
    label: { dx: 18, y: 166 },
  },
  hamstrings: {
    view: "back",
    mirrored: true,
    shapes: [{ kind: "rect", dx: 8, y: 186, w: 24, h: 66, r: 6 }],
    label: { dx: 20, y: 219 },
  },
  calves: {
    view: "back",
    mirrored: true,
    shapes: [{ kind: "rect", dx: 9, y: 266, w: 20, h: 46, r: 8 }],
    label: { dx: 19, y: 289 },
  },
  achilles: {
    view: "back",
    mirrored: true,
    shapes: [{ kind: "rect", dx: 15, y: 314, w: 8, h: 22, r: 3 }],
    label: { dx: 19, y: 325 },
  },
};

export const MAP_REGION_IDS = Object.keys(REGION_SHAPES) as Array<Exclude<BodyRegionId, "whole_body">>;

function Silhouette({ cx }: { cx: number }) {
  const limb = { stroke: "var(--surface-muted)", strokeLinecap: "round" as const };
  return (
    <g aria-hidden="true">
      <circle cx={cx} cy={26} r={17} fill="var(--surface-muted)" />
      <rect x={cx - 7} y={42} width={14} height={14} fill="var(--surface-muted)" />
      <path
        d={`M ${String(cx - 42)} 58 L ${String(cx + 42)} 58 L ${String(cx + 34)} 150 L ${String(cx + 36)} 178 L ${String(cx - 36)} 178 L ${String(cx - 34)} 150 Z`}
        fill="var(--surface-muted)"
        strokeLinejoin="round"
      />
      {[1, -1].map((side) => (
        <g key={side}>
          <line x1={cx + 44 * side} y1={64} x2={cx + 58 * side} y2={125} strokeWidth={16} {...limb} />
          <line x1={cx + 58 * side} y1={125} x2={cx + 70 * side} y2={190} strokeWidth={13} {...limb} />
          <circle cx={cx + 72 * side} cy={200} r={7} fill="var(--surface-muted)" />
          <line x1={cx + 18 * side} y1={178} x2={cx + 19 * side} y2={258} strokeWidth={30} {...limb} />
          <line x1={cx + 19 * side} y1={258} x2={cx + 19 * side} y2={328} strokeWidth={22} {...limb} />
          <ellipse cx={cx + 20 * side} cy={340} rx={13} ry={7} fill="var(--surface-muted)" />
        </g>
      ))}
    </g>
  );
}

function RegionPath({
  shape,
  cx,
  side,
  className,
  style,
}: {
  shape: Shape;
  cx: number;
  side: 1 | -1;
  className: string;
  style: React.CSSProperties;
}) {
  if (shape.kind === "ellipse") {
    return (
      <ellipse
        cx={cx + shape.dx * side}
        cy={shape.cy}
        rx={shape.rx}
        ry={shape.ry}
        className={className}
        style={style}
      />
    );
  }
  const x = side === 1 ? cx + shape.dx : cx - shape.dx - shape.w;
  const centreX = x + shape.w / 2;
  const centreY = shape.y + shape.h / 2;
  const rotate = shape.rotate === undefined ? undefined : `rotate(${String(shape.rotate * side)} ${String(centreX)} ${String(centreY)})`;
  return (
    <rect
      x={x}
      y={shape.y}
      width={shape.w}
      height={shape.h}
      rx={shape.r}
      transform={rotate}
      className={className}
      style={style}
    />
  );
}

/**
 * Inline SVG body map. Every region is a focusable button-like element with the value and its
 * level in its accessible name and a visible number on the shape; the fill is the region's
 * level relative to the other regions (docs/DESIGN.md section 1.4), a secondary cue only
 * (AC2.5). "Whole body (systemic)" is a stat below the map, never a shape.
 */
export function BodyMap({
  regions,
  selectedRegion,
  onSelect,
  onExplainWholeBody,
  loadType = null,
  showWholeBody = true,
  markers = {},
}: BodyMapProps) {
  const headingId = useId();
  const ranked = new Map(rankRegions(regions, { loadType }).map((row) => [row.id, row]));
  const present = new Set(regions.map((region) => region.region_id));
  const wholeBody = wholeBodyOf(regions);
  const filterLabel = loadType ? loadTypeLabel(loadType) : null;

  function handleKeyDown(event: KeyboardEvent<SVGGElement>, regionId: string) {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onSelect(regionId);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <p id={headingId} className="sr-only">
        Body map. Each region shows its estimated exposure this week in AU
        {filterLabel ? `, ${filterLabel.toLowerCase()} only` : ""}.
      </p>
      <svg
        viewBox={`0 0 ${String(FIGURE_WIDTH * 2)} ${String(VIEW_HEIGHT)}`}
        className="h-auto w-full"
        role="group"
        aria-labelledby={headingId}
      >
        <style>{`
          .body-region, .body-region-mirror { cursor: pointer; }
          .body-region-shape { stroke: var(--border); stroke-width: 1; transition: stroke-width 120ms, fill 200ms; }
          .body-region-group[data-selected="true"] .body-region-shape { stroke: var(--primary); stroke-width: 2.5; }
          .body-region:focus-visible { outline: none; }
          .body-region:focus-visible .body-region-shape { stroke: var(--focus); stroke-width: 3; }
          .body-region-label { font-size: 11px; font-weight: 700; fill: var(--foreground); paint-order: stroke; stroke: var(--surface); stroke-width: 3px; stroke-linejoin: round; pointer-events: none; }
          .body-region-marker { font-size: 10px; font-weight: 900; fill: var(--primary-foreground); pointer-events: none; }
        `}</style>
        {(["front", "back"] as const).map((view) => {
          const cx = view === "front" ? FRONT_CX : BACK_CX;
          return (
            <g key={view} role="group" aria-label={view === "front" ? "Front view" : "Back view"}>
              <Silhouette cx={cx} />
              <text
                x={cx}
                y={VIEW_HEIGHT - 6}
                textAnchor="middle"
                className="fill-muted"
                style={{ fontSize: 11 }}
                aria-hidden="true"
              >
                {view === "front" ? "Front" : "Back"}
              </text>
              {MAP_REGION_IDS.filter((id) => REGION_SHAPES[id].view === view).map((id) => {
                const geometry = REGION_SHAPES[id];
                const row = ranked.get(id);
                const total = row?.value ?? 0;
                const level = row?.level ?? "rest";
                const confidence = row?.region.confidence ?? null;
                const name = row?.name ?? BODY_REGION_NAMES[id];
                const selected = selectedRegion === id;
                const style = { fill: LOAD_LEVEL_FILL[level] };
                const levelWord = total > 0 ? LOAD_LEVEL_LABELS[level].toLowerCase() : null;
                const marker = markers[id] ?? null;
                const accessibleName = describeEstimate(name, present.has(id) ? total : null, confidence, levelWord);
                const shapesFor = (side: 1 | -1) =>
                  geometry.shapes.map((shape, index) => (
                    <RegionPath
                      key={`${String(side)}-${String(index)}`}
                      shape={shape}
                      cx={cx}
                      side={side}
                      className="body-region-shape"
                      style={style}
                    />
                  ));
                return (
                  <g key={id} className="body-region-group" data-selected={selected} data-level={level}>
                    {geometry.mirrored ? (
                      /*
                       * The mirrored copy is decorative for assistive tech (one region, one
                       * control) but still tappable. Keeping it outside the control means the
                       * control's bounding box is the right-hand shape, so a tap or an automated
                       * click on its centre always hits the shape, never the gap between the two.
                       */
                      <g aria-hidden="true" className="body-region-mirror" onClick={() => onSelect(id)}>
                        {shapesFor(-1)}
                      </g>
                    ) : null}
                    <g
                      role="button"
                      tabIndex={0}
                      aria-label={marker ? `${accessibleName}, ${marker}` : accessibleName}
                      aria-pressed={selected}
                      data-region-id={id}
                      className="body-region"
                      onClick={() => onSelect(id)}
                      onKeyDown={(event) => handleKeyDown(event, id)}
                    >
                      {shapesFor(1)}
                      <text
                        x={cx + geometry.label.dx}
                        y={geometry.label.y}
                        textAnchor="middle"
                        dominantBaseline="central"
                        className={cn("body-region-label")}
                        data-testid={`region-label-${id}`}
                      >
                        {formatAuNumber(total)}
                      </text>
                      {marker ? (
                        <g role="img" aria-label={marker} data-testid={`region-marker-${id}`}>
                          <circle cx={cx + geometry.label.dx + 13} cy={geometry.label.y - 10} r={6.5} fill="var(--primary-strong)" stroke="var(--surface)" strokeWidth={1.5} />
                          <text
                            x={cx + geometry.label.dx + 13}
                            y={geometry.label.y - 10}
                            textAnchor="middle"
                            dominantBaseline="central"
                            className="body-region-marker"
                            aria-hidden="true"
                          >
                            i
                          </text>
                        </g>
                      ) : null}
                    </g>
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>

      <LevelLegend />
      <p className="text-xs text-muted">
        Every region shows its number in AU; 0 means no matched activity involved it
        {filterLabel ? ` (${filterLabel.toLowerCase()} only)` : ""}. Tap a region for the breakdown.
      </p>

      {showWholeBody ? (
        <LoadStat
          label={filterLabel ? `${BODY_REGION_NAMES.whole_body}, ${filterLabel.toLowerCase()}` : BODY_REGION_NAMES.whole_body}
          value={regionValueOf(wholeBody, loadType)}
          confidence={wholeBody.confidence}
          hint="Metabolic and overall neuromuscular demand; not tied to one region."
          onExplain={onExplainWholeBody}
          data-region-id={WHOLE_BODY_ID}
        />
      ) : null}
    </div>
  );
}
