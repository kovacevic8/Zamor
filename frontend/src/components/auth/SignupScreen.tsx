"use client";

import { SignupForm } from "./SignupForm";
import type { SignupValues } from "./validation";

/** Owns the request state for the signup page. T4b wires `POST /auth/signup` here. */
export function SignupScreen() {
  async function handleSubmit(values: SignupValues): Promise<void> {
    // TODO(T4b): apiFetch("/auth/signup", { method: "POST", body: values }) then router.push("/today").
    void values;
  }

  return <SignupForm onSubmit={handleSubmit} />;
}
