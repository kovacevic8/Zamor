import type { Metadata } from "next";
import { Suspense } from "react";
import { SharedAthleteScreen } from "@/components/sharing/SharedAthleteScreen";
import { Spinner } from "@/components/ui";

export const metadata: Metadata = { title: "Shared with you" };

/** `SharedAthleteScreen` reads `?tab=` with `useSearchParams`, which needs a Suspense boundary. */
export default async function SharedAthletePage({ params }: { params: Promise<{ athleteId: string }> }) {
  const { athleteId } = await params;
  return (
    <Suspense fallback={<Spinner label="Fetching what they share" />}>
      <SharedAthleteScreen athleteId={athleteId} />
    </Suspense>
  );
}
