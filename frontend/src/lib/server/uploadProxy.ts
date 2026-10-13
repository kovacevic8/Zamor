/**
 * Streams one upload request to the backend without buffering it (the Apple Health import,
 * docs/API.md "Imports"). Used only by `src/app/api/v1/imports/apple-health/route.ts`, so the
 * large-body allowance and the long timeout apply to that route alone; every other `/api` path
 * goes through the `next.config.ts` rewrite with Next's default limits.
 *
 * - A declared `Content-Length` above `maxBytes` is answered `413 import_too_large` before any
 *   byte is forwarded; the streamed bytes are counted too, and the upload is aborted (413) as
 *   soon as they pass `maxBytes` (chunked or lying clients). The backend enforces its own cap.
 * - Only the headers the backend needs are forwarded (content type and length, cookie, and the
 *   headers the rewrite also passes through: accept, accept-language, user-agent, and the
 *   forwarded-for/host headers). Authentication stays with the backend: an unauthenticated
 *   request is forwarded and the backend answers 401 before it reads the body.
 * - The backend's status, body (streamed back) and headers, including every `Set-Cookie`, are
 *   passed through.
 * - Two timeouts instead of one fixed limit (a slow but steady upload of a large export is fine):
 *   `idleTimeoutMs` while the body is being sent, reset on every chunk (a stalled upload is
 *   aborted), then `responseTimeoutMs` for the backend's answer once the whole body has been
 *   sent (the backend answers `202` and parses in the background). Either one firing answers 504.
 */

export type UploadProxyOptions = {
  /** Full backend URL for this upload. */
  target: string;
  maxBytes: number;
  /** Longest gap between two body chunks before the upload is treated as stalled. */
  idleTimeoutMs: number;
  /** Longest wait for the backend's response after the body has been fully sent. */
  responseTimeoutMs: number;
  fetchImpl?: typeof fetch;
};

const FORWARDED_REQUEST_HEADERS = [
  "content-type",
  "content-length",
  "cookie",
  "accept",
  "accept-language",
  "user-agent",
  "x-forwarded-for",
  "x-forwarded-proto",
  "x-real-ip",
] as const;

/** Response headers never copied (hop-by-hop, or no longer true after fetch decoded the body). */
const DROPPED_RESPONSE_HEADERS = new Set(["connection", "keep-alive", "transfer-encoding", "content-encoding", "content-length", "set-cookie"]);

function megabytes(bytes: number): number {
  return Math.round(bytes / (1024 * 1024));
}

function errorResponse(status: number, code: string, message: string): Response {
  return Response.json({ detail: { code, message } }, { status, headers: { "cache-control": "no-store" } });
}

export function tooLargeResponse(maxBytes: number): Response {
  return errorResponse(413, "import_too_large", `That file is too large to import (the limit is ${String(megabytes(maxBytes))} MB). Nothing was imported.`);
}

class UploadTooLarge extends Error {}

type ByteCapHooks = {
  onChunk: () => void;
  onTooLarge: () => void;
  onDone: () => void;
};

/**
 * Passes chunks through, failing the stream once more than `maxBytes` have gone by; reports
 * every chunk (the idle timer) and the end of the body (the response timer).
 */
function byteCap(maxBytes: number, hooks: ByteCapHooks): TransformStream<Uint8Array, Uint8Array> {
  let seen = 0;
  return new TransformStream({
    flush() {
      hooks.onDone();
    },
    transform(chunk, controller) {
      hooks.onChunk();
      seen += chunk.byteLength;
      if (seen > maxBytes) {
        hooks.onTooLarge();
        controller.error(new UploadTooLarge());
        return;
      }
      controller.enqueue(chunk);
    },
  });
}

export async function proxyUpload(request: Request, options: UploadProxyOptions): Promise<Response> {
  const { target, maxBytes, idleTimeoutMs, responseTimeoutMs, fetchImpl = fetch } = options;

  const declared = request.headers.get("content-length");
  if (declared !== null) {
    const length = Number(declared);
    if (!Number.isFinite(length) || length < 0) return errorResponse(400, "bad_request", "The upload's length is not valid.");
    if (length > maxBytes) return tooLargeResponse(maxBytes);
  }

  const headers = new Headers();
  for (const name of FORWARDED_REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value !== null) headers.set(name, value);
  }
  const host = request.headers.get("host");
  if (host !== null) headers.set("x-forwarded-host", host);

  const controller = new AbortController();
  let tooLarge = false;
  let timedOut = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  /** (Re)starts the one running timer: idle while sending, then the response wait. */
  const arm = (ms: number) => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, ms);
  };
  // A client that goes away cancels the backend request too.
  const onClientAbort = () => controller.abort();
  request.signal.addEventListener("abort", onClientAbort);

  const body =
    request.body === null
      ? null
      : request.body.pipeThrough(
          byteCap(maxBytes, {
            onChunk: () => arm(idleTimeoutMs),
            onTooLarge: () => {
              tooLarge = true;
              controller.abort();
            },
            onDone: () => arm(responseTimeoutMs),
          }),
        );
  arm(body === null ? responseTimeoutMs : idleTimeoutMs);

  let upstream: Response;
  try {
    upstream = await fetchImpl(target, {
      method: "POST",
      headers,
      body,
      // Required by Node's fetch for a streamed request body; not in the DOM RequestInit type.
      ...({ duplex: "half" } as Record<string, unknown>),
      redirect: "manual",
      cache: "no-store",
      signal: controller.signal,
    } as RequestInit);
  } catch {
    clearTimeout(timer);
    request.signal.removeEventListener("abort", onClientAbort);
    if (tooLarge) return tooLargeResponse(maxBytes);
    if (timedOut) return errorResponse(504, "upstream_timeout", "The import took too long. Please try again.");
    return errorResponse(502, "upstream_unavailable", "Couldn't reach the server. Please try again.");
  }
  clearTimeout(timer);
  request.signal.removeEventListener("abort", onClientAbort);

  const responseHeaders = new Headers();
  upstream.headers.forEach((value, name) => {
    if (!DROPPED_RESPONSE_HEADERS.has(name.toLowerCase())) responseHeaders.set(name, value);
  });
  for (const cookie of upstream.headers.getSetCookie()) responseHeaders.append("set-cookie", cookie);

  return new Response(upstream.body, { status: upstream.status, statusText: upstream.statusText, headers: responseHeaders });
}
