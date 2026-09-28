import type { Metadata } from "next";
import { EmptyState } from "@/components/ui";

export const metadata: Metadata = { title: "Today" };

export default function TodayPage() {
  return (
    <>
      <h1 className="mb-4 text-2xl font-bold tracking-tight">What did you do today?</h1>
      <EmptyState
        title="Coming in the next step"
        description="Describe your training in your own words, review what we understood, and save it."
      />
    </>
  );
}
