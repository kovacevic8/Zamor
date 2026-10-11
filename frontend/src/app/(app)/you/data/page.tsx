import type { Metadata } from "next";
import { DataScreen } from "@/components/account/DataScreen";

export const metadata: Metadata = { title: "Your data" };

export default function DataPage() {
  return <DataScreen />;
}
