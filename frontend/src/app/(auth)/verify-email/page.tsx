import type { Metadata } from "next";
import { VerifyEmailScreen } from "@/components/auth/VerifyEmailScreen";

/** The emailed confirmation link (`#token=...`). Works signed in or out. */
export const metadata: Metadata = { title: "Confirm your email", referrer: "no-referrer" };

export default function VerifyEmailPage() {
  return <VerifyEmailScreen />;
}
