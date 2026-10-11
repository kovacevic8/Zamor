import { cn } from "@/lib/cn";
import { SURFACE_ADJUSTED_NOTE } from "@/lib/tennis/copy";

/**
 * Engine 0.3.1 `surface_adjusted` (docs/LOAD_MODEL.md sections 6.9 and 7.4): a small neutral
 * line next to a region total or the week when some of the estimate includes a surface
 * multiplier, which is an unreviewed expert estimate. Text only, never a colour or a level.
 */
export function SurfaceAdjustedNote({ adjusted, className }: { adjusted: boolean | undefined; className?: string }) {
  if (!adjusted) return null;
  return (
    <span className={cn("block text-xs text-muted", className)} data-testid="surface-adjusted-note">
      {SURFACE_ADJUSTED_NOTE}
    </span>
  );
}
