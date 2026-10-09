"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { login } from "@/lib/api/endpoints";
import { nextPathFromLocation } from "@/lib/nextPath";
import { LoginForm } from "./LoginForm";
import { toSubmitError } from "./submitError";
import type { LoginValues, SubmitError } from "./validation";

/** Owns the `POST /auth/login` request; on success goes to `?next=` (same-origin) or /today. */
export function LoginScreen() {
  const router = useRouter();
  const [submitError, setSubmitError] = useState<SubmitError | undefined>(undefined);

  async function handleSubmit(values: LoginValues): Promise<void> {
    setSubmitError(undefined);
    try {
      await login(values);
    } catch (error) {
      setSubmitError(toSubmitError(error));
      return;
    }
    router.replace(nextPathFromLocation());
    router.refresh();
  }

  return <LoginForm onSubmit={handleSubmit} submitError={submitError} />;
}
