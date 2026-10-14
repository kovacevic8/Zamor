import type { Metadata } from "next";
import Link from "next/link";
import { SignupScreen } from "@/components/auth/SignupScreen";
import { APP_NAME } from "@/lib/brand";

export const metadata: Metadata = { title: "Create account" };

export default function SignupPage() {
  return (
    <>
      <h1 className="mb-1 text-[28px] leading-tight font-black tracking-tight italic">Create your account</h1>
      <p className="mb-6 text-sm text-muted">
        A few details so {APP_NAME} can understand your training.
      </p>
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
