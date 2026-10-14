"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button, ErrorMessage, Input, Spinner } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { confirmPasswordReset } from "@/lib/api/endpoints";
import {
  LINK_INVALID_TEXT,
  LINK_INVALID_TITLE,
  NEW_PASSWORD_LABEL,
  RESET_ASK_NEW,
  RESET_FAILED,
  RESET_INTRO,
  RESET_SUBMIT,
  RESET_TITLE,
} from "@/lib/auth/copy";
import { LinkResult } from "./LinkResult";
import { useLinkToken } from "./useEmailLink";
import { PASSWORD_MAX, PASSWORD_MIN, validatePassword } from "./validation";

/** Where a completed reset lands: every device was signed out (this browser's cookie too). */
export const AFTER_RESET_PATH = "/login?reset=1";

/**
 * `/reset-password#token=...`: choose a new password (`POST /auth/password-reset/confirm`). The
 * token is read from the fragment once and kept in memory only. On success every device is signed
 * out, so the athlete goes to log in with a note. An unusable link points to /forgot-password.
 */
export function ResetPasswordScreen() {
  const router = useRouter();
  const token = useLinkToken();
  const [error, setError] = useState<string | undefined>(undefined);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [invalidLink, setInvalidLink] = useState(false);
  const [pending, setPending] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    const input = event.currentTarget.elements.namedItem("new_password") as HTMLInputElement;
    const invalid = validatePassword(input.value);
    setError(invalid);
    setSubmitError(null);
    if (invalid) {
      input.focus();
      return;
    }
    setPending(true);
    try {
      await confirmPasswordReset({ token, new_password: input.value });
    } catch (cause) {
      setPending(false);
      if (isApiError(cause) && cause.code === "invalid_token") setInvalidLink(true);
      else if (isApiError(cause) && cause.code === "validation_error") {
        setError(cause.fieldErrors.new_password ?? cause.message);
        input.focus();
      } else if (isApiError(cause) && cause.code === "network_error") setSubmitError(cause.message);
      else setSubmitError(RESET_FAILED);
      return;
    }
    router.replace(AFTER_RESET_PATH);
    router.refresh();
  }

  if (token === undefined) {
    return (
      <div className="flex justify-center py-6">
        <Spinner label="Opening your link" />
      </div>
    );
  }
  if (token === null || invalidLink) {
    return (
      <LinkResult title={LINK_INVALID_TITLE} tone="error" action={{ href: "/forgot-password", label: RESET_ASK_NEW }} testId="reset-invalid">
        <p>{LINK_INVALID_TEXT}</p>
      </LinkResult>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-[28px] leading-tight font-black tracking-tight italic">{RESET_TITLE}</h1>
      <p className="text-sm text-muted">{RESET_INTRO}</p>
      <form noValidate onSubmit={(event) => void handleSubmit(event)} className="flex flex-col gap-5">
        <Input
          id="reset-new-password"
          name="new_password"
          type="password"
          label={NEW_PASSWORD_LABEL}
          hint={`${PASSWORD_MIN} to ${PASSWORD_MAX} characters.`}
          autoComplete="new-password"
          minLength={PASSWORD_MIN}
          maxLength={PASSWORD_MAX}
          required
          error={error}
          onChange={() => setError(undefined)}
        />
        {submitError ? <ErrorMessage>{submitError}</ErrorMessage> : null}
        <Button type="submit" loading={pending} fullWidth>
          {RESET_SUBMIT}
        </Button>
      </form>
      <p className="text-center text-sm">
        <Link href="/forgot-password" className="inline-flex min-h-11 items-center font-semibold text-primary underline-offset-2 hover:underline">
          {RESET_ASK_NEW}
        </Link>
      </p>
    </div>
  );
}
