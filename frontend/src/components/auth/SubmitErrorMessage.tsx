import Link from "next/link";
import { ErrorMessage } from "@/components/ui";
import type { SubmitError } from "./validation";

/** Copy from docs/API.md for `signup_under_13`; shown regardless of the server's message. */
export const UNDER_13_MESSAGE =
  "AthleteOS isn't available for athletes under 13 yet. We're building a guardian-approved way to join.";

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
    default:
      return <ErrorMessage>{error.message}</ErrorMessage>;
  }
}
