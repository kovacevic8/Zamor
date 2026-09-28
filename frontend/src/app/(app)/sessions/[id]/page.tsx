import type { Metadata } from "next";
import { EmptyState } from "@/components/ui";

export const metadata: Metadata = { title: "Session" };

export default async function SessionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <>
      <h1 className="mb-4 text-2xl font-bold tracking-tight">Session</h1>
      <EmptyState
        title="Coming in the next step"
        description={`Details and corrections for session ${id} will appear here.`}
      />
    </>
  );
}
