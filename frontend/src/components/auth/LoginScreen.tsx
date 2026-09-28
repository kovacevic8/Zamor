"use client";

import { LoginForm } from "./LoginForm";
import type { LoginValues } from "./validation";

/** Owns the request state for the login page. T4b wires `POST /auth/login` here. */
export function LoginScreen() {
  async function handleSubmit(values: LoginValues): Promise<void> {
    // TODO(T4b): apiFetch("/auth/login", { method: "POST", body: values }) then router.push("/today").
    void values;
  }

  return <LoginForm onSubmit={handleSubmit} />;
}
