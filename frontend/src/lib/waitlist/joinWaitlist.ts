/**
 * The early-access form's API call: `POST /api/v1/waitlist` on the same origin through the
 * shared client (docs/API.md "Waitlist"). 202 `{"status": "accepted"}` is success for a new
 * email and for one already on the list; 422 carries `{"detail": {"code", "message"}}`
 * (`age_confirmation_required`) or FastAPI's validation list; 429 carries `Retry-After`.
 * Errors are mapped to the inline messages here, switching on code and status, never on the
 * server's message text.
 */
import { apiFetch, isApiError } from "@/lib/api/client";
import type { WaitlistRequest, WaitlistResponse } from "@/lib/api/types";

/** The accepted response (`{"status": "accepted"}`), from the generated schema. */
export type WaitlistAccepted = WaitlistResponse;

/** Where the form was shown: the generated `WaitlistRequest.source` enum without its null. */
export type WaitlistSource = NonNullable<WaitlistRequest["source"]>;

/** Exhaustive over the generated enum, so a new allowlist member fails `tsc` here. */
const WAITLIST_SOURCE_SET: Record<WaitlistSource, true> = { landing: true, instagram: true };

export const WAITLIST_SOURCES: readonly WaitlistSource[] = Object.keys(WAITLIST_SOURCE_SET) as WaitlistSource[];

/** The default: the form on the landing page itself. */
export const WAITLIST_SOURCE: WaitlistSource = "landing";

/**
 * The source for a page opened with `?src=<value>` (the campaign's bio link is `/?src=instagram`):
 * case-insensitive, anything outside the allowlist falls back to "landing".
 */
export function waitlistSourceFromSearch(search: string): WaitlistSource {
  const value = new URLSearchParams(search).get("src")?.trim().toLowerCase();
  return WAITLIST_SOURCES.find((source) => source === value) ?? WAITLIST_SOURCE;
}

export type JoinWaitlistInput = {
  email: string;
  ageConfirmed: boolean;
  source?: WaitlistSource;
};

/** Every string the form shows, in one place for the safety review. */
export const WAITLIST_COPY = {
  invalidEmail: "Enter a valid email address.",
  ageRequired: "You need to be 13 or older to join the waitlist.",
  rateLimited: "Too many tries. Please try again later.",
  failed: "Couldn't join right now. Please try again.",
  success: "You're on the list. We'll email you when the beta opens.",
} as const;

export function joinWaitlist({ email, ageConfirmed, source = WAITLIST_SOURCE }: JoinWaitlistInput): Promise<WaitlistAccepted> {
  const body: WaitlistRequest = { email, age_confirmed: ageConfirmed, source };
  return apiFetch<WaitlistAccepted>("/waitlist", { method: "POST", body });
}

export type WaitlistField = "email" | "ageConfirmed";

/** A failed join as the form displays it: under a field, or as the request-level message. */
export type WaitlistFailure = {
  field: WaitlistField | null;
  message: string;
  /** Seconds from `Retry-After` on a 429, when the server sent it. */
  retryAfter?: number;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** True when a FastAPI validation list names `field` in any entry's `loc`. */
function validationMentions(details: unknown, field: string): boolean {
  if (!Array.isArray(details)) return false;
  return details.some((entry) => isRecord(entry) && Array.isArray(entry.loc) && entry.loc.includes(field));
}

/** Maps anything thrown by `joinWaitlist` to the message the form shows and where. */
export function describeWaitlistError(error: unknown): WaitlistFailure {
  if (!isApiError(error)) return { field: null, message: WAITLIST_COPY.failed };
  if (error.status === 429 || error.code === "rate_limited") {
    return { field: null, message: WAITLIST_COPY.rateLimited, retryAfter: error.retryAfter };
  }
  if (error.code === "age_confirmation_required") {
    return { field: "ageConfirmed", message: WAITLIST_COPY.ageRequired };
  }
  if (error.status === 422) {
    if (validationMentions(error.details, "age_confirmed")) {
      return { field: "ageConfirmed", message: WAITLIST_COPY.ageRequired };
    }
    // The email is the only free-text field, so any other 422 is about it.
    return { field: "email", message: WAITLIST_COPY.invalidEmail };
  }
  return { field: null, message: WAITLIST_COPY.failed };
}
