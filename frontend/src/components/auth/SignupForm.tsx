"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { APP_NAME } from "@/lib/brand";
import { Button, FieldError, Input, Select } from "@/components/ui";
import { focusFirstInvalid, readFields } from "./formUtils";
import { SubmitErrorMessage } from "./SubmitErrorMessage";
import {
  DISPLAY_NAME_MAX,
  PASSWORD_MAX,
  PASSWORD_MIN,
  SPORT_OPTIONS,
  UNITS_OPTIONS,
  detectTimezone,
  todayIso,
  validateSignup,
  type SignupField,
  type SignupValues,
  type SubmitError,
} from "./validation";

const LEGAL_LINK_CLASS = "inline-flex min-h-11 items-center font-semibold text-primary underline underline-offset-2";

const FIELDS: readonly SignupField[] = [
  "display_name",
  "email",
  "password",
  "date_of_birth",
  "primary_sport",
  "handedness",
  "timezone",
  "units",
];

type SignupFormProps = {
  onSubmit: (values: SignupValues) => void | Promise<void>;
  /** Error from the last submit attempt (e.g. an ApiError). */
  submitError?: SubmitError;
};

export function SignupForm({ onSubmit, submitError }: SignupFormProps) {
  const [errors, setErrors] = useState<Partial<Record<SignupField, string>>>({});
  // A whole-form problem found before any request (under 13): rendered like a server error.
  const [formError, setFormError] = useState<SubmitError | undefined>(undefined);
  const [pending, setPending] = useState(false);
  // Fields the athlete has edited since `submitError` arrived; its field message is then hidden.
  const [dismissed, setDismissed] = useState<{ source: SubmitError | undefined; fields: ReadonlySet<string> }>({
    source: undefined,
    fields: new Set(),
  });
  const timezoneRef = useRef<HTMLInputElement>(null);

  // The browser's timezone is only known on the client; fill it in after mount so the server
  // and client render the same markup.
  useEffect(() => {
    const input = timezoneRef.current;
    if (input && input.value.length === 0) {
      input.value = detectTimezone();
    }
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const result = validateSignup(readFields(form, FIELDS));
    if (!result.ok) {
      setErrors(result.errors);
      setFormError(result.formError);
      // An under-13 date of birth is well-formed, so mark it for focus like a field error.
      const focusErrors = result.formError
        ? { ...result.errors, date_of_birth: result.errors.date_of_birth ?? result.formError.message }
        : result.errors;
      focusFirstInvalid(form, focusErrors, FIELDS);
      return;
    }
    setErrors({});
    setFormError(undefined);
    setPending(true);
    try {
      await onSubmit(result.values);
    } finally {
      setPending(false);
    }
  }

  /** A client-side error first, else the server's plain field message (422 validation list). */
  function fieldError(field: SignupField): string | undefined {
    if (errors[field]) return errors[field];
    if (dismissed.source === submitError && dismissed.fields.has(field)) return undefined;
    return submitError?.fieldErrors?.[field];
  }

  function clearError(event: FormEvent<HTMLFormElement>) {
    const target = event.target as HTMLInputElement | HTMLSelectElement;
    const field = target.name as SignupField;
    if (submitError?.fieldErrors?.[field]) {
      setDismissed((current) => ({
        source: submitError,
        fields: new Set([...(current.source === submitError ? current.fields : []), field]),
      }));
    }
    if (errors[field]) {
      setErrors((current) => ({ ...current, [field]: undefined }));
    }
    if (field === "date_of_birth" && formError) setFormError(undefined);
  }

  return (
    <form noValidate onSubmit={handleSubmit} onChange={clearError} className="flex flex-col gap-5">
      <Input
        id="signup-display-name"
        name="display_name"
        label="Name"
        hint="What we'll call you in the app."
        autoComplete="name"
        maxLength={DISPLAY_NAME_MAX}
        required
        error={fieldError("display_name")}
      />
      <Input
        id="signup-email"
        name="email"
        type="email"
        label="Email"
        autoComplete="email"
        autoCapitalize="none"
        inputMode="email"
        required
        error={fieldError("email")}
      />
      <Input
        id="signup-password"
        name="password"
        type="password"
        label="Password"
        hint={`${PASSWORD_MIN} to ${PASSWORD_MAX} characters.`}
        autoComplete="new-password"
        minLength={PASSWORD_MIN}
        maxLength={PASSWORD_MAX}
        required
        error={fieldError("password")}
      />
      <Input
        id="signup-date-of-birth"
        name="date_of_birth"
        type="date"
        label="Date of birth"
        hint={`${APP_NAME} is for athletes aged 13 and up.`}
        autoComplete="bday"
        max={todayIso()}
        required
        error={fieldError("date_of_birth")}
      />
      <Select
        id="signup-primary-sport"
        name="primary_sport"
        label="Main sport"
        options={SPORT_OPTIONS}
        defaultValue="tennis"
        error={fieldError("primary_sport")}
      />
      <fieldset className="flex flex-col gap-1">
        <legend className="text-sm font-medium">
          Dominant hand <span className="font-normal text-muted">(optional)</span>
        </legend>
        <div
          className="flex flex-wrap gap-2"
          role="radiogroup"
          aria-describedby={fieldError("handedness") ? "signup-handedness-error" : undefined}
        >
          {[
            { value: "", label: "Not sure" },
            { value: "right", label: "Right" },
            { value: "left", label: "Left" },
          ].map((option) => (
            <label
              key={option.value}
              className="inline-flex min-h-11 items-center gap-2 rounded-full border border-border bg-surface px-4 text-sm has-checked:border-primary has-checked:bg-primary-soft has-checked:font-semibold"
            >
              <input
                type="radio"
                name="handedness"
                value={option.value}
                defaultChecked={option.value === ""}
                className="h-4 w-4 accent-primary"
              />
              {option.label}
            </label>
          ))}
        </div>
        <FieldError id="signup-handedness-error">{fieldError("handedness")}</FieldError>
      </fieldset>
      <Input
        ref={timezoneRef}
        id="signup-timezone"
        name="timezone"
        label="Timezone"
        hint="Filled in from your device. Change it if it's wrong."
        autoComplete="off"
        autoCapitalize="none"
        required
        error={fieldError("timezone")}
      />
      <Select
        id="signup-units"
        name="units"
        label="Units"
        options={UNITS_OPTIONS}
        defaultValue="metric"
        error={fieldError("units")}
      />

      {/*
        Legal links (launch final L2). L5 hook: once the backend's signup takes
        `accepted_terms_version` / `accepted_privacy_version`, this paragraph becomes the required
        acceptance checkbox, and the current versions (`GET /legal`) are sent with the form.
      */}
      <p className="text-sm text-muted" data-testid="signup-legal">
        Read our{" "}
        <Link href="/privacy" target="_blank" rel="noopener" className={LEGAL_LINK_CLASS}>
          privacy policy <span className="sr-only">(opens in a new tab)</span>
        </Link>{" "}
        and{" "}
        <Link href="/terms" target="_blank" rel="noopener" className={LEGAL_LINK_CLASS}>
          terms of use <span className="sr-only">(opens in a new tab)</span>
        </Link>
        .
      </p>

      <SubmitErrorMessage error={formError ?? submitError} />

      <Button type="submit" loading={pending} fullWidth>
        Create account
      </Button>
    </form>
  );
}
