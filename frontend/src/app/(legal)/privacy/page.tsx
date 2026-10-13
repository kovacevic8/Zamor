import type { Metadata } from "next";
import { LegalScreen } from "@/components/legal/LegalScreen";

export const metadata: Metadata = { title: "Privacy notice" };

export default function PrivacyPage() {
  return <LegalScreen kind="privacy" />;
}
