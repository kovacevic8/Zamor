import type { Sport } from "@/lib/api/types";

const PATHS: Partial<Record<Sport, React.ReactNode>> = {
  // A ball with its two seams.
  tennis: (
    <>
      <circle cx="12" cy="12" r="8" />
      <path d="M6.3 6.4c2.8 3 2.8 8.2 0 11.2M17.7 6.4c-2.8 3-2.8 8.2 0 11.2" />
    </>
  ),
  // Three lanes.
  running: <path d="M5 19l5-14M11 19l5-14M17 19l3-8" />,
  track_field: <path d="M5 19l5-14M11 19l5-14M17 19l3-8" />,
  // A barbell.
  strength: <path d="M4 9v6M7 7v10M17 7v10M20 9v6M7 12h10" />,
};

/** Any other sport: a pulse line. */
const FALLBACK = <path d="M3 12h4l2.5-6 4 12 2.5-6h5" />;

/**
 * The small line icon of a sport in a list item's icon tile (design/zamor-handoff `.ico`).
 * Decorative: the sport's name is always printed beside it. Sized and stroked by `.app-item-icon`.
 */
export function SportIcon({ sport }: { sport: Sport | string | null | undefined }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      {(sport ? PATHS[sport as Sport] : undefined) ?? FALLBACK}
    </svg>
  );
}
