import type { Metadata } from "next";
import Link from "next/link";
import { LoginScreen } from "@/components/auth/LoginScreen";

export const metadata: Metadata = { title: "Log in" };

export default function LoginPage() {
  return (
    <>
      <h1 className="mb-1 text-2xl font-bold tracking-tight">Log in</h1>
      <p className="mb-6 text-sm text-muted">Welcome back. Pick up where you left off.</p>
      <LoginScreen />
      <p className="mt-6 text-center text-sm text-muted">
        New here?{" "}
        <Link
          href="/signup"
          className="inline-flex min-h-11 items-center font-semibold text-primary underline-offset-2 hover:underline"
        >
          Create an account
        </Link>
      </p>
    </>
  );
}
