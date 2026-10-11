"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { todayIso } from "@/components/auth/validation";
import { Button, EmptyState, ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import { cn } from "@/lib/cn";
import {
  BACK_TO_SHARED,
  SHARED_NOT_FOUND_DESCRIPTION,
  SHARED_NOT_FOUND_TITLE,
  SHARED_READ_ONLY_NOTE,
  SHARED_VIEW_LABEL,
  categoryLabel,
  sharedBanner,
  type SharableCategory,
} from "@/lib/sharing/copy";
import { orderedCategories } from "@/lib/sharing/grantForm";
import { useSharedAthletes } from "@/lib/sharing/hooks";
import { useHydrated } from "@/lib/useHydrated";
import { SharedLoadView, SharedMatchesView, SharedSessionsView, SharedSorenessView, SharedWellnessView } from "./SharedViews";

const VIEWS: Record<SharableCategory, typeof SharedLoadView> = {
  training: SharedSessionsView,
  load: SharedLoadView,
  wellness: SharedWellnessView,
  soreness: SharedSorenessView,
  matches: SharedMatchesView,
};

function BackLink() {
  return (
    <Link href="/shared" className="inline-flex min-h-11 items-center self-start text-sm font-semibold text-primary underline-offset-2 hover:underline">
      <span aria-hidden="true">‹&nbsp;</span>
      {BACK_TO_SHARED}
    </Link>
  );
}

/**
 * One athlete's shared data (`/shared/[athleteId]`), read-only, one granted category at a time
 * (only the open category is fetched, so the athlete's "who viewed what" lists what was looked
 * at). A banner says the views are recorded and visible to them. No messaging, no comments. Any
 * denial (revoked, expired, pending, another category) shows the same calm "nothing to show".
 */
export function SharedAthleteScreen({ athleteId }: { athleteId: string }) {
  const hydrated = useHydrated();
  const today = hydrated ? todayIso() : null;
  const athletes = useSharedAthletes();
  const [chosen, setChosen] = useState<SharableCategory | null>(null);
  const [notShared, setNotShared] = useState(false);
  const handleNotShared = useCallback(() => setNotShared(true), []);

  const athlete = athletes.data?.items.find((item) => item.athlete_id === athleteId) ?? null;
  const categories = athlete ? orderedCategories(athlete.categories) : [];
  const current = chosen && categories.includes(chosen) ? chosen : (categories[0] ?? null);

  if (athletes.loading) return <Spinner label="Fetching what they share" />;
  if (athletes.error) {
    return (
      <div className="flex flex-col gap-3">
        <BackLink />
        <ErrorMessage>{athletes.error}</ErrorMessage>
        <div>
          <Button variant="secondary" onClick={athletes.reload}>
            Try again
          </Button>
        </div>
      </div>
    );
  }
  if (!athlete || current === null || notShared) {
    return (
      <div className="flex flex-col gap-4" data-testid="shared-not-found">
        <BackLink />
        <PageTitle>{SHARED_NOT_FOUND_TITLE}</PageTitle>
        <EmptyState title={SHARED_NOT_FOUND_TITLE} description={SHARED_NOT_FOUND_DESCRIPTION} />
      </div>
    );
  }

  const View = VIEWS[current];
  return (
    <div className="flex flex-col gap-4">
      <BackLink />
      <PageTitle>{athlete.display_name}</PageTitle>
      <p className="rounded-card bg-primary-soft px-4 py-3 text-sm font-semibold" role="note" data-testid="shared-banner">
        {sharedBanner(athlete.display_name)}
      </p>
      <p className="text-xs text-muted">{SHARED_READ_ONLY_NOTE}</p>
      {categories.length > 1 ? (
        <div role="group" aria-label={SHARED_VIEW_LABEL} className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1">
          {categories.map((category) => (
            <button
              key={category}
              type="button"
              aria-pressed={category === current}
              onClick={() => setChosen(category)}
              className={cn(
                "inline-flex min-h-11 shrink-0 items-center rounded-chip border px-4 text-sm",
                category === current ? "border-primary bg-primary-soft font-semibold" : "border-border bg-surface hover:bg-surface-muted",
              )}
            >
              {categoryLabel(category)}
            </button>
          ))}
        </div>
      ) : null}
      <section aria-labelledby="shared-view-heading" className="flex flex-col gap-3">
        <h2 id="shared-view-heading" className="text-lg font-bold">
          {categoryLabel(current)}
        </h2>
        <View key={current} athleteId={athlete.athlete_id} today={today} onNotShared={handleNotShared} />
      </section>
    </div>
  );
}
