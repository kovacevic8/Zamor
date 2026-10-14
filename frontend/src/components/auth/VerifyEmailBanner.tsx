"use client";

import { useOptionalUser } from "@/components/layout/AthleteProvider";
import { VERIFY_BANNER_TEXT } from "@/lib/auth/copy";
import { ResendVerification } from "./ResendVerification";

/**
 * The app shell's reminder while the account's email is not confirmed (`user.email_verified`
 * false). Logging and the athlete's own data work without it; sharing, guardian links and
 * connecting apps wait for it (`403 email_not_verified`). Nothing renders while `/auth/me` loads
 * or once the email is confirmed.
 */
export function VerifyEmailBanner() {
  const user = useOptionalUser();
  if (!user || user.email_verified) return null;
  return (
    <aside
      aria-label="Confirm your email"
      className="mx-auto mt-2 flex w-full max-w-lg flex-col gap-2 px-4 lg:max-w-[1100px] lg:px-8 lg:pt-4"
      data-testid="verify-email-banner"
    >
      <div className="flex flex-col gap-2 rounded-card border border-border bg-primary-soft px-4 py-3">
        <p className="text-sm font-semibold">{VERIFY_BANNER_TEXT}</p>
        <ResendVerification />
      </div>
    </aside>
  );
}
