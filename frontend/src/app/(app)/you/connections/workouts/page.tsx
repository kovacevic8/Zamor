import type { Metadata } from "next";
import { WorkoutsReviewScreen } from "@/components/integrations/WorkoutsReviewScreen";

export const metadata: Metadata = { title: "Review workouts" };

export default function WorkoutsReviewPage() {
  return <WorkoutsReviewScreen />;
}
