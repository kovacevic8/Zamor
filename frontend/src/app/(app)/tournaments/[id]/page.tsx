import type { Metadata } from "next";
import { TournamentDetailScreen } from "@/components/tennis/TournamentDetailScreen";

export const metadata: Metadata = { title: "Tournament" };

export default async function TournamentPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <TournamentDetailScreen id={id} />;
}
