import { NextResponse, type NextRequest } from "next/server";
import { SITE_PARAM } from "@/lib/siteLink";

/**
 * Two jobs (Next 16 request proxy): the Content-Security-Policy with a per-request nonce, and
 * auth gating.
 *
 * CSP (frontend/README.md, "Content-Security-Policy"): every page request gets a fresh nonce. It goes
 * into the `Content-Security-Policy` request header, where Next's renderer reads it and stamps it
 * on its own bootstrap, flight-data and chunk scripts, and onto the response header the browser
 * enforces. `'strict-dynamic'` lets those nonce-bearing scripts load the rest of the bundle, so
 * no `'unsafe-inline'` is needed for scripts. Nonces only work on dynamically rendered pages, so
 * the root layout opts every page into dynamic rendering (`src/app/layout.tsx`).
 *
 * Auth gating. This is a cookie-presence check only: the backend
 * validates the token on every API call, and a 401 in the app redirects to /login again.
 *
 * - /today, /body, /trends, /week, /history, /sessions/*, /tournaments/*, /you, /you/*, /guardian,
 *   /shared/*, /plans, /coach/*, /recovery, /insights, /ask, /home, /teams/*, /records/* without the auth cookie -> /login?next=<path>
 * - /login, /signup with the cookie -> /today
 * - / (the public landing page) with the cookie -> /today; without it the request passes through
 */
export const AUTH_COOKIE = "athleteos_access";

const PROTECTED_PREFIXES = ["/today", "/body", "/trends", "/week", "/history", "/sessions", "/tournaments", "/you", "/guardian", "/shared", "/plans", "/coach", "/recovery", "/insights", "/ask", "/home", "/teams", "/records"] as const;
const AUTH_PATHS = ["/login", "/signup"] as const;

export function isProtectedPath(pathname: string): boolean {
  return PROTECTED_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );
}

export function isAuthPath(pathname: string): boolean {
  return (AUTH_PATHS as readonly string[]).includes(pathname);
}

/** Paths that send a signed-in athlete to /today instead of showing a signed-out page. */
export function isSignedInRedirectPath(pathname: string): boolean {
  return pathname === "/" || isAuthPath(pathname);
}

/** A fresh, unguessable nonce: 128 random bits, base64. */
export function createNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return btoa(String.fromCharCode(...bytes));
}

/**
 * The page policy. Same-origin only, no third-party origins.
 *
 * - script-src: the nonce plus `'strict-dynamic'`; `'self'` is a fallback for browsers without
 *   CSP3 (they ignore `'strict-dynamic'`). Development adds `'unsafe-eval'`, which React needs
 *   to rebuild server error stacks in the browser; production never has it.
 * - style-src: `<style>` and `<link rel=stylesheet>` need `'self'` or the nonce. Development
 *   allows inline `<style>` instead (`next dev`'s devtools overlay injects un-nonced styles; a
 *   nonce in the list would make browsers ignore `'unsafe-inline'`). Inline style
 *   *attributes* (`style-src-attr`) stay allowed: data-driven bar widths and heights are set
 *   with `style={...}`, a nonce cannot cover attributes, and an attribute cannot run script.
 * - connect-src 'self' also covers the same-origin `ws:` dev HMR socket.
 */
