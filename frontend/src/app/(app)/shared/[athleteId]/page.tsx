import type { Metadata } from "next";
import { SharedAthleteScreen } from "@/components/sharing/SharedAthleteScreen";

export const metadata: Metadata = { title: "Shared with you" };

export default async function SharedAthletePage({ params }: { params: Promise<{ athleteId: string }> }) {
  const { athleteId } = await params;
  return <SharedAthleteScreen athleteId={athleteId} />;
}
