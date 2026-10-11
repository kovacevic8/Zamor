import type { Metadata } from "next";
import { PlansScreen } from "@/components/planning/PlansScreen";

export const metadata: Metadata = { title: "Plans" };

export default function PlansPage() {
  return <PlansScreen />;
}
