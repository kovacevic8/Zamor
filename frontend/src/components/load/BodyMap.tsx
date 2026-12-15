"use client";

import { useId, useMemo, useState, type KeyboardEvent, type ReactNode } from "react";
import { webglAvailable, type AvatarView } from "@/lib/body3d/avatar3d";
import { useHydrated } from "@/lib/useHydrated";
import { Body3D, BodyViewTabs, MESH_REGION_FOR, softwareRenderer } from "./Body3D";
import { cn } from "@/lib/cn";
import { describeRegionEstimate } from "@/lib/load/format";
import { formatShare, formatShareNumber, levelLegend, scaleOf } from "@/lib/load/reference";
import { LOAD_LEVEL_CLASSES, LOAD_LEVEL_FILL, LOAD_LEVEL_LABELS } from "@/lib/load/levels";
import { rankRegions } from "@/lib/load/regionValues";
import { BODY_REGION_NAMES, loadTypeLabel, type BodyRegionId } from "@/lib/load/regions";
import type { RegionSummary, RegionalReference } from "@/lib/api/types";
import { LevelLegend } from "./LevelPill";

type BodyMapProps = {
  regions: RegionSummary[];
  selectedRegion: string | null;
  onSelect: (regionId: string) => void;
  /** Show one load type instead of the totals (docs/DESIGN.md section 5). */
  loadType?: string | null;
  /** The stats block with the figure ("Carrying the most", the "All regions" tile); on by default. */
  showStats?: boolean;
  /**
   * Regions to mark with a small neutral "i" (Phase 3: active soreness/pain guidance). The value
   * is the marker's accessible text ("see note below"); it is also appended to the region's name.
   */
  markers?: Readonly<Record<string, string>>;
  /**
   * `WeeklySummary.regional_reference`: what levels, colours and percentages are compared with
   * (the athlete's highest region in recent weeks). Omitted: the week's own largest region.
   */
  reference?: RegionalReference | null;
  /**
   * `"3d"` (default): the glowing 3D silhouette of the VITAL app with the regions as a list of
   * controls beside it, wherever WebGL is available; otherwise, and with `"flat"`, the drawn
   * front and back figures.
   */
  figure?: "3d" | "flat";
  /**
   * Simple view: the figure alone. With the 3D body the region controls fold behind one
   * "All regions" disclosure; the level swatches are left to Detailed. The drawn figures keep
   * their own controls (every shape is one), so nothing becomes unreachable.
   */
  compact?: boolean;
  /**
   * `"stage"` (default): the body card of design/zamor-handoff app-body (view buttons, figure,
   * scale). `"tile"`: the body card of app-today, the figure on the left and `aside` beside it.
   */
  layout?: "stage" | "tile";
  /** Tile layout: what sits beside the figure ("Carrying the most"). */
  aside?: ReactNode;
  /** Stage layout: "Carrying the most" for the stats beside the figure from `lg` (handoff web-body). */
  carrying?: ReactNode;
  /**
   * `"figure"`: the figure alone (with `aside`, and in Detailed the view tabs). `"details"`: what
   * goes with it (the region controls, the legend, the stats block), for a screen that puts
   * the two in different places (Today). `"all"` (default): both, in that order.
   */
  sections?: "all" | "figure" | "details";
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
 * The figure from docs/DESIGN.md (front and back): the regions (21 since KB 0.5.0) drawn as anatomical areas on the
 * outline above. Symmetric regions are one region id drawn twice. Labels are placed so that no
 * later-drawn shape covers them (the DOM order is the keyboard order, so it stays fixed), and
 * neighbouring labels sit at different heights. The label sits on the viewer's right-hand shape, and so does the centre of the control's bounding box (see the mirrored copy
 * below), so a tap on the centre of any region always hits the shape.
 */
const REGION_SHAPES: Record<Exclude<BodyRegionId, "whole_body">, RegionShape> = {
  // Shoulder first: the DOM order is the keyboard order, and the screens open on it.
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
    shapes: [{ kind: "outline", points: [[14, 314], [22, 314], [23, 334], [14, 334]] }],
    label: { dx: 18, y: 324 },
  },
  // KB 0.5.0: the five regions that complete the body (everything but the head).
  upper_arm: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "outline", points: [[40, 93], [49, 90], [52, 104], [56, 122], [47, 126], [43, 110]] }],
    label: { dx: 48, y: 108 },
  },
  hand: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "outline", points: [[62, 191], [70, 187], [76, 200], [72, 208], [66, 204]] }],
    label: { dx: 69, y: 198 },
  },
  shin: {
    view: "front",
    mirrored: true,
    shapes: [{ kind: "outline", points: [[11, 274], [27, 273], [29, 292], [25, 316], [13, 316], [9, 294]] }],
    label: { dx: 19, y: 295 },
  },
  neck: {
    view: "back",
    mirrored: false,
    shapes: [{ kind: "outline", points: [[-8, 39], [8, 39], [10, 50], [-10, 50]] }],
    label: { dx: 0, y: 44 },
  },
  foot: {
    view: "back",
    mirrored: true,
    shapes: [{ kind: "outline", points: [[11, 337], [25, 337], [31, 343], [30, 348], [11, 348]] }],
    label: { dx: 19, y: 343 },
  },
};

