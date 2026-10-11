import type { Metadata } from "next";
import { RecoveryScreen } from "@/components/recovery/RecoveryScreen";

export const metadata: Metadata = { title: "Recovery" };

export default function RecoveryPage() {
  return <RecoveryScreen />;
}
