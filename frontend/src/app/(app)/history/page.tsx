import type { Metadata } from "next";
import { EmptyState } from "@/components/ui";

export const metadata: Metadata = { title: "History" };

export default function HistoryPage() {
  return (
    <>
      <h1 className="mb-4 text-2xl font-bold tracking-tight">History</h1>
      <EmptyState
        title="Coming in the next step"
        description="Your saved sessions will be listed here, newest first."
      />
    </>
  );
}