export const ALL_REGIONS_SUMMARY = "All regions";

const TOO_SLOW_KEY = "zamor-body3d-too-slow";

/** A device that drew the 3D body too slowly keeps the drawn figures for the rest of the visit. */
function readTooSlow(): boolean {
  try {
    return typeof window !== "undefined" && window.sessionStorage.getItem(TOO_SLOW_KEY) === "1";
  } catch {
    return false;
  }
}
function rememberTooSlow(): void {
  try {
    window.sessionStorage.setItem(TOO_SLOW_KEY, "1");
  } catch {
    // Private mode: the check simply runs again on the next screen.
  }
}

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
 * (AC2.5). "Whole body (systemic)" is never a shape, and no longer a stat either (review 2.2).
 */
export function BodyMap({
  regions,
  selectedRegion,
  onSelect,
  loadType = null,
  showStats = true,
  markers = {},
  reference = null,
  figure = "3d",
  compact = false,
  layout = "stage",
  aside,
  carrying,
  sections = "all",
}: BodyMapProps) {
  const headingId = useId();
  const regionsId = useId();
  const [regionsOpen, setRegionsOpen] = useState(false);
  const [view, setView] = useState<AvatarView>("front");
  const tile = layout === "tile";
  const hydrated = useHydrated();
  // Decided once in the browser; the server and browsers without WebGL get the drawn figures.
  const [tooSlow, setTooSlow] = useState(() => readTooSlow());
  const use3d = useMemo(() => hydrated && figure === "3d" && !tooSlow && webglAvailable() && !softwareRenderer(), [hydrated, figure, tooSlow]);
  // Simple with the stats block (Body): its "All regions" tile opens the region list.
  const tileOpensRegions = use3d && compact && showStats;
  const ranked = new Map(rankRegions(regions, { loadType, reference }).map((row) => [row.id, row]));
  const scale = scaleOf(regions, reference, loadType);
  const present = new Set(regions.map((region) => region.region_id));
  const filterLabel = loadType ? loadTypeLabel(loadType) : null;

  function handleKeyDown(event: KeyboardEvent<SVGGElement | HTMLDivElement>, regionId: string) {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onSelect(regionId);
    }
  }

  // The regions as controls: the same numbers as on the body, for keyboard, touch and screen readers.
  const regionControls = (
    <>
          <details
            id={regionsId}
            className="app-disclosure scroll-mt-4"
            open={tileOpensRegions ? regionsOpen : !compact || undefined}
            data-testid="all-regions"
          >
          {/* With the "All regions" tile as the control, the summary steps back (the tile carries aria-expanded). */}
          <summary className={tileOpensRegions ? "hidden" : compact ? undefined : "sr-only"}>{ALL_REGIONS_SUMMARY}</summary>
          <ul className="grid grid-cols-2 gap-x-5 sm:grid-cols-3 lg:grid-cols-4" aria-labelledby={headingId}>
            {MAP_REGION_IDS.map((id) => {
              const row = ranked.get(id);
              const total = row?.value ?? 0;
              const level = row?.level ?? "rest";
              const name = row?.name ?? BODY_REGION_NAMES[id];
              const selected = selectedRegion === id;
              const levelWord = total > 0 ? LOAD_LEVEL_LABELS[level].toLowerCase() : null;
              const marker = markers[id] ?? null;
              const accessibleName = describeRegionEstimate(name, present.has(id) ? formatShare(row?.share ?? 0) : null, levelWord);
              return (
                <li key={id} className="body-region-group min-w-0" data-selected={selected} data-level={level}>
                  <div
                    role="button"
                    tabIndex={0}
                    aria-label={marker ? `${accessibleName}, ${marker}` : accessibleName}
                    aria-pressed={selected}
                    data-region-id={id}
                    className={cn(
                      "app-region-row flex min-h-11 cursor-pointer items-center justify-between gap-2 border-b border-border/60 text-sm",
                      selected ? "text-foreground" : "text-muted hover:text-foreground",
                    )}
                    onClick={() => onSelect(id)}
                    onKeyDown={(event) => handleKeyDown(event, id)}
                  >
                    <span className="flex min-w-0 items-center gap-2">
                      <span aria-hidden="true" className={cn("h-2 w-2 shrink-0 rounded-full", LOAD_LEVEL_CLASSES[level])} />
                      <span className="truncate">{name}</span>
                      {marker ? (
                        <span aria-hidden="true" data-testid={`region-marker-${id}`} className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-primary-strong text-[10px] font-bold text-primary-foreground">
                          i
                        </span>
                      ) : null}
                    </span>
                    {/* Simple: the level word alone. Detailed: the share of the reference, to the nearest 5%. */}
                    <span className="font-mono text-[13px] whitespace-nowrap text-foreground tabular-nums" data-testid={`region-label-${id}`}>
                      {compact ? LOAD_LEVEL_LABELS[level] : formatShare(row?.share ?? 0)}
                    </span>
                  </div>
                </li>
              );
            })}
          </ul>
          </details>
    </>
  );

  const figure3d = (
    <Body3D
      bare={tile}
      view={tile ? view : undefined}
      regions={MAP_REGION_IDS.filter((id) => id in MESH_REGION_FOR).map((id) => {
        const row = ranked.get(id);
        const share = row?.share ?? 0;
        const levelWord = LOAD_LEVEL_LABELS[row?.level ?? "rest"];
        return {
          id,
          relative: share,
          // The tooltip: the level word, and in Detailed the share too. Never an AU figure.
          label: `${row?.name ?? BODY_REGION_NAMES[id]} \u00b7 ${compact ? levelWord : `${levelWord}, ${formatShare(share)}`}`,
        };
      })}
      selectedRegion={selectedRegion}
      onSelect={onSelect}
      onTooSlow={() => {
        rememberTooSlow();
        setTooSlow(true);
      }}
    />
  );

  const flatFigure = (
      <svg
        viewBox={`0 0 ${String(FIGURE_WIDTH * 2)} ${String(VIEW_HEIGHT)}`}
        className="h-auto w-full lg:mx-auto lg:max-w-[540px]"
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
                const name = row?.name ?? BODY_REGION_NAMES[id];
                const selected = selectedRegion === id;
                const style = { fill: LOAD_LEVEL_FILL[level] };
                const levelWord = total > 0 ? LOAD_LEVEL_LABELS[level].toLowerCase() : null;
                const marker = markers[id] ?? null;
                const accessibleName = describeRegionEstimate(name, present.has(id) ? formatShare(row?.share ?? 0) : null, levelWord);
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
                        {/* A shape has no room for a word: the share with its "%", so colour is never the only cue. */}
                        {formatShareNumber(row?.share ?? 0)}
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
  );

  const showFigure = sections !== "details";
  const showDetails = sections !== "figure";

  return (
    <div className={cn("app-bodymap flex flex-col gap-3", sections === "details" && "empty:hidden")}>
      {showFigure ? (
        <p id={headingId} className="sr-only">
          Body map. Each region shows its level this week, {levelLegend(scale.weeks)}
          {filterLabel ? `, ${filterLabel.toLowerCase()} only` : ""}.
        </p>
      ) : null}
      {showFigure && tile ? (
        /* Today (handoff app-today / web-today): the figure with `aside` ("Carrying the most") beside it, no box. */
        use3d ? (
          <>
            <div className="app-figure" data-testid="body-card">
              <div className="app-figure-stage">{figure3d}</div>
              <div className="app-figure-aside">{aside}</div>
            </div>
            {compact ? null : <BodyViewTabs view={view} onChange={setView} />}
          </>
        ) : hydrated ? (
          <div className="app-figure" data-flat="" data-testid="body-card">
            {flatFigure}
            <div className="app-figure-aside">{aside}</div>
          </div>
        ) : (
          <div className="app-figure" aria-hidden="true" />
        )
      ) : null}
      {showFigure && !tile ? (
        use3d ? figure3d : hydrated ? (
          <div className="app-body-stage" data-flat="" data-testid="body-card">
            {flatFigure}
          </div>
        ) : (
          <div className="app-body-stage" aria-hidden="true" />
        )
      ) : null}
      {showDetails && use3d && !tileOpensRegions ? regionControls : null}

      {showDetails ? (
      <>
      <LevelLegend className={compact ? "app-detail-only" : undefined} />

      {/*
        No "Whole body (systemic)" figure (medical-biomechanics review 2.2, 2026-12-04): the weekly
        total is the whole-body measure, and a second, differently scaled one was redundant.
      */}
      {showStats && (carrying || tileOpensRegions) ? (
        <>
        <hr aria-hidden="true" className={cn("app-sep lg:hidden", !tileOpensRegions && "hidden")} />
        {/* Beside the figure from `lg`: "Carrying the most", then the way to every region. */}
        <div className="app-body-stats">
          {carrying ? <div className="app-body-carrying flex-col">{carrying}</div> : null}
          {/* The way to every region's number ("All regions 21"): opens the list below. */}
          {tileOpensRegions ? (
            <button
              type="button"
              aria-expanded={regionsOpen}
              aria-controls={regionsId}
              onClick={() => setRegionsOpen((value) => !value)}
              className="flex min-h-11 items-center justify-between gap-3 self-start rounded-md text-left lg:self-stretch"
              data-testid="all-regions-tile"
            >
              <span className="flex flex-col gap-1.5">
                <span className="font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase">{ALL_REGIONS_SUMMARY}</span>
                <span className="app-num2">{MAP_REGION_IDS.length}</span>
              </span>
              <svg className={cn("app-chevron transition-transform", regionsOpen && "rotate-90")} viewBox="0 0 16 16" aria-hidden="true" focusable="false">
                <path d="M6 3l5 5-5 5" />
              </svg>
            </button>
          ) : null}
        </div>
        </>
      ) : null}
      {tileOpensRegions ? regionControls : null}
      </>
      ) : null}
    </div>
  );
}
