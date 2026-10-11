import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { AUTH_COOKIE, isAuthPath, isProtectedPath, isSignedInRedirectPath, proxy } from "./proxy";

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
    expect(isProtectedPath("/trends")).toBe(true);
    expect(isProtectedPath("/week")).toBe(true);
    expect(isProtectedPath("/body")).toBe(true);
    expect(isProtectedPath("/you")).toBe(true);
    expect(isProtectedPath("/you/sharing")).toBe(true);
    expect(isProtectedPath("/you/sharing/history")).toBe(true);
    expect(isProtectedPath("/guardian")).toBe(true);
    expect(isProtectedPath("/shared")).toBe(true);
    expect(isProtectedPath("/shared/abc")).toBe(true);
    expect(isProtectedPath("/sharedx")).toBe(false);
    expect(isProtectedPath("/plans")).toBe(true);
    expect(isProtectedPath("/coach")).toBe(true);
    expect(isProtectedPath("/coach/digest")).toBe(true);
    expect(isProtectedPath("/plansx")).toBe(false);
    expect(isProtectedPath("/coachx")).toBe(false);
    // Phase 6: recovery, patterns and Ask Zamor are the owner's own screens.
    expect(isProtectedPath("/recovery")).toBe(true);
    expect(isProtectedPath("/insights")).toBe(true);
    expect(isProtectedPath("/ask")).toBe(true);
    expect(isProtectedPath("/you/connections/workouts")).toBe(true);
    expect(isProtectedPath("/asking")).toBe(false);
    expect(isProtectedPath("/tournaments/7a1b2c3d-0000-4000-8000-00000000a001")).toBe(true);
    expect(isProtectedPath("/youx")).toBe(false);
    expect(isProtectedPath("/bodyx")).toBe(false);
    expect(isProtectedPath("/trendsx")).toBe(false);
    expect(isProtectedPath("/historyx")).toBe(false);
    expect(isProtectedPath("/")).toBe(false);
    expect(isAuthPath("/login")).toBe(true);
    expect(isAuthPath("/today")).toBe(false);
    expect(isSignedInRedirectPath("/")).toBe(true);
    expect(isSignedInRedirectPath("/login")).toBe(true);
    expect(isSignedInRedirectPath("/today")).toBe(false);
  });

  it("sends unauthenticated app requests to /login with next=<path>", () => {
    const response = proxy(request("/sessions/abc?x=1"));
    expect(response.status).toBe(307);
    const location = new URL(response.headers.get("location")!);
    expect(location.pathname).toBe("/login");
    expect(location.searchParams.get("next")).toBe("/sessions/abc?x=1");
  });

  it("gates /trends and the old /week path alike", () => {
    const trends = proxy(request("/trends?start=2026-10-05"));
    expect(new URL(trends.headers.get("location")!).searchParams.get("next")).toBe("/trends?start=2026-10-05");
    const week = proxy(request("/week?start=2026-10-05"));
    expect(new URL(week.headers.get("location")!).searchParams.get("next")).toBe("/week?start=2026-10-05");
  });

  it("gates the profile like the other app screens", () => {
    const response = proxy(request("/you"));
    expect(response.status).toBe(307);
    expect(new URL(response.headers.get("location")!).searchParams.get("next")).toBe("/you");
    expect(proxy(request("/you", true)).headers.get("location")).toBeNull();
  });

  it("lets app requests through when the cookie is present", () => {
    expect(proxy(request("/today", true)).headers.get("location")).toBeNull();
    expect(proxy(request("/trends?start=2026-10-05", true)).headers.get("location")).toBeNull();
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

  it("sends a signed-in athlete from the landing page to /today, and leaves it alone otherwise", () => {
    const signedIn = proxy(request("/", true));
    expect(signedIn.status).toBe(307);
    const location = new URL(signedIn.headers.get("location")!);
    expect(location.pathname).toBe("/today");
    expect(location.search).toBe("");

    // The campaign link: signed in it still lands on /today, and the query is not carried over.
    const campaign = proxy(request("/?src=instagram", true));
    expect(campaign.status).toBe(307);
    const campaignTarget = new URL(campaign.headers.get("location")!);
    expect(campaignTarget.pathname).toBe("/today");
    expect(campaignTarget.search).toBe("");

    const signedOut = proxy(request("/"));
    expect(signedOut.status).toBe(200);
    expect(signedOut.headers.get("location")).toBeNull();
    expect(proxy(request("/?ref=newsletter")).headers.get("location")).toBeNull();
  });
});
