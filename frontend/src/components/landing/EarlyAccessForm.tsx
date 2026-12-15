"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { cn } from "@/lib/cn";
import {
  WAITLIST_COPY,
  describeWaitlistError,
  joinWaitlist,
  validateWaitlist,
  waitlistSourceFromSearch,
  type WaitlistField,
  type WaitlistFieldErrors,
  type WaitlistSource,
} from "@/lib/waitlist";
import { LANDING_COPY } from "./copy";
import { Zeta } from "./parts";

const { earlyAccess } = LANDING_COPY;

export const EMAIL_ID = "waitlist-email";
export const AGE_ID = "waitlist-age";
export const RESULT_ID = "waitlist-result";

/**
 * The early-access form (docs/DESIGN.md section 8.7): email, the required "I'm 13 or older"
 * box, Join. Validation runs on the device first (nothing is sent without a plausible email
 * and the box ticked); the server's answer is mapped by `describeWaitlistError` to a message
 * under the field it concerns or to the result line, which is a live region so the outcome is
 * announced. On success the form is replaced by the confirmation. Laid out as the design
 * handoff draws it: the field and the Join pill share one rounded row.
 */
export function EarlyAccessForm() {
  const [errors, setErrors] = useState<WaitlistFieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [joined, setJoined] = useState(false);
  const emailRef = useRef<HTMLInputElement>(null);
  const ageRef = useRef<HTMLInputElement>(null);
  // `?src=instagram` (the campaign's bio link) is read on the client; anything else is "landing".
  const [source, setSource] = useState<WaitlistSource>("landing");
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSource(waitlistSourceFromSearch(window.location.search));
  }, []);

  function focusField(field: WaitlistField) {
    (field === "email" ? emailRef : ageRef).current?.focus();
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const email = data.get("email");
    const result = validateWaitlist({
      email: typeof email === "string" ? email : "",
      ageConfirmed: data.get("age_confirmed") === "on",
    });
    if (!result.ok) {
      setErrors(result.errors);
      setFormError(null);
      focusField(result.errors.email ? "email" : "ageConfirmed");
      return;
    }
    setErrors({});
    setFormError(null);
    setPending(true);
    try {
      await joinWaitlist({ email: result.values.email, ageConfirmed: true, source });
      setJoined(true);
    } catch (error) {
      const failure = describeWaitlistError(error);
      if (failure.field) {
        setErrors({ [failure.field]: failure.message });
        focusField(failure.field);
      } else {
        setFormError(failure.message);
      }
    } finally {
      setPending(false);
    }
  }

  function clearError(event: FormEvent<HTMLFormElement>) {
    const { name } = event.target as HTMLInputElement;
    const field: WaitlistField | null = name === "email" ? "email" : name === "age_confirmed" ? "ageConfirmed" : null;
    if (field && errors[field]) {
      setErrors((current) => ({ ...current, [field]: undefined }));
    }
  }

  const emailError = errors.email;
  const ageError = errors.ageConfirmed;
  return (
    <>
      {joined ? null : (
        <form noValidate onSubmit={handleSubmit} onChange={clearError} className="join">
          <label className="lb" htmlFor={EMAIL_ID}>
            {earlyAccess.emailLabel}
          </label>
          <div className={cn("fld", emailError && "err")}>
            <input
              ref={emailRef}
              id={EMAIL_ID}
              name="email"
              type="email"
              autoComplete="email"
              autoCapitalize="none"
              inputMode="email"
              placeholder={earlyAccess.emailPlaceholder}
              required
              aria-invalid={emailError ? true : undefined}
              aria-describedby={emailError ? `${EMAIL_ID}-error` : undefined}
            />
            <button className="pill wh" type="submit" disabled={pending} aria-busy={pending || undefined}>
              {earlyAccess.submit}
            </button>
          </div>
          {emailError ? (
            <p className="msg" id={`${EMAIL_ID}-error`}>
              {emailError}
            </p>
          ) : null}
          <label className="chk" htmlFor={AGE_ID}>
            <input
              ref={ageRef}
              id={AGE_ID}
              name="age_confirmed"
              type="checkbox"
              required
              aria-invalid={ageError ? true : undefined}
              aria-describedby={ageError ? `${AGE_ID}-error` : undefined}
            />{" "}
            {earlyAccess.ageLabel}
          </label>
          {ageError ? (
            <p className="msg" id={`${AGE_ID}-error`}>
              {ageError}
            </p>
          ) : null}
        </form>
      )}
      <div className={cn(joined ? "done" : formError ? "join" : "vh")}>
        {joined ? (
          <span className="mkc">
            <Zeta />
          </span>
        ) : null}
        <p id={RESULT_ID} role="status" aria-live="polite" className={cn(formError && !joined && "msg")}>
          {joined ? WAITLIST_COPY.success : formError}
        </p>
      </div>
    </>
  );
}
