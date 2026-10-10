"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Button, FieldError, Input } from "@/components/ui";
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

const { earlyAccess } = LANDING_COPY;

export const EMAIL_ID = "waitlist-email";
export const AGE_ID = "waitlist-age";
export const RESULT_ID = "waitlist-result";

/**
 * The early-access form (docs/DESIGN.md section 8.7): email, the required "I'm 13 or older"
 * box, Join. Validation runs on the device first (nothing is sent without a plausible email
 * and the box ticked); the server's answer is mapped by `describeWaitlistError` to a message
 * under the field it concerns or to the result line, which is a live region so the outcome is
 * announced. On success the form is replaced by the confirmation.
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

  return (
    <div className="landing-cta mt-6 flex flex-col gap-4">
      {joined ? null : (
        <form noValidate onSubmit={handleSubmit} onChange={clearError} className="flex max-w-md flex-col gap-4">
          <Input
            ref={emailRef}
            id={EMAIL_ID}
            name="email"
            type="email"
            label={earlyAccess.emailLabel}
            autoComplete="email"
            autoCapitalize="none"
            inputMode="email"
            required
            error={errors.email}
          />
          <div className="flex flex-col gap-1">
            <div className="flex items-center gap-3">
              <input
                ref={ageRef}
                id={AGE_ID}
                name="age_confirmed"
                type="checkbox"
                required
                className="h-5 w-5 shrink-0 accent-accent"
                aria-invalid={errors.ageConfirmed ? true : undefined}
                aria-describedby={errors.ageConfirmed ? `${AGE_ID}-error` : undefined}
              />
              <label htmlFor={AGE_ID} className="flex min-h-11 items-center text-base font-medium">
                {earlyAccess.ageLabel}
              </label>
            </div>
            <FieldError id={`${AGE_ID}-error`}>{errors.ageConfirmed}</FieldError>
          </div>
          <Button type="submit" loading={pending} className="sm:min-w-40 sm:self-start">
            {earlyAccess.submit}
          </Button>
        </form>
      )}
      <p
        id={RESULT_ID}
        role="status"
        aria-live="polite"
        className={cn(
          "max-w-md text-base",
          joined && "rounded-card bg-accent-soft px-4 py-3 font-semibold",
          formError && "rounded-card border border-error bg-error-soft px-4 py-3",
          !joined && !formError && "sr-only",
        )}
      >
        {joined ? WAITLIST_COPY.success : formError}
      </p>
    </div>
  );
}
