import type { Metadata } from "next";
import { Suspense } from "react";
import { TrendsScreen } from "@/components/load/TrendsScreen";
import { Spinner } from "@/components/ui";

export const metadata: Metadata = { title: "Trends" };

/** `TrendsScreen` reads `?start=` with `useSearchParams`, which needs a Suspense boundary. */
export default function TrendsPage() {
  return (
    <Suspense
      fallback={
        <div className="flex justify-center py-10">
          <Spinner label="Fetching this week" />
        </div>
      }
    >
      <TrendsScreen />
    </Suspense>
  );
}
