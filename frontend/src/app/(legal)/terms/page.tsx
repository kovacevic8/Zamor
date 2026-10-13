import type { Metadata } from "next";
import { LegalScreen } from "@/components/legal/LegalScreen";

export const metadata: Metadata = { title: "Terms of use" };

export default function TermsPage() {
  return <LegalScreen kind="terms" />;
}
