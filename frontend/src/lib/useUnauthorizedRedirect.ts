"use client";

import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef } from "react";
import { isApiError } from "@/lib/api/client";
import { logout } from "@/lib/api/endpoints";

/** Where an expired session sends the athlete: back to login, then to the page they were on. */
export function loginPathFor(pathname: string | null): string {
  const next = pathname && pathname.startsWith("/") ? pathname : "/today";
  return `/login?next=${encodeURIComponent(next)}`;
}

/**
 * Returns a stable handler that turns a 401 `ApiError` into a redirect to /login (and reports
 * whether it did). The cookie is cleared first (`POST /auth/logout`, idempotent) so a stale
 * cookie cannot bounce the athlete straight back into the app.
 *
 * The handler's identity does not change on navigation (the current pathname is read from a
 * ref), so effects that depend on it run once, not on every route change.
 */
export function useUnauthorizedRedirect(): (error: unknown) => boolean {
  const router = useRouter();
  const pathname = usePathname();
  const pathnameRef = useRef(pathname);

  useEffect(() => {
    pathnameRef.current = pathname;
  }, [pathname]);

  return useCallback(
    (error: unknown) => {
      if (!isApiError(error) || error.status !== 401) return false;
      const target = loginPathFor(pathnameRef.current);
      void logout()
        .catch(() => undefined)
        .finally(() => {
          router.replace(target);
        });
      return true;
    },
    [router],
  );
}
