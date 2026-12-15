"use client";

import Link from "next/link";
import { workoutsToReviewLabel } from "@/lib/integrations/copy";
import { useWorkouts } from "@/lib/integrations/hooks";

/**
 * Today's "N workouts to review" row (Phase 6): shown only while imported workouts wait for the
 * athlete; neutral, no badge colour. A failed count just hides the row.
 */
export function WorkoutsToReviewLink() {
  const workouts = useWorkouts("unreviewed", 1);
  const count = workouts.data?.total ?? 0;
  if (count === 0) return null;
  return (
    <Link
      href="/you/connections/workouts"
      className="app-item"
      data-testid="workouts-to-review"
    >
      <span className="app-item-icon">
        <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
          <path d="M12 4v10M8 10l4 4 4-4M5 19h14" />
        </svg>
      </span>
      <span className="app-item-title min-w-0 flex-1 font-medium">{workoutsToReviewLabel(count)}</span>
      <svg className="app-chevron" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
        <path d="M6 3l5 5-5 5" />
      </svg>
    </Link>
  );
}
