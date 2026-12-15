"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { login } from "@/lib/api/endpoints";
import { landingPath } from "@/lib/home/landing";
import { LoginForm } from "./LoginForm";
import { toSubmitError } from "./submitError";
import type { LoginValues, SubmitError } from "./validation";

/** Owns the `POST /auth/login` request; on success goes to `?next=` (same-origin) or the account's home
 * (/today for athletes, /home for coach / staff and parent / guardian accounts, Phase 7b). */
export function LoginScreen() {
  const router = useRouter();
  const [submitError, setSubmitError] = useState<SubmitError | undefined>(undefined);

  async function handleSubmit(values: LoginValues): Promise<void> {
    setSubmitError(undefined);
    let destination: string;
    try {
      const response = await login(values);
      destination = landingPath(response.user.primary_use);
    } catch (error) {
      setSubmitError(toSubmitError(error));
      return;
    }
    router.replace(destination);
    router.refresh();
  }

  return <LoginForm onSubmit={handleSubmit} submitError={submitError} />;
}
