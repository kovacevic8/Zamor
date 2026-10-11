import type { Metadata } from "next";
import { YouScreen } from "@/components/you/YouScreen";

export const metadata: Metadata = { title: "You" };

export default function YouPage() {
  return <YouScreen />;
}