export function contentSecurityPolicy(nonce: string, isDev: boolean): string {
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${isDev ? " 'unsafe-eval'" : ""}`,
    `style-src 'self' ${isDev ? "'unsafe-inline'" : `'nonce-${nonce}'`}`,
    "style-src-attr 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    "connect-src 'self'",
    "manifest-src 'self'",
    "worker-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
}

/** Header Next sends on a per-segment prefetch; `/_tree` is the route-tree request. */
const SEGMENT_PREFETCH_HEADER = "next-router-segment-prefetch";

/**
 * A segment prefetch names a segment of the URL it was issued for (e.g. `/(auth)/login/__PAGE__`).
 * Redirecting it to another route asks that route for a segment it does not have, which 404s
 * (H5: `GET /today?_rsc=...` 404 after signup, from the stale /login prefetch being redirected).
 * Such a request gets an empty 204 instead: the router treats it as a prefetch miss, and the real
 * navigation still goes through this proxy and is redirected.
 */
function isSegmentPrefetch(request: NextRequest): boolean {
  const segment = request.headers.get(SEGMENT_PREFETCH_HEADER);
  return segment !== null && segment !== "/_tree";
}

/** The backend's development-only demo sign-in (`backend/app/api/routes/demo.py`). */
export const DEMO_LOGIN_PATH = "/api/v1/auth/demo";

/** True only when the server was started with `DEMO_LOGIN=1` (never set in production). */
function demoLogin(): boolean {
  return process.env.DEMO_LOGIN === "1";
}

function authRedirect(request: NextRequest): URL | null {
  const { pathname, search } = request.nextUrl;
  const hasCookie = request.cookies.has(AUTH_COOKIE);

  if (isProtectedPath(pathname) && !hasCookie) {
    const url = request.nextUrl.clone();
    // Development preview (`DEMO_LOGIN=1` with the backend's `DEMO_LOGIN_ENABLED`): no log in
    // screen; the backend signs the visitor in as the shared demo athlete and sends them back.
    url.pathname = demoLogin() ? DEMO_LOGIN_PATH : "/login";
    url.search = "";
    url.searchParams.set("next", `${pathname}${search}`);
    return url;
  }

  // In the preview there is nothing to log in to: the auth screens lead straight into the app.
  if (demoLogin() && !hasCookie && (pathname === "/login" || pathname === "/signup")) {
    const url = request.nextUrl.clone();
    url.pathname = DEMO_LOGIN_PATH;
    url.search = "";
    return url;
  }

  // The app's logo opens the public website on purpose (`/?site=1`), also while signed in.
  if (pathname === "/" && request.nextUrl.searchParams.get(SITE_PARAM) === "1") return null;

  if (isSignedInRedirectPath(pathname) && hasCookie) {
    const url = request.nextUrl.clone();
    url.pathname = "/today";
    url.search = "";
    return url;
  }

  return null;
}

export function proxy(request: NextRequest): NextResponse {
  const nonce = createNonce();
  const policy = contentSecurityPolicy(nonce, process.env.NODE_ENV === "development");

  const redirect = authRedirect(request);
  let response: NextResponse;
  if (redirect !== null) {
    response = isSegmentPrefetch(request)
      ? new NextResponse(null, { status: 204, headers: { "Cache-Control": "no-store" } })
      : NextResponse.redirect(redirect);
  } else {
    const requestHeaders = new Headers(request.headers);
    requestHeaders.set("Content-Security-Policy", policy);
    response = NextResponse.next({ request: { headers: requestHeaders } });
  }
  response.headers.set("Content-Security-Policy", policy);
  return response;
}

/**
 * Every page, including unknown paths (their 404 page needs the nonce too) and paths with a dot
 * in them (`/sessions/abc.def` must still be auth-gated and get a nonce). Excluded: the API
 * (`/api/*` is the backend's JSON, proxied by the rewrite in next.config.ts), Next's build assets,
 * and an explicit allowlist of public static files: the app icons (`src/app/icon.svg`,
 * `src/app/apple-icon.png`), the manifest, `/favicon.ico`, `public/icons/*` and the public
 * website's photos in `public/img/*` (a speed optimisation: they are public and need no nonce
 * or auth check, and skipping the proxy keeps them cacheable). Any new public
 * static file must be added here. Prefetches are matched on purpose: auth gating must apply to
 * them as well.
 */
export const config = {
  matcher: [
    "/((?!api(?:/|$)|_next/static/|_next/image|icons/|img/|models/|(?:icon\\.svg|apple-icon\\.png|manifest\\.webmanifest|favicon\\.ico)$).*)",
  ],
};
