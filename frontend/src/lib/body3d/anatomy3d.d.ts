/** Types for the Detailed 3D body: muscles and tendons (`anatomy3d.js`, model `public/models/anatomy.bin`). */
import type { AvatarView } from "./avatar3d";

export type AnatomyKind = "muscle" | "tendon" | "fascia" | "ligament";
export type AnatomySide = "left" | "right";
export type AnatomyModelStructure = {
  id: string;
  name: string;
  kind: AnatomyKind;
  /** A body region id of the knowledge base. */
  region: string;
  /** True for the few shapes Zamor drew because the source model lacks them. */
  drawn: boolean;
};
export type Anatomy = {
  structures: AnatomyModelStructure[];
  /** Structure id -> 0..1 on the load scale (0 = nothing); labels are the hover text per id. Colours ease to the new values. */
  setValues(values: Record<string, number>, labels?: Record<string, string>): void;
  /** Fly to one muscle or tendon and ghost the rest; null returns to the region in focus, or the whole body. */
  select(id: string | null, side?: AnatomySide): void;
  /** Fly to a region and ghost the rest; null returns to the whole body. */
  focusRegion(region: string | null): void;
  view(view: Exclude<AvatarView, "top">): void;
  setLayers(layers: { skin?: boolean; bones?: boolean }): void;
  reset(): void;
  /** Renders one frame now and returns it as a PNG data URL. */
  snapshot(): string;
  /** Finishes every running animation at once (tests, screenshots). */
  settle(): void;
  destroy(): void;
};
export const ANATOMY_MODEL_VERSION: number;
export function loadAnatomy(): Promise<unknown>;
export function anatomyStructures(): Promise<AnatomyModelStructure[]>;
export function mountAnatomy(
  host: HTMLElement,
  options?: {
    /** A tap on the body: the structure and its side, or null for empty space, the selected structure again, or Escape. */
    onSelect?: (id: string | null, side: AnatomySide | null) => void;
    onHover?: (id: string | null) => void;
    /** No camera flights, colour easing, pulse or opening reveal. */
    reducedMotion?: boolean;
    /** Play the opening reveal (the skin dissolves to show the muscles). Default true. */
    intro?: boolean;
  },
): Promise<Anatomy>;
