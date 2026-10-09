import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { AUTH_COOKIE, isAuthPath, isProtectedPath, proxy } from "./proxy";

function request(path: string, cookie = false): NextRequest {
  return new NextRequest(`http://localhost:3000${path}`, {
    headers: cookie ? { cookie: `${AUTH_COOKIE}=token` } : {},
  });
}

describe("proxy", () => {
  it("classifies paths", () => {
    expect(isProtectedPath("/today")).toBe(true);
    expect(isProtectedPath("/sessions/abc")).toBe(true);
    expect(isProtectedPath("/history")).toBe(true);
    expect(isProtectedPath("/week")).toBe(true);
    expect(isProtectedPath("/body")).toBe(true);
    expect(isProtectedPath("/bodyx")).toBe(false);
    expect(isProtectedPath("/historyx")).toBe(false);
    expect(isAuthPath("/login")).toBe(true);
    expect(isAuthPath("/today")).toBe(false);
  });

  it("sends unauthenticated app requests to /login with next=<path>", () => {
    const response = proxy(request("/sessions/abc?x=1"));
    expect(response.status).toBe(307);
    const location = new URL(response.headers.get("location")!);
    expect(location.pathname).toBe("/login");
    expect(location.searchParams.get("next")).toBe("/sessions/abc?x=1");
  });

  it("lets app requests through when the cookie is present", () => {
    const response = proxy(request("/today", true));
    expect(response.headers.get("location")).toBeNull();
  });

  it("sends signed-in users away from the auth screens", () => {
    const response = proxy(request("/login?next=/history", true));
    expect(response.status).toBe(307);
    expect(new URL(response.headers.get("location")!).pathname).toBe("/today");
  });

  it("leaves the auth screens alone without a cookie", () => {
    expect(proxy(request("/login")).headers.get("location")).toBeNull();
    expect(proxy(request("/signup")).headers.get("location")).toBeNull();
  });
});
