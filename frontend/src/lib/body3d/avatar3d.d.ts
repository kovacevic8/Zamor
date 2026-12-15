/** Types for the 3D body ported from the VITAL app (`avatar3d.js`). */
export type AvatarLook = { mode?: "glow" | "skin" | "data"; skin?: number; variant?: "male" | "female" };
export type AvatarView = "front" | "back" | "left" | "right" | "top";
export type Avatar = {
  /** Region name (the mesh's own names, e.g. "quad") -> 0..1 relative value; labels for the hover tip. */
  setValues(values: Record<string, number>, labels?: Record<string, string>): void;
  setLook(look: AvatarLook): void;
  select(region: string | null): void;
  view(view: AvatarView): void;
  zoom(factor: number): void;
  autoRotate(on?: boolean): boolean;
  reset(): void;
  /** Renders one frame now and returns it as a PNG data URL. */
  snapshot(): string;
  destroy(): void;
};
export function webglAvailable(): boolean;
export function mountAvatar(
  host: HTMLElement,
  options?: { onSelect?: (region: string | null) => void; onHover?: (region: string | null) => void; variant?: "male" | "female"; skin?: number; mode?: "glow" | "skin" | "data" },
): Promise<Avatar>;
export function glowColor(t: number): [number, number, number];
export const GLOW_BASE: [number, number, number];
export function rgbCss(rgb: readonly number[]): string;
