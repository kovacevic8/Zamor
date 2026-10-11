"use client";

import Link from "next/link";
import { WORKOUTS_TO_REVIEW_HINT, workoutsToReviewLabel } from "@/lib/integrations/copy";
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
      className="flex min-h-11 items-center justify-between gap-2 rounded-card bg-surface px-4 py-3 text-sm shadow-card hover:bg-surface-muted"
      data-testid="workouts-to-review"
    >
      <span className="flex flex-col">
        <span className="font-semibold">{workoutsToReviewLabel(count)}</span>
        <span className="text-muted">{WORKOUTS_TO_REVIEW_HINT}</span>
      </span>
      <span aria-hidden="true">›</span>
    </Link>
  );
}
