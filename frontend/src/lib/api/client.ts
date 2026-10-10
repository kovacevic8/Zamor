/**
 * Thin fetch wrapper for the AthleteOS API (docs/API.md); the athlete-facing copy says Zamor.
 *
 * - Calls the same origin (`/api/v1/...`); next.config.ts rewrites `/api/*` to the backend so
 *   the httpOnly auth cookie is first-party. `credentials: "same-origin"` sends it.
 * - Every failure is an `ApiError` with a stable `code` (clients switch on code, never on
 *   message). Business errors arrive as `{"detail": {"code", "message"}}`; FastAPI request
 *   validation arrives as a 422 with `detail` as a list and becomes `validation_error`;
 *   fetch failures become `network_error`.
 */

import { APP_NAME } from "@/lib/brand";

export const API_BASE = "/api/v1";

export const NETWORK_ERROR_MESSAGE = `Couldn't reach ${APP_NAME}. Check your connection and try again.`;
export const VALIDATION_ERROR_MESSAGE = "Some of the details need a second look.";

export type ApiErrorInit = {
  status: number;
  code: string;
  message: string;
  /** Raw `detail` payload (e.g. the FastAPI validation list) for callers that map field errors. */
  details?: unknown;
  /** Seconds from the `Retry-After` header (429 `rate_limited`), when the server sent one. */
  retryAfter?: number;
  cause?: unknown;
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;
  readonly retryAfter: number | undefined;

  constructor({ status, code, message, details, retryAfter, cause }: ApiErrorInit) {
    super(message, cause === undefined ? undefined : { cause });
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.retryAfter = retryAfter;
  }
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError;
}

export type ApiFetchInit = Omit<RequestInit, "body"> & {
  /** JSON-serialisable request body. Sent as `application/json`. */
  body?: unknown;
};

type ValidationEntry = { loc?: unknown; msg?: unknown; type?: unknown };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function validationMessage(entries: unknown[]): string {
  const messages = entries
    .map((entry) => (isRecord(entry) ? (entry as ValidationEntry).msg : undefined))
    .filter((msg): msg is string => typeof msg === "string" && msg.length > 0);
  return messages.length > 0 ? messages.join(" ") : VALIDATION_ERROR_MESSAGE;
}

/** Parses a `Retry-After` header given in seconds; `undefined` for missing or non-numeric values. */
export function parseRetryAfter(value: string | null | undefined): number | undefined {
  if (value === null || value === undefined) return undefined;
  const seconds = Number.parseInt(value.trim(), 10);
  return Number.isFinite(seconds) && seconds >= 0 ? seconds : undefined;
}

/** Builds the ApiError for a non-2xx response from whatever body the server sent. */
export function toApiError(status: number, payload: unknown, retryAfter?: number): ApiError {
  const detail = isRecord(payload) ? payload.detail : undefined;

  if (isRecord(detail) && typeof detail.code === "string" && typeof detail.message === "string") {
    return new ApiError({
      status,
      code: detail.code,
      message: detail.message,
      details: detail,
      retryAfter,
    });
  }
  if (Array.isArray(detail)) {
    return new ApiError({
      status,
      code: "validation_error",
      message: validationMessage(detail),
      details: detail,
      retryAfter,
    });
  }
  if (typeof detail === "string") {
    return new ApiError({ status, code: "http_error", message: detail, details: detail, retryAfter });
  }
  return new ApiError({
    status,
    code: "http_error",
    message: `Something went wrong (HTTP ${status}). Please try again.`,
    details: payload,
    retryAfter,
  });
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (text.length === 0) return undefined;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return undefined;
  }
}

/**
 * Performs a request against `/api/v1${path}` and returns the parsed JSON body.
 * Resolves to `undefined` for 204 responses (`T` should be `void` in that case).
 * Throws `ApiError` for network failures and any non-2xx status.
 */
export async function apiFetch<T>(path: string, init: ApiFetchInit = {}): Promise<T> {
  const { body, headers: initHeaders, ...rest } = init;
  const headers = new Headers(initHeaders);
  headers.set("Accept", "application/json");
  if (body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...rest,
      credentials: "same-origin",
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (cause) {
    throw new ApiError({ status: 0, code: "network_error", message: NETWORK_ERROR_MESSAGE, cause });
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const payload = await readJson(response);
  if (!response.ok) {
    throw toApiError(response.status, payload, parseRetryAfter(response.headers.get("Retry-After")));
  }
  return payload as T;
}
