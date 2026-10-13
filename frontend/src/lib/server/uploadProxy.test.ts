// @vitest-environment node
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { proxyUpload } from "./uploadProxy";

const TARGET = "http://backend.test/api/v1/imports/apple-health";
const IDLE = 60_000;
const RESPONSE = 300_000;
const TIMEOUTS = { idleTimeoutMs: IDLE, responseTimeoutMs: RESPONSE };

/** An upload whose chunks the test sends one by one. */
function controllable(): { request: Request; send: (chunk: Uint8Array) => void; end: () => void } {
  let stream!: ReadableStreamDefaultController<Uint8Array>;
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      stream = controller;
    },
  });
  const request = new Request("http://web.test/api/v1/imports/apple-health", {
    method: "POST",
    body,
    headers: { "content-type": "multipart/form-data; boundary=x" },
    duplex: "half",
  } as RequestInit);
  return { request, send: (chunk) => stream.enqueue(chunk), end: () => stream.close() };
}

/**
 * A backend that reads the body as it arrives, then answers after `delayMs` (never when
 * infinite); an abort rejects like Node's fetch.
 */
function patientBackend(respond: () => Response, delayMs = 0) {
  const seen = { bytes: 0 };
  const fetchImpl = vi.fn(
    (_url: string | URL | Request, init?: RequestInit) =>
      new Promise<Response>((resolve, reject) => {
        init?.signal?.addEventListener("abort", () => reject(new Error("aborted")));
        void (async () => {
          const reader = (init?.body as ReadableStream<Uint8Array>).getReader();
          try {
            for (;;) {
              const { done, value } = await reader.read();
              if (done) break;
              seen.bytes += value.byteLength;
            }
          } catch {
            return;
          }
          if (Number.isFinite(delayMs)) setTimeout(() => resolve(respond()), delayMs);
        })();
      }),
  ) as unknown as typeof fetch;
  return { fetchImpl, seen };
}

function upload(chunks: Uint8Array[], headers: Record<string, string> = {}): Request {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(chunk);
      controller.close();
    },
  });
  return new Request("http://web.test/api/v1/imports/apple-health", {
    method: "POST",
    body,
    headers: { "content-type": "multipart/form-data; boundary=x", cookie: "athleteos_session=abc", host: "web.test", ...headers },
    duplex: "half",
  } as RequestInit);
}

/** A fetch stand-in that reads the whole streamed body (like the backend) and answers `respond()`. */
function backend(respond: () => Response) {
  const seen: { headers?: Headers; bytes: number; init?: RequestInit } = { bytes: 0 };
  const fetchImpl = vi.fn(async (_url: string | URL | Request, init?: RequestInit) => {
    seen.init = init;
    seen.headers = new Headers(init?.headers);
    const reader = (init?.body as ReadableStream<Uint8Array>).getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      seen.bytes += value.byteLength;
    }
    return respond();
  });
  return { fetchImpl: fetchImpl as unknown as typeof fetch, seen, spy: fetchImpl };
}

