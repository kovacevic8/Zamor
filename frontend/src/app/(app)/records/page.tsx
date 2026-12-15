import type { Metadata } from "next";
import { MyRecordScreen } from "@/components/records/MyRecordScreen";

export const metadata: Metadata = { title: "Your record" };

export default function RecordsPage() {
  return <MyRecordScreen />;
}
