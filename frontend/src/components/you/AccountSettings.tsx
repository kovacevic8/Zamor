"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ResendVerification } from "@/components/auth/ResendVerification";
import { retryHint } from "@/components/auth/SubmitErrorMessage";
import { DISPLAY_NAME_MAX, normalizeEmail, validateDisplayName, validateEmail } from "@/components/auth/validation";
import { useOptionalAthlete, useOptionalUser, useRefreshAthlete } from "@/components/layout/AthleteProvider";
import { Button, ErrorMessage, Input } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { changeEmail, updateProfile } from "@/lib/api/endpoints";
import {
  ACCOUNT_HEADING,
  CANCEL_LABEL,
  CHANGE_EMAIL_FAILED,
  CHANGE_EMAIL_HEADING,
  CHANGE_EMAIL_OPEN,
  CHANGE_EMAIL_RATE_LIMITED,
  CHANGE_EMAIL_SUBMIT,
  CURRENT_PASSWORD_HINT,
  CURRENT_PASSWORD_LABEL,
  DISPLAY_NAME_NOT_ALLOWED,
  EMAIL_CONFIRMED,
  EMAIL_LABEL,
  EMAIL_NOT_CONFIRMED,
  EMAIL_UNCHANGED,
  NAME_FAILED,
  NAME_HINT,
  NAME_LABEL,
  NAME_SAVE,
  NAME_SAVED,
  NEW_EMAIL_LABEL,
  TOO_MANY_EMAILS,
  WRONG_PASSWORD,
  changeEmailSent,
} from "@/lib/auth/copy";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

/** The `/you#account` anchor the emailed-link pages point to. */
export const ACCOUNT_ANCHOR_ID = "account";

const PILL = "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold";

type ChangeErrors = { newEmail?: string; password?: string; form?: string };

/** `POST /auth/change-email`: a form behind "Change email"; nothing changes until the emailed link is opened. */
function ChangeEmail({ currentEmail }: { currentEmail: string }) {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [open, setOpen] = useState(false);
  const [errors, setErrors] = useState<ChangeErrors>({});
  const [pending, setPending] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const firstInput = useRef<HTMLInputElement>(null);
  const openButton = useRef<HTMLButtonElement>(null);
  const sentRef = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    if (open) firstInput.current?.focus();
  }, [open]);
  useEffect(() => {
    if (sentTo) sentRef.current?.focus();
  }, [sentTo]);

  function close() {
    setOpen(false);
    setErrors({});
    // Back to the button that opened the form (after it re-renders).
    window.setTimeout(() => openButton.current?.focus(), 0);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const newEmailInput = form.elements.namedItem("new_email") as HTMLInputElement;
    const passwordInput = form.elements.namedItem("password") as HTMLInputElement;
    const newEmail = normalizeEmail(newEmailInput.value);
    const found: ChangeErrors = {
      newEmail: validateEmail(newEmailInput.value) ?? (newEmail === currentEmail ? EMAIL_UNCHANGED : undefined),
      password: passwordInput.value.length === 0 ? "Enter your password." : undefined,
    };
    setErrors(found);
    if (found.newEmail) return newEmailInput.focus();
    if (found.password) return passwordInput.focus();

    setPending(true);
    try {
      await changeEmail({ new_email: newEmail, password: passwordInput.value });
    } catch (cause) {
      setPending(false);
      if (redirectIfUnauthorized(cause)) return;
      const code = isApiError(cause) ? cause.code : "";
      if (code === "wrong_password") {
        setErrors({ password: WRONG_PASSWORD });
        passwordInput.focus();
      } else if (code === "email_unchanged") {
        setErrors({ newEmail: EMAIL_UNCHANGED });
        newEmailInput.focus();
      } else if (code === "validation_error" && isApiError(cause)) {
        setErrors({ newEmail: cause.fieldErrors.new_email, password: cause.fieldErrors.password, form: cause.message });
      } else if (code === "rate_limited" && isApiError(cause)) {
        // The password check shares the login limiter; the link limit is per hour.
        const base = cause.message.startsWith("Too many emails") ? TOO_MANY_EMAILS : CHANGE_EMAIL_RATE_LIMITED;
        const hint = retryHint(cause.retryAfter);
        setErrors({ form: hint ? `${base} ${hint}` : base });
      } else if (code === "network_error" && isApiError(cause)) {
        setErrors({ form: cause.message });
      } else {
        setErrors({ form: CHANGE_EMAIL_FAILED });
      }
      return;
    }
    setPending(false);
    setOpen(false);
    setErrors({});
    setSentTo(newEmail);
  }

  return (
    <div className="flex flex-col gap-3">
      {sentTo ? (
        <p ref={sentRef} tabIndex={-1} role="status" className="rounded-lg border border-border bg-primary-soft px-4 py-3 text-sm" data-testid="change-email-sent">
          {changeEmailSent(sentTo)}
        </p>
      ) : null}
      {open ? (
        <form
          noValidate
          onSubmit={(event) => void handleSubmit(event)}
          aria-labelledby="change-email-heading"
          className="flex flex-col gap-4 rounded-card bg-surface p-4 shadow-card"
          data-testid="change-email-form"
        >
          <h3 id="change-email-heading" className="text-base font-bold">
            {CHANGE_EMAIL_HEADING}
          </h3>
          <Input
            ref={firstInput}
            id="change-email-new"
            name="new_email"
            type="email"
            label={NEW_EMAIL_LABEL}
            autoComplete="email"
            autoCapitalize="none"
            inputMode="email"
            required
            error={errors.newEmail}
            onChange={() => setErrors((current) => ({ ...current, newEmail: undefined, form: undefined }))}
          />
          <Input
            id="change-email-password"
            name="password"
            type="password"
            label={CURRENT_PASSWORD_LABEL}
            hint={CURRENT_PASSWORD_HINT}
            autoComplete="current-password"
            required
            error={errors.password}
            onChange={() => setErrors((current) => ({ ...current, password: undefined, form: undefined }))}
          />
          {errors.form ? <ErrorMessage>{errors.form}</ErrorMessage> : null}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" loading={pending}>
              {CHANGE_EMAIL_SUBMIT}
            </Button>
            <Button variant="secondary" disabled={pending} onClick={close}>
              {CANCEL_LABEL}
            </Button>
          </div>
        </form>
      ) : (
        <div>
          <Button ref={openButton} variant="secondary" onClick={() => setOpen(true)}>
            {CHANGE_EMAIL_OPEN}
          </Button>
        </div>
      )}
    </div>
  );
}

