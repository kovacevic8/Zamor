"use client";

import { useEffect, useRef, useState } from "react";
import type { Anatomy, AnatomySide } from "@/lib/body3d/anatomy3d";
import type { AvatarView } from "@/lib/body3d/avatar3d";
import { cn } from "@/lib/cn";
import { SLOW_FRAME_MS } from "./Body3D";

export type AnatomyTurn = {
  view: Exclude<AvatarView, "top">;
  /** Changes on every press, so choosing the same side again turns the body back to it. */
  turn: number;
};

type Anatomy3DProps = {
  /** Structure id -> 0..1 on the load scale; 0 = uncoloured (`anatomyValues`). */
  values: Readonly<Record<string, number>>;
  /** The hover text per structure id. */
  labels: Readonly<Record<string, string>>;
  /** The region the camera is on, or null for the whole body. */
  region: string | null;
  /** The structure the camera is on (one of `region`'s), or null. */
  structure: string | null;
  /** The side that was tapped, so the camera flies to that limb. */
  side?: AnatomySide | null;
  /** The last side chosen with the view tabs; null until one is pressed (the body opens at a three-quarter view). */
  turn: AnatomyTurn | null;
  /** The faint skin outline around the muscles. */
  skin: boolean;
  /** No camera flights, colour easing, pulse or opening reveal. */
  reducedMotion: boolean;
  /** Play the opening reveal (the skin dissolves to show the muscles). Read once, when the body mounts. */
  intro: boolean;
  /** A tap on the body: a structure and its side; null for empty space, the selected structure again, or Escape. */
  onPick: (id: string | null, side: AnatomySide | null) => void;
  /** A frame took longer than `SLOW_FRAME_MS`: the parent shows the drawn figure instead. */
  onTooSlow: () => void;
  /** The model or the renderer could not be loaded: the parent shows the drawn figure instead. */
  onFailed: () => void;
  onReady?: () => void;
  className?: string;
};

export const ANATOMY_3D_LOADING = "Fetching the 3D muscles…";

/**
 * The Detailed body's canvas (docs/DESIGN.md 16.13): the anatomy viewer of
 * `lib/body3d/anatomy3d.js`, loaded on demand, driven by props. A picture: the same muscles and
 * tendons are real controls in `AnatomyBody` beside it, so nothing here is the only way to a
 * value. Every flight and fade is the viewer's own; with `reducedMotion` none runs.
 */
export function Anatomy3D({ values, labels, region, structure, side = null, turn, skin, reducedMotion, intro, onPick, onTooSlow, onFailed, onReady, className }: Anatomy3DProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const anatomyRef = useRef<Anatomy | null>(null);
  const handlers = useRef({ onPick, onTooSlow, onFailed, onReady });
  // Read once at mount: a later change must not rebuild the WebGL scene.
  const mountOptions = useRef({ reducedMotion, intro });
  const [ready, setReady] = useState(false);

  useEffect(() => {
    handlers.current = { onPick, onTooSlow, onFailed, onReady };
  }, [onPick, onTooSlow, onFailed, onReady]);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    let cancelled = false;
    const options = mountOptions.current;
    void import("@/lib/body3d/anatomy3d")
      .then(({ mountAnatomy }) =>
        mountAnatomy(host, {
          reducedMotion: options.reducedMotion,
          intro: options.intro && !options.reducedMotion,
          onSelect: (id, pickedSide) => handlers.current.onPick(id, pickedSide),
        }),
      )
      .then((anatomy) => {
        if (cancelled) {
          anatomy.destroy();
          return;
        }
        // Time one warm frame: the first draw compiles shaders, the second is the real cost.
        anatomy.snapshot();
        const started = performance.now();
        anatomy.snapshot();
        if (performance.now() - started > SLOW_FRAME_MS) {
          anatomy.destroy();
          handlers.current.onTooSlow();
          return;
        }
        anatomyRef.current = anatomy;
        setReady(true);
        handlers.current.onReady?.();
      })
      .catch(() => {
        if (!cancelled) handlers.current.onFailed();
      });
    return () => {
      cancelled = true;
      anatomyRef.current?.destroy();
      anatomyRef.current = null;
    };
  }, []);

  // Colour every structure whenever the numbers change (the viewer eases between them).
  useEffect(() => {
    if (!ready) return;
    anatomyRef.current?.setValues({ ...values }, { ...labels });
  }, [values, labels, ready]);

  // The camera: the region first (so the viewer knows where "back" leads), then the structure.
  useEffect(() => {
    if (!ready) return;
    const anatomy = anatomyRef.current;
    if (!anatomy) return;
    anatomy.focusRegion(region);
    if (structure) anatomy.select(structure, side ?? undefined);
  }, [region, structure, side, ready]);

  useEffect(() => {
    if (!ready || !turn) return;
    anatomyRef.current?.view(turn.view);
  }, [turn, ready]);

  useEffect(() => {
    if (!ready) return;
    anatomyRef.current?.setLayers({ skin });
  }, [skin, ready]);

  return (
    <div className={cn("app-body3d absolute inset-0", className)} data-testid="anatomy-3d" data-ready={ready}>
      {/* The canvas names itself (role="img") and takes the arrow keys, + and -, and Escape. */}
      <div ref={hostRef} className="absolute inset-0" />
      {ready ? null : (
        <p role="status" className="absolute inset-0 flex items-center justify-center px-4 text-center text-[13px] leading-[18px] text-muted">
          {ANATOMY_3D_LOADING}
        </p>
      )}
    </div>
  );
}
