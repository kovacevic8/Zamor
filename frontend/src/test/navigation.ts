import { vi } from "vitest";

/**
 * A `next/navigation` stand-in for screens that read `?start=` through `useSearchParams`.
 * Call `setSearch("start=2026-10-05")` before rendering; `router.replace` is a spy.
 */
export const router = { replace: vi.fn(), push: vi.fn(), refresh: vi.fn() };

let currentSearch = new URLSearchParams();
let currentPathname = "/week";

export function setSearch(query: string): void {
  currentSearch = new URLSearchParams(query);
}

export function setPathname(pathname: string): void {
  currentPathname = pathname;
}

export function resetNavigation(): void {
  router.replace.mockReset();
  router.push.mockReset();
  router.refresh.mockReset();
  currentSearch = new URLSearchParams();
  currentPathname = "/week";
}

export const navigationMock = {
  useRouter: () => router,
  usePathname: () => currentPathname,
  useSearchParams: () => currentSearch,
};
