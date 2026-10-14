import type { Metadata } from "next";
import { Suspense } from "react";
import { BodyScreen } from "@/components/load/BodyScreen";
import { WeekSkeleton } from "@/components/today/BodyThisWeek";

export const metadata: Metadata = { title: "Body" };

/** `BodyScreen` reads `?start=` with `useSearchParams`, which needs a Suspense boundary. */
export default function BodyPage() {
  return (
    <Suspense
      fallback={
        <WeekSkeleton label="Fetching this week" />
      }
    >
      <BodyScreen />
    </Suspense>
  );
}
