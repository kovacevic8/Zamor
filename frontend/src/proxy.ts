import { NextResponse, type NextRequest } from "next/server";

/**
 * Auth gating (Next 16 request proxy). This is a cookie-presence check only: the backend
 * validates the token on every API call, and a 401 in the app redirects to /login again.
 *
 * - /today, /body, /trends, /week, /history, /sessions/*, /tournaments/*, /you, /you/*, /guardian,
 *   /shared/*, /plans, /coach/*, /recovery, /insights, /ask without the auth cookie -> /login?next=<path>
 * - /login, /signup with the cookie -> /today
 * - / (the public landing page) with the cookie -> /today; without it the request passes through
 */
export const AUTH_COOKIE = "athleteos_access";

const PROTECTED_PREFIXES = ["/today", "/body", "/trends", "/week", "/history", "/sessions", "/tournaments", "/you", "/guardian", "/shared", "/plans", "/coach", "/recovery", "/insights", "/ask"] as const;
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

export function proxy(request: NextRequest): NextResponse {
  const { pathname, search } = request.nextUrl;
  const hasCookie = request.cookies.has(AUTH_COOKIE);

  if (isProtectedPath(pathname) && !hasCookie) {
    const url = request.nextUrl.clone();
    url.pathname = "/login";
    url.search = "";
    url.searchParams.set("next", `${pathname}${search}`);
    return NextResponse.redirect(url);
  }

  if (isSignedInRedirectPath(pathname) && hasCookie) {
    const url = request.nextUrl.clone();
    url.pathname = "/today";
    url.search = "";
    return NextResponse.redirect(url);
  }

  return NextResponse.next();
}

export const config = {
  matcher: [
    "/",
    "/today/:path*",
    "/body/:path*",
    "/trends/:path*",
    "/week/:path*",
    "/history/:path*",
    "/sessions/:path*",
    "/tournaments/:path*",
    "/you",
    "/you/:path*",
    "/guardian/:path*",
    "/shared/:path*",
    "/plans/:path*",
    "/coach/:path*",
    "/recovery/:path*",
    "/insights/:path*",
    "/ask/:path*",
    "/login",
    "/signup",
  ],
};
