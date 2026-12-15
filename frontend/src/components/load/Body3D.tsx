"use client";

import { useEffect, useRef, useState } from "react";
import type { Avatar, AvatarView } from "@/lib/body3d/avatar3d";
import { cn } from "@/lib/cn";

/**
 * Zamor's regions on the 3D mesh. The mesh (MakeHuman, labelled for the VITAL app) has 22
 * regions; every one but the head is a Zamor region (21 since KB 0.5.0).
 */
export const MESH_REGION_FOR: Readonly<Record<string, string>> = {
  shoulder: "shoulder",
  chest: "chest",
  upper_back: "upper back",
  trunk_obliques: "core",
  lumbar: "lower back",
  elbow: "elbow",
  forearm_wrist: "wrist",
  hip_flexors: "hip",
  hip_glutes: "glute",
  hip_adductors: "groin",
  quadriceps: "quad",
  hamstrings: "hamstring",
  knee: "knee",
  calves: "calf",
  achilles: "achilles",
  ankle_foot: "ankle",
  // KB 0.5.0
  neck: "neck",
  upper_arm: "arm",
  hand: "hand",
  shin: "shin",
  foot: "foot",
};
const REGION_FOR_MESH: Readonly<Record<string, string>> = Object.fromEntries(
  Object.entries(MESH_REGION_FOR).map(([region, mesh]) => [mesh, region]),
);

export type Body3DRegion = {
  id: string;
  /** 0..1 relative to the largest region shown; 0 = nothing. */
  relative: number;
  /** The hover text: "Shoulder · 1,240 AU". */
  label: string;
};

type Body3DProps = {
  regions: Body3DRegion[];
  selectedRegion: string | null;
  onSelect: (regionId: string) => void;
  /**
   * Called once when a frame takes longer than `SLOW_FRAME_MS` to draw (no graphics chip, or a
   * software renderer): the parent then shows the drawn figures instead, so a slow device is
   * never left with a body that stalls the page.
   */
  onTooSlow?: () => void;
  /** The figure alone, filling its parent: no view tabs, scale or hint (Today; the parent places them). */
  bare?: boolean;
  /** The shown side, when the parent owns the view tabs (`BodyViewTabs`); otherwise the component keeps it. */
  view?: AvatarView;
  className?: string;
};

/**
 * True when WebGL is drawn by the processor instead of a graphics chip (SwiftShader, llvmpipe,
 * a "software" or "basic render" driver): the 3D body would stall such a device, so it is not
 * even loaded there. Unknown renderers count as capable; the frame timing below still guards.
 */
export function softwareRenderer(): boolean {
  try {
    const gl = document.createElement("canvas").getContext("webgl");
    if (!gl) return false;
    const info = gl.getExtension("WEBGL_debug_renderer_info");
    const renderer = String(info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER));
    gl.getExtension("WEBGL_lose_context")?.loseContext();
    return /swiftshader|llvmpipe|software|basic render/i.test(renderer);
  } catch {
    return false;
  }
}

/** A frame slower than this means the device cannot turn the body smoothly. */
export const SLOW_FRAME_MS = 120;

const VIEWS: ReadonlyArray<readonly [AvatarView, string]> = [
  ["front", "Front"],
  ["back", "Back"],
  ["left", "Left"],
  ["right", "Right"],
];

export const BODY_3D_LOADING = "Fetching the 3D body…";
export const BODY_3D_FAILED = "The 3D body couldn't be shown. The regions are listed below.";

/**
 * The live 3D body (three.js, the MakeHuman CC0 mesh): a softly lit figure on which each region
 * is shaded in one hue, faint to strong, by its share of the load (the app's load scale, avatar3d
 * `GLOW_STOPS`), a heat map on the body itself, straight on the canvas with a soft halo behind it
 * (design/zamor-handoff-v3 app-body: Front / Back / Left / Right above, the Low to High scale under it). A picture: pointer users can turn it and tap a region, and the same regions
 * with their numbers are real controls rendered by `BodyMap` beside it, so nothing here is the
 * only way to a value. The renderer is loaded on demand.
 */
