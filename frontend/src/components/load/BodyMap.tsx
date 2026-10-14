"use client";

import { useId, type KeyboardEvent } from "react";
import { InfoDisclosure } from "@/components/ui";
import { cn } from "@/lib/cn";
import { describeEstimate, formatAuNumber } from "@/lib/load/format";
import { LOAD_LEVEL_FILL, LOAD_LEVEL_LABELS } from "@/lib/load/levels";
import { rankRegions, regionValueOf, wholeBodyOf } from "@/lib/load/regionValues";
import { BODY_REGION_NAMES, WHOLE_BODY_ID, loadTypeLabel, type BodyRegionId } from "@/lib/load/regions";
import type { RegionSummary } from "@/lib/api/types";
import { LevelLegend } from "./LevelPill";
import { LoadStat } from "./LoadStat";

/** The summary line of the map's "how to read it" disclosure. */
export const BODY_MAP_DISCLOSURE = "How to read the map";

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
  /** The map already sits in a card: the whole-body stat drops its own card chrome. */
  inCard?: boolean;
};

type Point = readonly [number, number];

type Shape =
  /** A closed outline through the points (smoothed), x relative to the figure centre. */
  | { kind: "outline"; points: readonly Point[] }
  | { kind: "ellipse"; dx: number; cy: number; rx: number; ry: number };

type RegionShape = {
  view: "front" | "back";
  /** Drawn at +x and mirrored at -x when true (one region, two shapes). */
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
 * Closed Catmull-Rom spline through the points as cubic Bezier segments, so the figure reads as
 * an anatomical outline rather than a set of boxes. Pure and deterministic (computed per render
 * from constants; no layout measurement).
 */
function smoothClosedPath(points: readonly Point[]): string {
  const n = points.length;
  const at = (i: number): Point => points[((i % n) + n) % n]!;
  const fmt = (v: number) => String(Math.round(v * 10) / 10);
  const [x0, y0] = at(0);
  let d = `M ${fmt(x0)} ${fmt(y0)}`;
  for (let i = 0; i < n; i += 1) {
    const [px, py] = at(i - 1);
    const [ax, ay] = at(i);
    const [bx, by] = at(i + 1);
    const [nx, ny] = at(i + 2);
    const c1x = ax + (bx - px) / 6;
    const c1y = ay + (by - py) / 6;
    const c2x = bx - (nx - ax) / 6;
    const c2y = by - (ny - ay) / 6;
    d += ` C ${fmt(c1x)} ${fmt(c1y)} ${fmt(c2x)} ${fmt(c2y)} ${fmt(bx)} ${fmt(by)}`;
  }
  return `${d} Z`;
}

function place(points: readonly Point[], cx: number, side: 1 | -1): Point[] {
  return points.map(([x, y]) => [cx + x * side, y] as const);
}

/**
 * The right half of the body outline (viewer's right), from the base of the neck down the
 * outside of the arm, back up its inside to the armpit, down the torso and leg and back up the
 * inner leg to the midline. The left half is its mirror image. Front and back share the outline;
 * the back view adds a spine line and the front a midline, both decorative.
 */
const OUTLINE_RIGHT: readonly Point[] = [
  [7, 40], [9, 49], [22, 54], [36, 57], [45, 63], [49, 76], [51, 96], [55, 116], [58, 128],
  [64, 150], [70, 178], [74, 190], [76, 200], [72, 208], [66, 204], [62, 192], [54, 160],
  [47, 134], [43, 120], [39, 100], [34, 86], [32, 104], [28, 132], [32, 152], [36, 170],
  [36, 196], [33, 232], [30, 256], [31, 276], [30, 298], [24, 322], [24, 334], [32, 341],
  [32, 348], [10, 348], [10, 334], [9, 320], [7, 292], [8, 270], [8, 256], [5, 230], [3, 200],
  [0, 186],
];

const OUTLINE: readonly Point[] = [
  ...OUTLINE_RIGHT,
  ...OUTLINE_RIGHT.slice(0, -1)
    .reverse()
    .map(([x, y]) => [-x, y] as const),
];

/**
 * The figure from docs/DESIGN.md (front and back): 16 regions drawn as anatomical areas on the
 * outline above. Symmetric regions are one region id drawn twice. Labels are placed so that no
 * later-drawn shape covers them (the DOM order is the keyboard order, so it stays fixed), and
 * neighbouring labels sit at different heights. The label sits on the viewer's right-hand shape, and so does the centre of the control's bounding box (see the mirrored copy
 * below), so a tap on the centre of any region always hits the shape.
 */
const REGION_SHAPES: Record<Exclude<BodyRegionId, "whole_body">, RegionShape> = {
  shoulder: {
    view: "front",
    mirrored: true,
    shapes: [
      { kind: "outline", points: [[31, 58], [42, 61], [48, 72], [48, 86], [41, 89], [35, 78], [31, 67]] },
    ],
    label: { dx: 45, y: 76 },
  },
  chest: {
    view: "front",
    mirrored: false,
    shapes: [
      {
        kind: "outline",
        points: [
          [-26, 64], [-5, 60], [5, 60], [26, 64], [28, 80], [23, 94], [6, 96], [0, 92], [-6, 96],
          [-23, 94], [-28, 80],
        ],
      },
    ],
    label: { dx: 0, y: 79 },
  },
  trunk_obliques: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "outline", points: [[3, 100], [25, 100], [27, 120], [26, 138], [29, 150], [3, 151]] }],
    label: { dx: 15, y: 125 },
  },
  forearm_wrist: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "outline", points: [[48, 130], [57, 127], [65, 152], [70, 184], [62, 187], [53, 156]] }],
    label: { dx: 59, y: 157 },
  },
  hip_flexors: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "outline", points: [[4, 156], [28, 155], [33, 170], [18, 180], [4, 175]] }],
    label: { dx: 17, y: 166 },
  },
  quadriceps: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "outline", points: [[15, 183], [33, 178], [34, 212], [30, 244], [21, 249], [15, 232], [14, 204]] }],
    label: { dx: 25, y: 226 },
  },
  hip_adductors: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "outline", points: [[2, 186], [12, 184], [13, 222], [8, 236], [3, 220]] }],
    label: { dx: 7, y: 200 },
  },
  knee: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "ellipse", dx: 19, cy: 260, rx: 11, ry: 10 }],
    label: { dx: 19, y: 260 },
  },
  ankle_foot: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "outline", points: [[12, 320], [23, 320], [25, 334], [31, 342], [30, 347], [11, 347], [11, 334]] }],
    label: { dx: 19, y: 336 },
  },
  upper_back: {
    view: "back",
    mirrored: false,
    shapes: [
      {
        kind: "outline",
        points: [[-28, 57], [-8, 52], [8, 52], [28, 57], [34, 78], [28, 104], [0, 108], [-28, 104], [-34, 78]],
      },
    ],
    label: { dx: 0, y: 80 },
  },
  elbow: {
    view: "back",
    mirrored: true,
    shapes: [{ kind: "ellipse", dx: 51, cy: 124, rx: 7.5, ry: 10 }],
    label: { dx: 51, y: 124 },
  },
  lumbar: {
    view: "back",
    mirrored: false,
    shapes: [
      { kind: "outline", points: [[-22, 111], [22, 111], [26, 136], [25, 148], [-25, 148], [-26, 136]] },
    ],
    label: { dx: 0, y: 129 },
  },
  hip_glutes: {
    view: "back",
    mirrored: true,
    shapes: [{ kind: "outline", points: [[2, 152], [26, 151], [35, 166], [32, 182], [15, 186], [2, 182]] }],
    label: { dx: 18, y: 168 },
  },
  hamstrings: {
    view: "back",
    mirrored: true,
    shapes: [{ kind: "outline", points: [[6, 191], [31, 189], [32, 220], [27, 247], [13, 249], [6, 222]] }],
    label: { dx: 19, y: 219 },
  },
  calves: {
    view: "back",
    mirrored: true,
    shapes: [{ kind: "outline", points: [[9, 266], [28, 265], [30, 288], [23, 311], [13, 311], [8, 288]] }],
    label: { dx: 19, y: 288 },
  },
  achilles: {
    view: "back",
    mirrored: true,
    shapes: [{ kind: "outline", points: [[14, 314], [22, 314], [23, 336], [14, 336]] }],
    label: { dx: 18, y: 325 },
  },
};

