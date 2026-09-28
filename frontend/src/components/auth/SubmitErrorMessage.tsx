import Link from "next/link";
import { ErrorMessage } from "@/components/ui";
import type { SubmitError } from "./validation";

/** Copy from docs/API.md for `signup_under_13`; shown regardless of the server's message. */
export const UNDER_13_MESSAGE =
  "AthleteOS isn't available for athletes under 13 yet. We're building a guardian-approved way to join.";

/** "try again in about 2 minutes" / "about 45 seconds"; nothing when the wait is unknown. */
export function retryHint(retryAfter: number | undefined): string | null {
  if (retryAfter === undefined || retryAfter <= 0) return null;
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