/** `PATCH /auth/profile {display_name}`; a name with contact details is refused (`display_name_not_allowed`). */
function DisplayNameSetting({ current }: { current: string }) {
  const refresh = useRefreshAthlete();
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [value, setValue] = useState<string | null>(null);
  const [error, setError] = useState<string | undefined>(undefined);
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [saved, setSaved] = useState(false);
  const name = value ?? current;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const input = event.currentTarget.elements.namedItem("display_name") as HTMLInputElement;
    const invalid = validateDisplayName(name);
    setError(invalid);
    setFormError(null);
    setSaved(false);
    if (invalid) return input.focus();
    setPending(true);
    let savedName: string;
    try {
      savedName = (await updateProfile({ display_name: name.trim() })).athlete.display_name;
    } catch (cause) {
      setPending(false);
      if (redirectIfUnauthorized(cause)) return;
      if (isApiError(cause) && cause.code === "display_name_not_allowed") {
        setError(DISPLAY_NAME_NOT_ALLOWED);
        input.focus();
      } else if (isApiError(cause) && cause.code === "validation_error") {
        setError(cause.fieldErrors.display_name ?? cause.message);
        input.focus();
      } else if (isApiError(cause) && cause.code === "network_error") {
        setFormError(cause.message);
      } else {
        setFormError(NAME_FAILED);
      }
      return;
    }
    setPending(false);
    // Keep showing the name the API stored. Falling back to `current` here would flash the old
    // name until the `GET /auth/me` refresh below lands (that race made the field jump back).
    setValue(savedName);
    setSaved(true);
    refresh();
  }

  return (
    <form noValidate onSubmit={(event) => void handleSubmit(event)} className="flex flex-col gap-3" data-testid="display-name-form">
      <Input
        id="account-display-name"
        name="display_name"
        label={NAME_LABEL}
        hint={NAME_HINT}
        autoComplete="name"
        maxLength={DISPLAY_NAME_MAX}
        value={name}
        error={error}
        onChange={(event) => {
          setValue(event.target.value);
          setError(undefined);
          setSaved(false);
        }}
      />
      {formError ? <ErrorMessage>{formError}</ErrorMessage> : null}
      {saved ? (
        <p role="status" className="text-sm" data-testid="display-name-saved">
          {NAME_SAVED}
        </p>
      ) : null}
      <div>
        <Button type="submit" variant="secondary" loading={pending}>
          {NAME_SAVE}
        </Button>
      </div>
    </form>
  );
}

/**
 * Account settings on /you (launch final): the email with whether it is confirmed (in words,
 * not only color), "Resend email" while it is not, "Change email" (password required; a link
 * goes to the new address) and the display name.
 */
export function AccountSettings() {
  const user = useOptionalUser();
  const athlete = useOptionalAthlete();

  return (
    <section id={ACCOUNT_ANCHOR_ID} aria-labelledby="account-heading" className="flex scroll-mt-16 flex-col gap-4" data-testid="account-settings">
      <h2 id="account-heading" className="text-lg font-bold">
        {ACCOUNT_HEADING}
      </h2>
      {user ? (
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-1">
            <p className="text-sm font-medium">{EMAIL_LABEL}</p>
            <div className="flex flex-wrap items-center gap-2">
              <span className="break-all text-base" data-testid="account-email">
                {user.email}
              </span>
              <span
                className={user.email_verified ? `${PILL} border-border bg-surface` : `${PILL} border-primary bg-primary-soft`}
                data-testid="account-email-status"
              >
                {user.email_verified ? EMAIL_CONFIRMED : EMAIL_NOT_CONFIRMED}
              </span>
            </div>
          </div>
          {user.email_verified ? null : <ResendVerification testId="account-resend" />}
          <ChangeEmail currentEmail={user.email} />
        </div>
      ) : null}
      {athlete ? <DisplayNameSetting current={athlete.display_name} /> : null}
    </section>
  );
}
