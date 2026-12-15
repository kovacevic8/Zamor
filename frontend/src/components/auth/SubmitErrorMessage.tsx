import Link from "next/link";
import { ErrorMessage } from "@/components/ui";
import { LEGAL_CHANGED_ERROR, PRIMARY_USE_ADULTS_ONLY } from "@/lib/auth/copy";
import { UNDER_13_MESSAGE, type SubmitError } from "./validation";

// The under-13 copy lives in validation.ts so the client-side pre-check shows the same text.
export { UNDER_13_MESSAGE };

/**
 * "try again in about 45 seconds" / "about 2 minutes" / "about 2 hours" (hours from 90 minutes,
 * like the API's own rate-limit wording); nothing when the wait is unknown.
 */
export function retryHint(retryAfter: number | undefined): string | null {
  if (retryAfter === undefined || retryAfter <= 0) return null;
  if (retryAfter >= 90 * 60) {
    const hours = Math.round(retryAfter / 3600);
    return `You can try again in about ${String(hours)} hours.`;
  }
  if (retryAfter >= 90) {
    const minutes = Math.round(retryAfter / 60);
    return `You can try again in about ${String(minutes)} minutes.`;
  }
  return `You can try again in about ${String(retryAfter)} seconds.`;
}

type SubmitErrorMessageProps = {
  error: SubmitError | undefined;
};

/** Request-level error under an auth form. Switches on `code`, never on `message`. */
export function SubmitErrorMessage({ error }: SubmitErrorMessageProps) {
  if (!error) return null;

  switch (error.code) {
    // Shown on the name field itself (SignupForm), never twice.
    case "display_name_not_allowed":
      return null;
    // Phase 7: shown on the other-sports list itself (SignupForm), never twice.
    case "sports_conflict":
      return null;
    case "legal_not_accepted":
      return <ErrorMessage>{LEGAL_CHANGED_ERROR}</ErrorMessage>;
    // Phase 7b: a person under 18 chose a coach / staff or parent / guardian account.
    case "adults_only":
      return <ErrorMessage>{PRIMARY_USE_ADULTS_ONLY}</ErrorMessage>;
    case "signup_under_13":
      return <ErrorMessage title="Not quite yet">{UNDER_13_MESSAGE}</ErrorMessage>;
    case "email_taken":
      return (
        <ErrorMessage>
          {error.message}{" "}
          <Link href="/login" className="font-semibold underline underline-offset-2">
            Log in instead
          </Link>
        </ErrorMessage>
      );
    case "rate_limited": {
      const hint = retryHint(error.retryAfter);
      return (
        <ErrorMessage>
          {error.message}
          {hint ? ` ${hint}` : null}
        </ErrorMessage>
      );
    }
    default:
      return <ErrorMessage>{error.message}</ErrorMessage>;
  }
}
