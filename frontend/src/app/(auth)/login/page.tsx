import type { Metadata } from "next";
import Link from "next/link";
import { LoginScreen } from "@/components/auth/LoginScreen";
import { FORGOT_LINK, RESET_DONE_NOTICE } from "@/lib/auth/copy";

export const metadata: Metadata = { title: "Log in" };

const LINK_CLASS = "inline-flex min-h-11 items-center font-semibold text-primary underline-offset-2 hover:underline";

/** `?reset=1`: arrived from a completed password reset (every device was signed out). */
export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { reset } = await searchParams;
  return (
    <>
      <h1 className="mb-1 text-[28px] leading-tight font-black tracking-tight italic">Log in</h1>
      <p className="mb-6 text-sm text-muted">Welcome back. Pick up where you left off.</p>
      {reset === "1" ? (
        <p role="status" className="mb-6 rounded-lg border border-border bg-primary-soft px-4 py-3 text-sm" data-testid="reset-done">
          {RESET_DONE_NOTICE}
        </p>
      ) : null}
      <LoginScreen />
      <p className="mt-2 text-center text-sm">
        <Link href="/forgot-password" className={LINK_CLASS}>
          {FORGOT_LINK}
        </Link>
      </p>
      <p className="mt-4 text-center text-sm text-muted">
        New here?{" "}
        <Link href="/signup" className={LINK_CLASS}>
          Create an account
        </Link>
      </p>
    </>
  );
}
