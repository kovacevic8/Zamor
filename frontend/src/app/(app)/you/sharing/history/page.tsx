import type { Metadata } from "next";
import { AccessHistoryScreen } from "@/components/sharing/AccessHistoryScreen";

export const metadata: Metadata = { title: "Who viewed what" };

export default function AccessHistoryPage() {
  return <AccessHistoryScreen />;
}
