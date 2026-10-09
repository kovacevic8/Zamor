"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { signup } from "@/lib/api/endpoints";
import { nextPathFromLocation } from "@/lib/nextPath";
import { SignupForm } from "./SignupForm";
import { toSubmitError } from "./submitError";
import type { SignupValues, SubmitError } from "./validation";

/** Owns the `POST /auth/signup` request; the cookie is set by the response, so on success the athlete is logged in. */
export function SignupScreen() {
  const router = useRouter();
  const [submitError, setSubmitError] = useState<SubmitError | undefined>(undefined);

  async function handleSubmit(values: SignupValues): Promise<void> {
    setSubmitError(undefined);
    try {
      await signup(values);
    } catch (error) {
      setSubmitError(toSubmitError(error));
      return;
    }
    router.replace(nextPathFromLocation());
    router.refresh();
  }

  return <SignupForm onSubmit={handleSubmit} submitError={submitError} />;
}
