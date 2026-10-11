import type { Metadata } from "next";
import { Suspense } from "react";
import { DigestScreen } from "@/components/planning/DigestScreen";
import { Spinner } from "@/components/ui";

export const metadata: Metadata = { title: "Weekly overview" };

/** `DigestScreen` reads `?start=` with `useSearchParams`, which needs a Suspense boundary. */
export default function DigestPage() {
  return (
    <Suspense
      fallback={
        <div className="flex justify-center py-10">
          <Spinner label="Fetching the weekly overview" />
        </div>
      }
    >
      <DigestScreen />
    </Suspense>
  );
}
