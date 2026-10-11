import type { Metadata } from "next";
import { SharedAthletesScreen } from "@/components/sharing/SharedAthletesScreen";

export const metadata: Metadata = { title: "Shared with you" };

export default function SharedPage() {
  return <SharedAthletesScreen />;
}