describe("proxyUpload", () => {
  it("streams the body to the backend and passes status (202), body and every Set-Cookie through", async () => {
    const upstreamHeaders = new Headers({ "content-type": "application/json", "retry-after": "5" });
    upstreamHeaders.append("set-cookie", "a=1; Path=/; HttpOnly");
    upstreamHeaders.append("set-cookie", "b=2; Path=/");
    const { fetchImpl, seen, spy } = backend(() => new Response(JSON.stringify({ job_id: "j", status: "processing" }), { status: 202, headers: upstreamHeaders }));
    const response = await proxyUpload(upload([new Uint8Array(10), new Uint8Array(20)], { "content-length": "30" }), {
      target: TARGET,
      maxBytes: 100,
      ...TIMEOUTS,
      fetchImpl,
    });
    expect(spy).toHaveBeenCalledWith(TARGET, expect.objectContaining({ method: "POST", duplex: "half" }));
    expect(seen.init?.body).toBeInstanceOf(ReadableStream);
    expect(seen.bytes).toBe(30);
    expect(seen.headers?.get("cookie")).toBe("athleteos_session=abc");
    expect(seen.headers?.get("content-type")).toBe("multipart/form-data; boundary=x");
    expect(seen.headers?.get("content-length")).toBe("30");
    expect(seen.headers?.get("x-forwarded-host")).toBe("web.test");
    // The import answers 202 with a job id since launch final L4; passed through unchanged.
    expect(response.status).toBe(202);
    expect(await response.json()).toEqual({ job_id: "j", status: "processing" });
    expect(response.headers.getSetCookie()).toEqual(["a=1; Path=/; HttpOnly", "b=2; Path=/"]);
    expect(response.headers.get("retry-after")).toBe("5");
  });

  it("answers 413 for a declared length above the cap without calling the backend", async () => {
    const { fetchImpl, spy } = backend(() => new Response(null, { status: 201 }));
    const response = await proxyUpload(upload([new Uint8Array(1)], { "content-length": String(512 * 1024 * 1024 + 1) }), {
      target: TARGET,
      maxBytes: 512 * 1024 * 1024,
      ...TIMEOUTS,
      fetchImpl,
    });
    expect(spy).not.toHaveBeenCalled();
    expect(response.status).toBe(413);
    expect(await response.json()).toEqual({
      detail: { code: "import_too_large", message: "That file is too large to import (the limit is 512 MB). Nothing was imported." },
    });
  });

  it("aborts with 413 once the streamed bytes pass the cap (no or a false Content-Length)", async () => {
    const { fetchImpl, seen } = backend(() => new Response(null, { status: 201 }));
    const response = await proxyUpload(upload([new Uint8Array(60), new Uint8Array(60), new Uint8Array(60)]), {
      target: TARGET,
      maxBytes: 100,
      ...TIMEOUTS,
      fetchImpl,
    });
    expect(response.status).toBe(413);
    expect(seen.bytes).toBeLessThanOrEqual(100);
  });

  it("passes the backend's 401 through for an unauthenticated upload", async () => {
    const { fetchImpl } = backend(() => Response.json({ detail: { code: "not_authenticated", message: "Please log in to continue." } }, { status: 401 }));
    const response = await proxyUpload(upload([new Uint8Array(5)]), { target: TARGET, maxBytes: 100, ...TIMEOUTS, fetchImpl });
    expect(response.status).toBe(401);
    expect(((await response.json()) as { detail: { code: string } }).detail.code).toBe("not_authenticated");
  });

  it("answers 502 when the backend can't be reached", async () => {
    const down = vi.fn(() => Promise.reject(new TypeError("fetch failed"))) as unknown as typeof fetch;
    const unreachable = await proxyUpload(upload([new Uint8Array(5)]), { target: TARGET, maxBytes: 100, ...TIMEOUTS, fetchImpl: down });
    expect(unreachable.status).toBe(502);
  });

  describe("timeouts", () => {
    beforeEach(() => {
      vi.useFakeTimers();
    });
    afterEach(() => {
      vi.useRealTimers();
    });

    it("resets the idle timeout on every chunk and answers 504 once the upload stalls", async () => {
      const { request, send } = controllable();
      const { fetchImpl, seen } = patientBackend(() => new Response(null, { status: 201 }));
      let settled: Response | undefined;
      void proxyUpload(request, { target: TARGET, maxBytes: 1_000, ...TIMEOUTS, fetchImpl }).then((r) => (settled = r));
      for (let i = 0; i < 5; i += 1) {
        await vi.advanceTimersByTimeAsync(IDLE - 1_000);
        send(new Uint8Array(10));
      }
      // 5 x 59 s: well past one idle period in total, but never idle for 60 s.
      await vi.advanceTimersByTimeAsync(IDLE - 1_000);
      expect(settled).toBeUndefined();
      expect(seen.bytes).toBe(50);
      await vi.advanceTimersByTimeAsync(2_000);
      expect(settled?.status).toBe(504);
      expect(await settled?.json()).toEqual({ detail: { code: "upstream_timeout", message: "The import took too long. Please try again." } });
    });

    it("lets a slow but steady upload run longer than the response cap, then answers", async () => {
      const { request, send, end } = controllable();
      const { fetchImpl } = patientBackend(() => new Response(JSON.stringify({ ok: true }), { status: 201 }), 0);
      let settled: Response | undefined;
      void proxyUpload(request, { target: TARGET, maxBytes: 1_000, ...TIMEOUTS, fetchImpl }).then((r) => (settled = r));
      // 12 chunks, 50 s apart: 10 minutes of sending.
      for (let i = 0; i < 12; i += 1) {
        await vi.advanceTimersByTimeAsync(50_000);
        send(new Uint8Array(10));
      }
      end();
      await vi.advanceTimersByTimeAsync(0);
      expect(settled?.status).toBe(201);
    });

    it("after the body is sent, waits up to the response timeout (not the idle one), then answers 504", async () => {
      const { request, send, end } = controllable();
      const { fetchImpl } = patientBackend(() => new Response(null, { status: 201 }), Number.POSITIVE_INFINITY);
      let settled: Response | undefined;
      void proxyUpload(request, { target: TARGET, maxBytes: 1_000, ...TIMEOUTS, fetchImpl }).then((r) => (settled = r));
      send(new Uint8Array(10));
      end();
      await vi.advanceTimersByTimeAsync(IDLE + 1_000);
      expect(settled).toBeUndefined();
      await vi.advanceTimersByTimeAsync(RESPONSE - IDLE - 2_000);
      expect(settled).toBeUndefined();
      await vi.advanceTimersByTimeAsync(2_000);
      expect(settled?.status).toBe(504);
    });

    it("answers within the response cap when the backend replies in time", async () => {
      const { request, send, end } = controllable();
      const { fetchImpl } = patientBackend(() => new Response(null, { status: 201 }), RESPONSE - 1_000);
      let settled: Response | undefined;
      void proxyUpload(request, { target: TARGET, maxBytes: 1_000, ...TIMEOUTS, fetchImpl }).then((r) => (settled = r));
      send(new Uint8Array(10));
      end();
      await vi.advanceTimersByTimeAsync(RESPONSE - 1_000);
      expect(settled?.status).toBe(201);
    });
  });

  it("rejects a malformed Content-Length", async () => {
    const { fetchImpl, spy } = backend(() => new Response(null, { status: 201 }));
    const response = await proxyUpload(upload([new Uint8Array(1)], { "content-length": "abc" }), { target: TARGET, maxBytes: 100, ...TIMEOUTS, fetchImpl });
    expect(response.status).toBe(400);
    expect(spy).not.toHaveBeenCalled();
  });
});