export const MAP_REGION_IDS = Object.keys(REGION_SHAPES) as Array<Exclude<BodyRegionId, "whole_body">>;

function Silhouette({ cx, view }: { cx: number; view: "front" | "back" }) {
  return (
    <g aria-hidden="true" className="body-figure">
      <ellipse cx={cx} cy={23} rx={14} ry={17} className="body-figure-fill" />
      <path d={smoothClosedPath(place(OUTLINE, cx, 1))} className="body-figure-fill" />
      {view === "back" ? (
        <path d={`M ${String(cx)} 50 L ${String(cx)} 150`} className="body-figure-line" />
      ) : (
        <path d={`M ${String(cx)} 98 L ${String(cx)} 152`} className="body-figure-line" />
      )}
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
  return <path d={smoothClosedPath(place(shape.points, cx, side))} className={className} style={style} />;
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
  inCard = false,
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
        className="mx-auto h-auto w-full max-w-[26rem]"
        role="group"
        aria-labelledby={headingId}
      >
        {(["front", "back"] as const).map((view) => {
          const cx = view === "front" ? FRONT_CX : BACK_CX;
          return (
            <g key={view} role="group" aria-label={view === "front" ? "Front view" : "Back view"}>
              <Silhouette cx={cx} view={view} />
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
                        // Children of a button are presentational: the marker is already in the
                        // button's name above, so the drawing itself is hidden from assistive tech.
                        <g aria-hidden="true" data-testid={`region-marker-${id}`}>
                          <circle cx={cx + geometry.label.dx + 13} cy={geometry.label.y - 10} r={6.5} fill="var(--primary-strong)" stroke="var(--surface)" strokeWidth={1.5} />
                          <text
                            x={cx + geometry.label.dx + 13}
                            y={geometry.label.y - 10}
                            textAnchor="middle"
                            dominantBaseline="central"
                            className="body-region-marker"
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
      <InfoDisclosure summary={BODY_MAP_DISCLOSURE} className="-mt-2">
        <p>
          Every region shows its number in AU; 0 means no matched activity involved it
          {filterLabel ? ` (${filterLabel.toLowerCase()} only)` : ""}. Tap a region for the breakdown.
        </p>
      </InfoDisclosure>

      {showWholeBody ? (
        <LoadStat
          label={filterLabel ? `${BODY_REGION_NAMES.whole_body}, ${filterLabel.toLowerCase()}` : BODY_REGION_NAMES.whole_body}
          value={regionValueOf(wholeBody, loadType)}
          confidence={wholeBody.confidence}
          hint="Metabolic and overall neuromuscular demand; not tied to one region."
          onExplain={onExplainWholeBody}
          bare={inCard}
          className={inCard ? "border-t border-border pt-3" : undefined}
          data-region-id={WHOLE_BODY_ID}
        />
      ) : null}
    </div>
  );
}
