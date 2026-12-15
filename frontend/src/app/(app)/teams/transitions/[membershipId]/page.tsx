import type { Metadata } from "next";
import { TransitionReportScreen } from "@/components/teams/TransitionReport";

export const metadata: Metadata = { title: "What changed" };

export default async function TransitionReportPage({ params }: { params: Promise<{ membershipId: string }> }) {
  const { membershipId } = await params;
  return <TransitionReportScreen membershipId={membershipId} />;
}
