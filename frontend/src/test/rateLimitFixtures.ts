import { ApiError } from "@/lib/api/client";

/**
 * 429 `rate_limited` responses as the API sends them (docs/API.md "Rate limits"): the messages
 * are the backend's wording, `retryAfter` is the `Retry-After` header in seconds (`null`: no header).
 */
export const SIGNUP_RATE_LIMITED_MESSAGE = "Too many sign-up attempts. Please try again later.";
export const PARSE_HOURLY_LIMIT_MESSAGE =
  "You've reached the limit for reading sessions for now. Try again in about 12 minutes.";
export const PARSE_DAILY_LIMIT_MESSAGE =
  "You've reached the limit for reading sessions for now. Try again in about 5 hours.";

export function signupRateLimited(retryAfter: number | null = 3600): ApiError {
  return new ApiError({ status: 429, code: "rate_limited", message: SIGNUP_RATE_LIMITED_MESSAGE, retryAfter: retryAfter ?? undefined });
}

export function parseHourlyLimited(retryAfter: number | null = 12 * 60): ApiError {
  return new ApiError({ status: 429, code: "rate_limited", message: PARSE_HOURLY_LIMIT_MESSAGE, retryAfter: retryAfter ?? undefined });
}

export function parseDailyLimited(retryAfter: number | null = 5 * 3600): ApiError {
  return new ApiError({ status: 429, code: "rate_limited", message: PARSE_DAILY_LIMIT_MESSAGE, retryAfter: retryAfter ?? undefined });
}
