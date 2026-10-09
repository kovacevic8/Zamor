"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";
import { useHydrated } from "@/lib/useHydrated";
import { isIsoDate, mondayOf } from "./week";

/**
 * The week shown by /week and /body lives in `?start=YYYY-MM-DD` so it survives reloads and
 * can be shared. When the parameter is missing or invalid, the URL is replaced with Monday of
 * the current week **in the device timezone** (computed on the client, never on the server),
 * and `null` is returned until that navigation lands.
 *
 * `null` is also returned until hydration: the week's labels are formatted for the device
 * locale, so rendering them on the server would produce markup the browser has to redo.
 */
export function useWeekStart(): string | null {
  const hydrated = useHydrated();
  const searchParams = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const param = searchParams.get("start");
  const start = isIsoDate(param) ? param : null;

  useEffect(() => {
    if (start !== null) return;
    const params = new URLSearchParams(searchParams.toString());
    params.set("start", mondayOf(new Date()));
    router.replace(`${pathname}?${params.toString()}`);
  }, [start, searchParams, pathname, router]);

  return hydrated ? start : null;
}
