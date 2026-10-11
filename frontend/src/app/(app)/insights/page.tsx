import type { Metadata } from "next";
import { InsightsScreen } from "@/components/insights/InsightsScreen";

export const metadata: Metadata = { title: "Patterns in your data" };

export default function InsightsPage() {
  return <InsightsScreen />;
}