export function Body3D({ regions, selectedRegion, onSelect, onTooSlow, bare = false, view: controlledView, className }: Body3DProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const avatarRef = useRef<Avatar | null>(null);
  const onSelectRef = useRef(onSelect);
  const onTooSlowRef = useRef(onTooSlow);
  const [status, setStatus] = useState<"loading" | "ready" | "failed">("loading");
  const [ownView, setOwnView] = useState<AvatarView>("front");
  const view = controlledView ?? ownView;
  const setView = setOwnView;

  useEffect(() => {
    onSelectRef.current = onSelect;
    onTooSlowRef.current = onTooSlow;
  }, [onSelect, onTooSlow]);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    let cancelled = false;
    void import("@/lib/body3d/avatar3d")
      .then(({ mountAvatar }) =>
        mountAvatar(host, {
          mode: "glow",
          onSelect: (meshRegion) => {
            const id = meshRegion ? REGION_FOR_MESH[meshRegion] : undefined;
            if (id) onSelectRef.current(id);
          },
        }),
      )
      .then((avatar) => {
        if (cancelled) {
          avatar.destroy();
          return;
        }
        // Time one warm frame: the first draw compiles shaders, the second is the real cost.
        avatar.snapshot();
        const started = performance.now();
        avatar.snapshot();
        if (performance.now() - started > SLOW_FRAME_MS) {
          avatar.destroy();
          onTooSlowRef.current?.();
          return;
        }
        avatarRef.current = avatar;
        setStatus("ready");
      })
      .catch(() => {
        if (!cancelled) setStatus("failed");
      });
    return () => {
      cancelled = true;
      avatarRef.current?.destroy();
      avatarRef.current = null;
    };
  }, []);

  // Paint the heat map whenever the numbers change.
  useEffect(() => {
    if (status !== "ready") return;
    const values: Record<string, number> = {};
    const labels: Record<string, string> = {};
    for (const region of regions) {
      const mesh = MESH_REGION_FOR[region.id];
      if (!mesh) continue;
      values[mesh] = region.relative > 0 ? Math.max(0.04, Math.min(1, region.relative)) : 0;
      labels[mesh] = region.label;
    }
    avatarRef.current?.setValues(values, labels);
  }, [regions, status]);

  // Turn the body when the view changes (its own tabs, or the parent's).
  useEffect(() => {
    if (status !== "ready") return;
    avatarRef.current?.view(view);
  }, [view, status]);

  useEffect(() => {
    if (status !== "ready") return;
    avatarRef.current?.select(selectedRegion ? (MESH_REGION_FOR[selectedRegion] ?? null) : null);
  }, [selectedRegion, status]);

  const stage = (
    <>
      {/* The canvas names itself (role="img") and takes the arrow keys to turn the body. */}
      <div ref={hostRef} className="absolute inset-0" />
      {status !== "ready" ? (
        <p role="status" className="absolute inset-0 flex items-center justify-center px-4 text-center text-[13px] leading-[18px] text-muted">
          {status === "loading" ? BODY_3D_LOADING : BODY_3D_FAILED}
        </p>
      ) : null}
    </>
  );

  // The figure alone, filling its parent (Today): the parent places the view tabs, if any.
  if (bare) {
    return (
      <div className={cn("app-body3d relative h-full min-h-0 w-full", className)} data-testid="body-3d">
        {stage}
      </div>
    );
  }

  // Body (handoff app-body / web-body): the view tabs, the figure, the Low to High scale. From `lg`
  // the screen lays these pieces out in its own columns (`.app-body` in app.css).
  return (
    <div className={cn("flex flex-col gap-2.5", className)} data-testid="body-3d">
      <BodyViewTabs view={view} onChange={setView} disabled={status !== "ready"} />
      <div className="app-body3d app-body-stage w-full">{stage}</div>
      {/* The heat scale: the body's own colours, low to high. */}
      <div className="app-body-scale flex items-center gap-3 font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase lg:flex-col lg:items-stretch lg:gap-2" aria-hidden="true">
        <span className="lg:hidden">Low</span>
        <span className="app-heat-scale flex-1 lg:flex-none" />
        <span className="lg:hidden">High</span>
        <span className="hidden justify-between lg:flex">
          <span>Low</span>
          <span>High</span>
        </span>
      </div>
    </div>
  );
}

/** Front / Back / Left / Right as underlined text tabs (handoff `.seg`): toggle buttons, one pressed. */
export function BodyViewTabs({ view, onChange, disabled = false, className }: { view: AvatarView; onChange: (view: AvatarView) => void; disabled?: boolean; className?: string }) {
  return (
    <div role="group" aria-label="Turn the body" className={cn("app-seg", className)}>
      {VIEWS.map(([key, label]) => (
        <button key={key} type="button" aria-pressed={view === key} disabled={disabled} onClick={() => onChange(key)}>
          {label}
        </button>
      ))}
    </div>
  );
}
