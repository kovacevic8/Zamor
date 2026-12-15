import type { Metadata } from "next";
import Link from "next/link";
import { SignupScreen } from "@/components/auth/SignupScreen";

export const metadata: Metadata = { title: "Create account" };

export default function SignupPage() {
  return (
    <>
      <h1 className="mb-6 text-2xl font-bold tracking-tight">Create your account</h1>
      <SignupScreen />
      <p className="mt-6 text-center text-sm text-muted">
        Already have an account?{" "}
        <Link
          href="/login"
          className="inline-flex min-h-11 items-center font-semibold text-primary underline-offset-2 hover:underline"
        >
          Log in
        </Link>
      </p>
    </>
  );
}
