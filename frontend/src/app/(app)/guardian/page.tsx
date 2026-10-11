import type { Metadata } from "next";
import { GuardianScreen } from "@/components/sharing/GuardianScreen";

export const metadata: Metadata = { title: "Guardian" };

export default function GuardianPage() {
  return <GuardianScreen />;
}
