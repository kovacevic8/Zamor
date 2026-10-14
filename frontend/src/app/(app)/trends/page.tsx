import type { Metadata } from "next";
import { Suspense } from "react";
import { TrendsScreen } from "@/components/load/TrendsScreen";
import { WeekSkeleton } from "@/components/today/BodyThisWeek";

export const metadata: Metadata = { title: "Trends" };

/** `TrendsScreen` reads `?start=` with `useSearchParams`, which needs a Suspense boundary. */
export default function TrendsPage() {
  return (
    <Suspense
      fallback={
        <WeekSkeleton label="Fetching this week" />
      }
    >
      <TrendsScreen />
    </Suspense>
  );
}
