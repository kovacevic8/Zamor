import { isApiError } from "@/lib/api/client";
import type { SubmitError } from "./validation";

export const UNEXPECTED_MESSAGE = "Something went wrong. Please try again.";

/** Turns anything thrown by a request into the shape the forms display. */
export function toSubmitError(error: unknown): SubmitError {
  if (isApiError(error)) {
    return { code: error.code, message: error.message, retryAfter: error.retryAfter, fieldErrors: error.fieldErrors };
  }
  return { code: "unexpected", message: UNEXPECTED_MESSAGE };
}
