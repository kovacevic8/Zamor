"use client";

import { GATE_TEXT, GATE_TITLE } from "@/lib/auth/copy";
import { ResendVerification } from "./ResendVerification";

/** API code of the gated actions (sharing, guardian invite/redeem, connecting an app). */
export const EMAIL_NOT_VERIFIED = "email_not_verified";

/**
 * Shown in place of an error when a gated action answers `403 email_not_verified`: what to do,
 * and a button to send the link again. A note, not an alarm: nothing went wrong.
 */
export function EmailGateNotice() {
  return (
    <div role="alert" className="flex flex-col gap-2 rounded-lg border border-border bg-primary-soft px-4 py-3 text-sm" data-testid="email-gate">
      <p className="font-semibold">{GATE_TITLE}</p>
      <p>{GATE_TEXT}</p>
      <ResendVerification />
    </div>
  );
}
