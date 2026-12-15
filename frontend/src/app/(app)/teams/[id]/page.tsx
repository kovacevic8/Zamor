import type { Metadata } from "next";
import { TeamScreen } from "@/components/teams/TeamScreen";

export const metadata: Metadata = { title: "Team" };

export default async function TeamPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <TeamScreen teamId={id} />;
}
