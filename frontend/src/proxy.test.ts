import { unstable_doesMiddlewareMatch } from "next/experimental/testing/server";
import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import {
  AUTH_COOKIE,
  config,
  contentSecurityPolicy,
  createNonce,
  isAuthPath,
  isProtectedPath,
  isSignedInRedirectPath,
  proxy,
} from "./proxy";

function request(path: string, cookie = false, extra: Record<string, string> = {}): NextRequest {
  return new NextRequest(`http://localhost:3000${path}`, {
    headers: { ...(cookie ? { cookie: `${AUTH_COOKIE}=token` } : {}), ...extra },
  });
}

function directive(policy: string, name: string): string {
  return policy.split("; ").find((d) => d.split(" ")[0] === name) ?? "";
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

  it("shows the landing page to a signed-in visitor who asked for it with ?site=1 (the app's logo)", () => {
    const response = proxy(request("/?site=1", true));
    expect(response.headers.get("location")).toBeNull();
    // Only that exact request: any other value, and the auth screens, still go to the app.
    expect(proxy(request("/?site=0", true)).headers.get("location")).toContain("/today");
    expect(proxy(request("/login?site=1", true)).headers.get("location")).toContain("/today");
  });

  it("leaves the Science page public: no redirect signed out or signed in", () => {
    expect(isProtectedPath("/science")).toBe(false);
    expect(isSignedInRedirectPath("/science")).toBe(false);
    for (const signedIn of [false, true]) {
      const response = proxy(request("/science", signedIn));
      expect(response.status).toBe(200);
      expect(response.headers.get("location")).toBeNull();
      expect(response.headers.get("Content-Security-Policy")).toContain("script-src");
    }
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

describe("content security policy (H4)", () => {
  it("creates a fresh 128-bit base64 nonce each time", () => {
    const a = createNonce();
    const b = createNonce();
    expect(a).not.toBe(b);
    expect(a).toMatch(/^[A-Za-z0-9+/]{22}==$/);
  });

  it("allows scripts only by nonce in production, with no unsafe-inline or unsafe-eval", () => {
    const policy = contentSecurityPolicy("abc123==", false);
    expect(directive(policy, "script-src")).toBe("script-src 'self' 'nonce-abc123==' 'strict-dynamic'");
    expect(directive(policy, "style-src")).toBe("style-src 'self' 'nonce-abc123=='");
    expect(directive(policy, "style-src-attr")).toBe("style-src-attr 'unsafe-inline'");
    expect(policy).not.toContain("unsafe-eval");
    for (const expected of [
      "default-src 'self'",
      "img-src 'self' data: blob:",
      "font-src 'self' data:",
      "connect-src 'self'",
      "manifest-src 'self'",
      "worker-src 'self'",
      "object-src 'none'",
      "base-uri 'self'",
      "form-action 'self'",
      "frame-ancestors 'none'",
    ]) {
      expect(policy.split("; ")).toContain(expected);
    }
  });

  it("adds only what next dev needs in development", () => {
    const policy = contentSecurityPolicy("abc123==", true);
    expect(directive(policy, "script-src")).toBe("script-src 'self' 'nonce-abc123==' 'strict-dynamic' 'unsafe-eval'");
    expect(directive(policy, "script-src")).not.toContain("'unsafe-inline'");
    expect(directive(policy, "style-src")).toBe("style-src 'self' 'unsafe-inline'");
  });

  it("sets the policy on the response and on the request Next renders with, same nonce", () => {
    const response = proxy(request("/today", true));
    const sent = response.headers.get("content-security-policy");
    expect(sent).toMatch(/script-src 'self' 'nonce-[^']+' 'strict-dynamic'/);
    // NextResponse.next({ request: { headers } }) forwards overridden request headers this way.
    expect(response.headers.get("x-middleware-request-content-security-policy")).toBe(sent);
    const other = proxy(request("/today", true)).headers.get("content-security-policy");
    expect(other).not.toBe(sent);
  });

  it("sets the policy on redirects and on signed-out pages too", () => {
    expect(proxy(request("/today")).headers.get("content-security-policy")).toContain("'strict-dynamic'");
    expect(proxy(request("/")).headers.get("content-security-policy")).toContain("'strict-dynamic'");
  });

  it("redirects a signed-out request for a protected path with a dot in it", () => {
    const response = proxy(request("/sessions/abc.def"));
    expect(response.headers.get("location")).toContain("/login?next=%2Fsessions%2Fabc.def");
    expect(response.headers.get("content-security-policy")).toContain("'strict-dynamic'");
  });

  it("matches pages and unknown paths, not the API or static files", () => {
    const matches = (url: string, headers?: Record<string, string>) =>
      unstable_doesMiddlewareMatch({ config, url, headers });
    for (const page of ["/", "/today", "/login", "/signup", "/sessions/abc", "/you/sharing/history", "/no-such-page", "/apiary"]) {
      expect(matches(page), page).toBe(true);
    }
    // A dot in a page path does not make it a static file: protected paths stay gated.
    for (const page of [
      "/sessions/abc.def",
      "/today.json",
      "/you/sharing/x.png",
      "/tournaments/2026.10.12",
      "/shared/token.with.dots",
      "/icon.svg/extra",
      "/no-such-file.txt",
    ]) {
      expect(matches(page), page).toBe(true);
    }
    // Prefetches are matched: auth gating applies to them as well.
    expect(matches("/today", { "next-router-prefetch": "1", rsc: "1" })).toBe(true);
    for (const asset of [
      "/api",
      "/api/v1/auth/me",
      "/_next/static/chunks/main.js",
      "/_next/image",
      "/icon.svg",
      "/apple-icon.png",
      "/manifest.webmanifest",
      "/favicon.ico",
      "/icons/icon-192.png",
      "/icons/icon-512.png",
      "/img/vital/hero-balance-sunset.jpg",
    ]) {
      expect(matches(asset), asset).toBe(false);
    }
  });
});

describe("segment prefetches across an auth redirect (H5)", () => {
  const segment = (key: string) => ({ "next-router-prefetch": "1", "next-router-segment-prefetch": key, rsc: "1" });

  it("answers a redirected segment prefetch with an empty 204, not a redirect into a 404", () => {
    // After signup, the cached /login route tree asks for /(auth)/login/__PAGE__; /today has no such segment.
    const response = proxy(request("/login?_rsc=abc", true, segment("/!KGF1dGgp/login/__PAGE__")));
    expect(response.status).toBe(204);
    expect(response.headers.get("location")).toBeNull();
    expect(response.headers.get("cache-control")).toBe("no-store");

    const signedOut = proxy(request("/today?_rsc=abc", false, segment("/!KGFwcCk/today/__PAGE__")));
    expect(signedOut.status).toBe(204);
  });

  it("still redirects route-tree prefetches and real navigations", () => {
    const tree = proxy(request("/login?_rsc=abc", true, segment("/_tree")));
    expect(tree.status).toBe(307);
    expect(new URL(tree.headers.get("location")!).pathname).toBe("/today");
    const navigation = proxy(request("/login", true, { rsc: "1" }));
    expect(navigation.status).toBe(307);
  });

  it("passes a segment prefetch through when no redirect applies", () => {
    const response = proxy(request("/today?_rsc=abc", true, segment("/!KGFwcCk/today/__PAGE__")));
    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
  });
});

