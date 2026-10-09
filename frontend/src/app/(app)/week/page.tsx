import type { Metadata } from "next";
import { Suspense } from "react";
import { WeekScreen } from "@/components/load/WeekScreen";
import { Spinner } from "@/components/ui";

export const metadata: Metadata = { title: "Week" };

/** `WeekScreen` reads `?start=` with `useSearchParams`, which needs a Suspense boundary. */
export default function WeekPage() {
  return (
    <Suspense
      fallback={
        <div className="flex justify-center py-10">
          <Spinner label="Fetching this week" />
        </div>
      }
    >
      <WeekScreen />
    </Suspense>
  );
}
