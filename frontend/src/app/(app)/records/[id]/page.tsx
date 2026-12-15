import type { Metadata } from "next";
import { RecordDetailScreen } from "@/components/records/RecordDetailScreen";

export const metadata: Metadata = { title: "Record" };

export default async function RecordPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <RecordDetailScreen id={id} />;
}
