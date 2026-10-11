import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, NETWORK_ERROR_MESSAGE, filenameFromContentDisposition } from "./client";
import { deleteAccount, exportAccount } from "./endpoints";

describe("filenameFromContentDisposition", () => {
  it.each([
    ['attachment; filename="zamor-export-2026-10-11.json"', "zamor-export-2026-10-11.json"],
    ["attachment; filename=zamor-export-2026-10-11.zip", "zamor-export-2026-10-11.zip"],
    ["attachment; filename=\"a.pdf\"; filename*=UTF-8''zamor%20export.pdf", "zamor export.pdf"],
    ['attachment; filename="../../etc/passwd"', "passwd"],
    ['attachment; filename="..\\\\evil.json"', "evil.json"],
  ])("%s -> %s", (header, expected) => {
    expect(filenameFromContentDisposition(header)).toBe(expected);
  });

  it.each([null, undefined, "", "attachment", 'attachment; filename=""', 'attachment; filename="dir/"'])("%s -> null", (header) => {
    expect(filenameFromContentDisposition(header)).toBeNull();
  });
});

/** docs/API.md "Account (Phase 6)": paths, methods, bodies, errors. */
describe("account endpoints", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("exportAccount GETs /account/export?format= with the cookie and returns the blob and filename", async () => {
    fetchMock.mockResolvedValue(
      new Response('{"export_version":"1"}', {
        status: 200,
        headers: { "Content-Type": "application/json", "Content-Disposition": 'attachment; filename="zamor-export-2026-10-11.json"' },
      }),
    );
    const file = await exportAccount("json");
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/account/export?format=json");
    expect(init?.credentials).toBe("same-origin");
    expect(init?.method ?? "GET").toBe("GET");
    expect(file.filename).toBe("zamor-export-2026-10-11.json");
    expect(await file.blob.text()).toBe('{"export_version":"1"}');

    fetchMock.mockResolvedValue(new Response("PK", { status: 200 }));
    expect((await exportAccount("csv")).filename).toBeNull();
    expect(fetchMock.mock.calls[1]![0]).toBe("/api/v1/account/export?format=csv");
    fetchMock.mockResolvedValue(new Response("%PDF", { status: 200 }));
    await exportAccount("pdf");
    expect(fetchMock.mock.calls[2]![0]).toBe("/api/v1/account/export?format=pdf");
  });

  it("exportAccount turns a 429 into rate_limited with the Retry-After seconds", async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ detail: { code: "rate_limited", message: "Too many exports." } }), {
        status: 429,
        headers: { "Content-Type": "application/json", "Retry-After": "1800" },
      }),
    );
    const error = await exportAccount("pdf").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("rate_limited");
    expect((error as ApiError).retryAfter).toBe(1800);
  });

  it("exportAccount reports a failed fetch as network_error", async () => {
    fetchMock.mockRejectedValue(new TypeError("offline"));
    const error = await exportAccount("json").catch((e: unknown) => e);
    expect((error as ApiError).code).toBe("network_error");
    expect((error as ApiError).message).toBe(NETWORK_ERROR_MESSAGE);
  });

  it("deleteAccount POSTs {password, confirm} and resolves on 204", async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
    await expect(deleteAccount({ password: "pw", confirm: "DELETE" })).resolves.toBeUndefined();
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/account/delete");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(init?.body as string)).toEqual({ password: "pw", confirm: "DELETE" });
  });

  it("deleteAccount keeps invalid_credentials as its own code", async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ detail: { code: "invalid_credentials", message: "Password is incorrect." } }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      }),
    );
    const error = (await deleteAccount({ password: "no", confirm: "DELETE" }).catch((e: unknown) => e)) as ApiError;
    expect(error.status).toBe(401);
    expect(error.code).toBe("invalid_credentials");
  });
});
