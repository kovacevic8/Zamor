import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { disconnectConnection, listConnections, startConnection, syncConnection } from "./endpoints";

/** docs/API.md "Connections": paths, methods and bodies of the provider connection calls. */
describe("connection endpoints", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    fetchMock.mockReset();
    fetchMock.mockImplementation(async () => new Response("{}", { status: 200, headers: { "Content-Type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function call(index = 0): { url: string; method: string; body: unknown } {
    const [url, init] = fetchMock.mock.calls[index]!;
    return { url: String(url), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : undefined };
  }

  it.each([
    ["list", () => listConnections(), "/api/v1/connections", "GET", undefined],
    ["start", () => startConnection("whoop"), "/api/v1/connections/whoop/start", "POST", {}],
    ["start with return_to", () => startConnection("garmin", "/recovery"), "/api/v1/connections/garmin/start", "POST", { return_to: "/recovery" }],
    ["sync", () => syncConnection("whoop"), "/api/v1/connections/whoop/sync", "POST", undefined],
  ] as const)("%s", async (_name, run, url, method, body) => {
    await run();
    expect(call()).toEqual({ url, method, body });
    expect(fetchMock.mock.calls[0]![1]?.credentials).toBe("same-origin");
  });

  it("disconnects with the keep-or-delete choice (204)", async () => {
    fetchMock.mockImplementation(async () => new Response(null, { status: 204 }));
    await disconnectConnection("whoop", false);
    await disconnectConnection("whoop", true);
    expect([call(0), call(1)].map(({ url, method }) => `${method} ${url}`)).toEqual([
      "DELETE /api/v1/connections/whoop?delete_data=false",
      "DELETE /api/v1/connections/whoop?delete_data=true",
    ]);
  });

  it("surfaces the documented error codes", async () => {
    fetchMock.mockImplementation(
      async () => new Response(JSON.stringify({ detail: { code: "reconnect_required", message: "Reconnect." } }), { status: 409, headers: { "Content-Type": "application/json" } }),
    );
    await expect(syncConnection("whoop")).rejects.toMatchObject({ status: 409, code: "reconnect_required" });
    fetchMock.mockImplementation(
      async () =>
        new Response(JSON.stringify({ detail: { code: "rate_limited", message: "Too many." } }), {
          status: 429,
          headers: { "Content-Type": "application/json", "Retry-After": "1200" },
        }),
    );
    await expect(startConnection("whoop")).rejects.toMatchObject({ status: 429, code: "rate_limited", retryAfter: 1200 });
  });
});
