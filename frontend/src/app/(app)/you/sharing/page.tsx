import type { Metadata } from "next";
import { SharingScreen } from "@/components/sharing/SharingScreen";

export const metadata: Metadata = { title: "Sharing" };

export default function SharingPage() {
  return <SharingScreen />;
}
