/**
 * Thin fetch wrapper for the AthleteOS API (docs/API.md); the athlete-facing copy says Zamor.
 *
 * - Calls the same origin (`/api/v1/...`); next.config.ts rewrites `/api/*` to the backend so
 *   the httpOnly auth cookie is first-party. `credentials: "same-origin"` sends it.
 * - Every failure is an `ApiError` with a stable `code` (clients switch on code, never on
 *   message). Business errors arrive as `{"detail": {"code", "message"}}`; FastAPI request
 *   validation arrives as a 422 with `detail` as a list and becomes `validation_error` with
 *   plain wording from `friendlyValidation` (never the Pydantic text) and `fieldErrors`;
 *   fetch failures become `network_error`.
 */

import { APP_NAME } from "@/lib/brand";
import { VALIDATION_FALLBACK_MESSAGE, friendlyValidation } from "./validation";

export const API_BASE = "/api/v1";

export const NETWORK_ERROR_MESSAGE = `Couldn't reach ${APP_NAME}. Check your connection and try again.`;
/** Form-level message for a 422 validation list that can't be put more precisely (validation.ts). */
export const VALIDATION_ERROR_MESSAGE = VALIDATION_FALLBACK_MESSAGE;

export type ApiErrorInit = {
  status: number;
  code: string;
  message: string;
  /** Raw `detail` payload (e.g. the FastAPI validation list) for callers that map field errors. */
  details?: unknown;
  /** Seconds from the `Retry-After` header (429 `rate_limited`), when the server sent one. */
  retryAfter?: number;
  /** Plain message per request field (`validation_error` only; validation.ts). */
  fieldErrors?: Readonly<Record<string, string>>;
  cause?: unknown;
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;
  readonly retryAfter: number | undefined;
  /** Plain message per request field for `validation_error`; empty otherwise. */
  readonly fieldErrors: Readonly<Record<string, string>>;

  constructor({ status, code, message, details, retryAfter, fieldErrors, cause }: ApiErrorInit) {
    super(message, cause === undefined ? undefined : { cause });
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.retryAfter = retryAfter;
    this.fieldErrors = fieldErrors ?? {};
  }
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError;
}

export type ApiFetchInit = Omit<RequestInit, "body"> & {
  /** JSON-serialisable request body. Sent as `application/json`. */
  body?: unknown;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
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
    const friendly = friendlyValidation(detail);
    return new ApiError({
      status,
      code: "validation_error",
      message: friendly.message,
      details: detail,
      fieldErrors: friendly.fieldErrors,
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

/** A file the API sent as an attachment (`GET /account/export`). */
export type ApiFile = {
  blob: Blob;
  /** From `Content-Disposition`; null when the header is missing or carries no filename. */
  filename: string | null;
};

/**
 * The filename of a `Content-Disposition: attachment; filename="..."` header (`filename*=` with
 * RFC 5987 encoding wins when present). Only the last path segment is kept, so a header can
 * never point the download outside the browser's downloads folder.
 */
export function filenameFromContentDisposition(value: string | null | undefined): string | null {
  if (!value) return null;
  let name: string | null = null;
  const extended = /filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)/.exec(value);
  if (extended?.[1]) {
    try {
      name = decodeURIComponent(extended[1].trim().replace(/^"|"$/g, ""));
    } catch {
      name = null;
    }
  }
  if (name === null) {
    const plain = /filename\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([^;]+))/.exec(value);
    name = plain ? (plain[1] ?? plain[2] ?? "").replace(/\\(.)/g, "$1").trim() : null;
  }
  if (!name) return null;
  const base = name.split(/[\\/]/).pop()?.trim() ?? "";
  return base.length > 0 ? base : null;
}

/**
 * Downloads a file from `/api/v1${path}` with the same-origin auth cookie. Errors are the same
 * `ApiError`s as `apiFetch` (JSON error bodies, `Retry-After` on 429, `network_error`).
 */
export async function apiFetchFile(path: string, init: Omit<RequestInit, "body"> = {}): Promise<ApiFile> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...init, credentials: "same-origin" });
  } catch (cause) {
    throw new ApiError({ status: 0, code: "network_error", message: NETWORK_ERROR_MESSAGE, cause });
  }
  if (!response.ok) {
    const payload = await readJson(response);
    throw toApiError(response.status, payload, parseRetryAfter(response.headers.get("Retry-After")));
  }
  let blob: Blob;
  try {
    blob = await response.blob();
  } catch (cause) {
    throw new ApiError({ status: 0, code: "network_error", message: NETWORK_ERROR_MESSAGE, cause });
  }
  return { blob, filename: filenameFromContentDisposition(response.headers.get("Content-Disposition")) };
}

/** Upload progress: bytes sent so far and the total (null when the browser can't tell). */
export type UploadProgress = { loaded: number; total: number | null };

export type ApiUploadOptions = {
  onProgress?: (progress: UploadProgress) => void;
  signal?: AbortSignal;
};

/** Thrown when the caller aborts an upload (`signal`); never shown as an error. */
export const UPLOAD_ABORTED_CODE = "aborted";

function headerFrom(raw: string, name: string): string | null {
  const wanted = name.toLowerCase();
  for (const line of raw.split(/\r?\n/)) {
    const index = line.indexOf(":");
    if (index > 0 && line.slice(0, index).trim().toLowerCase() === wanted) return line.slice(index + 1).trim();
  }
  return null;
}

/**
 * `POST /api/v1${path}` with a multipart body through `XMLHttpRequest`, which (unlike `fetch`)
 * reports upload progress. Same-origin cookie, same `ApiError`s as `apiFetch` (JSON error
 * bodies, `Retry-After` on 429, `network_error`); an abort is an `ApiError` with code `aborted`.
 */
export function apiUpload<T>(path: string, body: FormData, options: ApiUploadOptions = {}): Promise<T> {
  const { onProgress, signal } = options;
  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const aborted = () => new ApiError({ status: 0, code: UPLOAD_ABORTED_CODE, message: "The upload was cancelled." });
    if (signal?.aborted) {
      reject(aborted());
      return;
    }
    xhr.open("POST", `${API_BASE}${path}`);
    xhr.withCredentials = true;
    xhr.setRequestHeader("Accept", "application/json");
    if (onProgress) {
      xhr.upload.addEventListener("progress", (event) => {
        onProgress({ loaded: event.loaded, total: event.lengthComputable ? event.total : null });
      });
    }
    const onAbortSignal = () => xhr.abort();
    signal?.addEventListener("abort", onAbortSignal, { once: true });
    const cleanup = () => signal?.removeEventListener("abort", onAbortSignal);

    xhr.addEventListener("load", () => {
      cleanup();
      let payload: unknown = undefined;
      if (xhr.responseText.length > 0) {
        try {
          payload = JSON.parse(xhr.responseText) as unknown;
        } catch {
          payload = undefined;
        }
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(payload as T);
        return;
      }
      reject(toApiError(xhr.status, payload, parseRetryAfter(headerFrom(xhr.getAllResponseHeaders(), "Retry-After"))));
    });
    xhr.addEventListener("error", () => {
      cleanup();
      reject(new ApiError({ status: 0, code: "network_error", message: NETWORK_ERROR_MESSAGE }));
    });
    xhr.addEventListener("abort", () => {
      cleanup();
      reject(aborted());
    });
    xhr.send(body);
  });
}
