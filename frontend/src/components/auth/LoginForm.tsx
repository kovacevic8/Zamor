"use client";

import { useState, type FormEvent } from "react";
import { Button, Input } from "@/components/ui";
import { focusFirstInvalid, readFields } from "./formUtils";
import { SubmitErrorMessage } from "./SubmitErrorMessage";
import {
  PASSWORD_MAX,
  validateLogin,
  type LoginField,
  type LoginValues,
  type SubmitError,
} from "./validation";

const FIELDS: readonly LoginField[] = ["email", "password"];

type LoginFormProps = {
  onSubmit: (values: LoginValues) => void | Promise<void>;
  /** Error from the last submit attempt (e.g. an ApiError). */
  submitError?: SubmitError;
};

export function LoginForm({ onSubmit, submitError }: LoginFormProps) {
  const [errors, setErrors] = useState<Partial<Record<LoginField, string>>>({});
  const [pending, setPending] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const result = validateLogin(readFields(form, FIELDS));
    if (!result.ok) {
      setErrors(result.errors);
      focusFirstInvalid(form, result.errors, FIELDS);
      return;
    }
    setErrors({});
    setPending(true);
    try {
      await onSubmit(result.values);
    } finally {
      setPending(false);
    }
  }

  function clearError(event: FormEvent<HTMLFormElement>) {
    const field = (event.target as HTMLInputElement).name as LoginField;
    if (errors[field]) {
      setErrors((current) => ({ ...current, [field]: undefined }));
    }
  }

  return (
    <form noValidate onSubmit={handleSubmit} onChange={clearError} className="flex flex-col gap-5">
      <Input
        id="login-email"
        name="email"
        type="email"
        label="Email"
        autoComplete="email"
        autoCapitalize="none"
        inputMode="email"
        required
        error={errors.email}
      />
      <Input
        id="login-password"
        name="password"
        type="password"
        label="Password"
        autoComplete="current-password"
        maxLength={PASSWORD_MAX}
        required
        error={errors.password}
      />

      <SubmitErrorMessage error={submitError} />

      <Button type="submit" loading={pending} fullWidth>
        Log in
      </Button>
    </form>
  );
}
