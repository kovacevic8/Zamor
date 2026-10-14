"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Button, ErrorMessage, Input } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { requestPasswordReset } from "@/lib/api/endpoints";
import {
  BACK_TO_LOGIN,
  FORGOT_FAILED,
  FORGOT_INTRO,
  FORGOT_SENT_TEXT,
  FORGOT_SENT_TITLE,
  FORGOT_SUBMIT,
  FORGOT_TITLE,
  TOO_MANY_EMAILS,
} from "@/lib/auth/copy";
import { retryHint } from "./SubmitErrorMessage";
import { normalizeEmail, validateEmail } from "./validation";

const LINK_CLASS = "inline-flex min-h-11 items-center font-semibold text-primary underline-offset-2 hover:underline";

/**
 * `/forgot-password`: asks for a reset link (`POST /auth/password-reset/request`). The answer is
 * always the same `202`, so the screen never says whether an account uses the address.
 */
export function ForgotPasswordScreen() {
  const [error, setError] = useState<string | undefined>(undefined);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [sent, setSent] = useState(false);
  const sentHeading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (sent) sentHeading.current?.focus();
  }, [sent]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const input = event.currentTarget.elements.namedItem("email") as HTMLInputElement;
    const invalid = validateEmail(input.value);
    setError(invalid);
    setSubmitError(null);
    if (invalid) {
      input.focus();
      return;
    }
    setPending(true);
    try {
      await requestPasswordReset({ email: normalizeEmail(input.value) });
      setSent(true);
    } catch (cause) {
      if (isApiError(cause) && cause.code === "rate_limited") {
        const hint = retryHint(cause.retryAfter);
        setSubmitError(hint ? `${TOO_MANY_EMAILS} ${hint}` : TOO_MANY_EMAILS);
      } else if (isApiError(cause) && cause.code === "network_error") {
        setSubmitError(cause.message);
      } else if (isApiError(cause) && cause.code === "validation_error") {
        setError(cause.fieldErrors.email ?? cause.message);
      } else {
        setSubmitError(FORGOT_FAILED);
      }
    } finally {
      setPending(false);
    }
  }

  if (sent) {
    return (
      <div className="flex flex-col gap-4" data-testid="forgot-sent">
        <h1 ref={sentHeading} tabIndex={-1} className="text-[28px] leading-tight font-black tracking-tight italic">
          {FORGOT_SENT_TITLE}
        </h1>
        <p className="text-sm">{FORGOT_SENT_TEXT}</p>
        <p className="text-sm">
          <Link href="/login" className={LINK_CLASS}>
            {BACK_TO_LOGIN}
          </Link>
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-[28px] leading-tight font-black tracking-tight italic">{FORGOT_TITLE}</h1>
      <p className="text-sm text-muted">{FORGOT_INTRO}</p>
      <form noValidate onSubmit={(event) => void handleSubmit(event)} className="flex flex-col gap-5">
        <Input
          id="forgot-email"
          name="email"
          type="email"
          label="Email"
          autoComplete="email"
          autoCapitalize="none"
          inputMode="email"
          required
          error={error}
          onChange={() => setError(undefined)}
        />
        {submitError ? <ErrorMessage>{submitError}</ErrorMessage> : null}
        <Button type="submit" loading={pending} fullWidth>
          {FORGOT_SUBMIT}
        </Button>
      </form>
      <p className="text-center text-sm">
        <Link href="/login" className={LINK_CLASS}>
          {BACK_TO_LOGIN}
        </Link>
      </p>
    </div>
  );
}
