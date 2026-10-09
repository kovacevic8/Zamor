import { NextResponse, type NextRequest } from "next/server";

/**
 * Auth gating (Next 16 request proxy). This is a cookie-presence check only: the backend
 * validates the token on every API call, and a 401 in the app redirects to /login again.
 *
 * - /today, /week, /body, /history, /sessions/* without the auth cookie -> /login?next=<path>
 * - /login, /signup with the cookie -> /today
 */
export const AUTH_COOKIE = "athleteos_access";

const PROTECTED_PREFIXES = ["/today", "/week", "/body", "/history", "/sessions"] as const;
const AUTH_PATHS = ["/login", "/signup"] as const;

export function isProtectedPath(pathname: string): boolean {
  return PROTECTED_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );
}

export function isAuthPath(pathname: string): boolean {
  return (AUTH_PATHS as readonly string[]).includes(pathname);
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

  if (isAuthPath(pathname) && hasCookie) {
    const url = request.nextUrl.clone();
    url.pathname = "/today";
    url.search = "";
    return NextResponse.redirect(url);
  }

  return NextResponse.next();
}

export const config = {
  matcher: [
    "/today/:path*",
    "/week/:path*",
    "/body/:path*",
    "/history/:path*",
    "/sessions/:path*",
    "/login",
    "/signup",
  ],
};
