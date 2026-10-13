"use client";

import { useCallback, useState } from "react";
import { useOptionalUser, useRefreshAthlete } from "@/components/layout/AthleteProvider";
import { Button } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { resendVerification } from "@/lib/api/endpoints";
import { EMAIL_UNAVAILABLE, RESEND_FAILED, RESEND_LABEL, TOO_MANY_EMAILS, resendSent } from "@/lib/auth/copy";
import { cn } from "@/lib/cn";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

export type ResendResult = { kind: "sent" | "error"; text: string };

/** The message for a failed `POST /auth/resend-verification` (switches on `code`). */
export function resendErrorText(error: unknown): string {
  if (!isApiError(error)) return RESEND_FAILED;
  if (error.code === "rate_limited") return TOO_MANY_EMAILS;
  if (error.code === "email_unavailable") return EMAIL_UNAVAILABLE;
  return error.code === "network_error" ? error.message : RESEND_FAILED;
}

/**
 * `POST /auth/resend-verification` with its result. After a success `GET /auth/me` is read
 * again, so a banner disappears when the email was confirmed in another tab meanwhile.
 */
export function useResendVerification(): { resend: () => Promise<void>; busy: boolean; result: ResendResult | null } {
  const user = useOptionalUser();
  const refresh = useRefreshAthlete();
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ResendResult | null>(null);
  const email = user?.email ?? null;

  const resend = useCallback(async () => {
    setBusy(true);
    setResult(null);
    try {
      await resendVerification();
      setResult({ kind: "sent", text: resendSent(email) });
      refresh();
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      setResult({ kind: "error", text: resendErrorText(error) });
    } finally {
      setBusy(false);
    }
  }, [email, refresh, redirectIfUnauthorized]);

  return { resend, busy, result };
}

/**
 * "Resend email" plus what happened. The outcome is a polite live region (a success) or an
 * alert (a failure); it is only rendered once there is something to say.
 */
export function ResendVerification({ className, testId }: { className?: string; testId?: string }) {
  const { resend, busy, result } = useResendVerification();
  return (
    <div className={cn("flex flex-col gap-2", className)} data-testid={testId}>
      <div>
        <Button variant="secondary" loading={busy} onClick={() => void resend()}>
          {RESEND_LABEL}
        </Button>
      </div>
      {result ? (
        <p role={result.kind === "sent" ? "status" : "alert"} className="text-sm" data-testid="resend-result">
          {result.text}
        </p>
      ) : null}
    </div>
  );
}
