import type { Metadata } from "next";
import { ConfirmEmailChangeScreen } from "@/components/auth/ConfirmEmailChangeScreen";

/** The emailed email-change link (`#token=...`). Works signed in or out. */
export const metadata: Metadata = { title: "Change your email", referrer: "no-referrer" };

export default function ConfirmEmailChangePage() {
  return <ConfirmEmailChangeScreen />;
}
