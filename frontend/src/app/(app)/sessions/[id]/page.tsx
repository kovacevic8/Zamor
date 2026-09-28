import type { Metadata } from "next";
import { SessionDetailScreen } from "@/components/session/SessionDetailScreen";

export const metadata: Metadata = { title: "Session" };

export default async function SessionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <SessionDetailScreen id={id} />;
}
