import type { Metadata } from "next";
import { Suspense } from "react";
import { BodyScreen } from "@/components/load/BodyScreen";
import { Spinner } from "@/components/ui";

export const metadata: Metadata = { title: "Body" };

/** `BodyScreen` reads `?start=` with `useSearchParams`, which needs a Suspense boundary. */
export default function BodyPage() {
  return (
    <Suspense
      fallback={
        <div className="flex justify-center py-10">
          <Spinner label="Fetching this week" />
        </div>
      }
    >
      <BodyScreen />
    </Suspense>
  );
}
