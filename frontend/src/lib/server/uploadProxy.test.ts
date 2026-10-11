// @vitest-environment node
import { describe, expect, it, vi } from "vitest";
import { proxyUpload } from "./uploadProxy";

const TARGET = "http://backend.test/api/v1/imports/apple-health";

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
  it("streams the body to the backend and passes status, body and every Set-Cookie through", async () => {
    const upstreamHeaders = new Headers({ "content-type": "application/json", "retry-after": "5" });
    upstreamHeaders.append("set-cookie", "a=1; Path=/; HttpOnly");
    upstreamHeaders.append("set-cookie", "b=2; Path=/");
    const { fetchImpl, seen, spy } = backend(() => new Response(JSON.stringify({ batch_id: "x" }), { status: 201, headers: upstreamHeaders }));
    const response = await proxyUpload(upload([new Uint8Array(10), new Uint8Array(20)], { "content-length": "30" }), {
      target: TARGET,
      maxBytes: 100,
      timeoutMs: 5_000,
      fetchImpl,
    });
    expect(spy).toHaveBeenCalledWith(TARGET, expect.objectContaining({ method: "POST", duplex: "half" }));
    expect(seen.init?.body).toBeInstanceOf(ReadableStream);
    expect(seen.bytes).toBe(30);
    expect(seen.headers?.get("cookie")).toBe("athleteos_session=abc");
    expect(seen.headers?.get("content-type")).toBe("multipart/form-data; boundary=x");
    expect(seen.headers?.get("content-length")).toBe("30");
    expect(seen.headers?.get("x-forwarded-host")).toBe("web.test");
    expect(response.status).toBe(201);
    expect(await response.json()).toEqual({ batch_id: "x" });
    expect(response.headers.getSetCookie()).toEqual(["a=1; Path=/; HttpOnly", "b=2; Path=/"]);
    expect(response.headers.get("retry-after")).toBe("5");
  });

  it("answers 413 for a declared length above the cap without calling the backend", async () => {
    const { fetchImpl, spy } = backend(() => new Response(null, { status: 201 }));
    const response = await proxyUpload(upload([new Uint8Array(1)], { "content-length": String(512 * 1024 * 1024 + 1) }), {
      target: TARGET,
      maxBytes: 512 * 1024 * 1024,
      timeoutMs: 5_000,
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
      timeoutMs: 5_000,
      fetchImpl,
    });
    expect(response.status).toBe(413);
    expect(seen.bytes).toBeLessThanOrEqual(100);
  });

  it("passes the backend's 401 through for an unauthenticated upload", async () => {
    const { fetchImpl } = backend(() => Response.json({ detail: { code: "not_authenticated", message: "Please log in to continue." } }, { status: 401 }));
    const response = await proxyUpload(upload([new Uint8Array(5)]), { target: TARGET, maxBytes: 100, timeoutMs: 5_000, fetchImpl });
    expect(response.status).toBe(401);
    expect(((await response.json()) as { detail: { code: string } }).detail.code).toBe("not_authenticated");
  });

  it("answers 504 when the backend takes longer than the timeout, and 502 when it can't be reached", async () => {
    const hanging = vi.fn(
      (_url: string | URL | Request, init?: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener("abort", () => reject(new Error("aborted")));
        }),
    ) as unknown as typeof fetch;
    const slow = await proxyUpload(upload([new Uint8Array(5)]), { target: TARGET, maxBytes: 100, timeoutMs: 10, fetchImpl: hanging });
    expect(slow.status).toBe(504);
    const down = vi.fn(() => Promise.reject(new TypeError("fetch failed"))) as unknown as typeof fetch;
    const unreachable = await proxyUpload(upload([new Uint8Array(5)]), { target: TARGET, maxBytes: 100, timeoutMs: 5_000, fetchImpl: down });
    expect(unreachable.status).toBe(502);
  });

  it("rejects a malformed Content-Length", async () => {
    const { fetchImpl, spy } = backend(() => new Response(null, { status: 201 }));
    const response = await proxyUpload(upload([new Uint8Array(1)], { "content-length": "abc" }), { target: TARGET, maxBytes: 100, timeoutMs: 5_000, fetchImpl });
    expect(response.status).toBe(400);
    expect(spy).not.toHaveBeenCalled();
  });
});
